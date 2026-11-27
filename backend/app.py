import hashlib
import logging
import re
import time
from contextlib import asynccontextmanager, ExitStack
from ipaddress import ip_address

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import ValidationError
from sqlalchemy import delete, select

from .db import ROOT, make_engine, migrate, seed, transaction
from .domain import ALLOWED, Banking, DomainError, require, stamp
from .models import AuthSession, LoginEvent, User
from .schemas import Empty, INPUTS, Login
from .ai.workflow import LocalAssistant
from .transcription import LocalTranscription
from .policy_updates import activate_due
from .runtime import runtime_lease


LOCAL_DEMO_HOST = re.compile(r"(?:localhost|127\.0\.0\.1|\[::1\])(?::[0-9]{1,5})?", re.IGNORECASE)


def session_reference(session):
    return hashlib.sha256(("ongyeol-session:" + session.token_hash).encode()).hexdigest()


def is_local_demo_request(request):
    try:
        if request.client is None or not ip_address(request.client.host).is_loopback:
            return False
    except ValueError:
        return False
    hosts = request.headers.getlist("host")
    if len(hosts) != 1 or not LOCAL_DEMO_HOST.fullmatch(hosts[0]):
        return False
    if any(name == "forwarded" or name.startswith("x-forwarded-") for name in request.headers):
        return False
    origins = request.headers.getlist("origin")
    expected_origin = f"{request.scope['scheme']}://{hosts[0].lower()}"
    return not origins or origins == [expected_origin]


def create_app(db_path=None, ai_config=None, ai_provider=None, ai_cache_dir=None, *, local_demo=False):
    engine = make_engine(db_path)

    @asynccontextmanager
    async def lifespan(app):
        with ExitStack() as resources:
            resources.callback(engine.dispose)
            resources.enter_context(runtime_lease(engine.url.database))
            migrate(engine)
            seed(engine)
            app.state.assistant = LocalAssistant(engine, config=ai_config, provider=ai_provider, cache_dir=ai_cache_dir)
            resources.callback(app.state.assistant.close)
            app.state.transcription = LocalTranscription(engine)
            resources.callback(app.state.transcription.close)
            yield

    app = FastAPI(title="온결은행 가상 API", version="0.5.0", lifespan=lifespan)
    app.state.engine = engine

    @app.middleware("http")
    async def limit_body(request, call_next):
        if request.url.path.startswith("/api/"):
            if not local_demo or not is_local_demo_request(request):
                return JSONResponse(
                    {"error": "은행 시연 API는 이 컴퓨터의 로컬 데모에서만 사용할 수 있습니다."},
                    status_code=403,
                    headers={"Cache-Control": "no-store"},
                )
            limit = {"/api/ticket": 4300000, "/api/stt-create": 2800000, "/api/attachment-replace": 1410000,
                     "/api/ticket-evidence-submit": 1410000, "/api/advice-mail": 33000,
                     "/api/bill-csv-preview":90000, "/api/bill-correction-preview":90000}.get(request.url.path, 16000)
            size = 0
            chunks = []
            async for chunk in request.stream():
                size += len(chunk)
                if size >= limit:
                    return JSONResponse({"error": "요청이 너무 큽니다."}, status_code=413)
                chunks.append(chunk)
            request._body = b"".join(chunks)
        return await call_next(request)

    @app.exception_handler(DomainError)
    async def domain_error(request, error):
        return JSONResponse({"error": error.message}, status_code=error.status, headers={"Cache-Control": "no-store"})

    def api(operation: str, request: Request, body: dict):
        # FastAPI parses JSON; per-operation Pydantic contracts reject extra owner,
        # amount and recipient fields instead of silently ignoring changed approvals.
        try:
            schema = Login if operation == "login" else INPUTS.get(operation)
            require(schema, "경로를 찾을 수 없습니다.", 404)
            if operation.startswith("ai-"):
                # Slow inference and graph checkpoints never hold the bank's writer lock.
                with transaction(engine) as session:
                    authorization = request.headers.get("authorization", "")
                    token = authorization[7:] if authorization.startswith("Bearer ") else ""
                    auth = session.get(AuthSession, hashlib.sha256(token.encode()).hexdigest()) if token else None
                    require(auth and auth.expires > time.time(), "시연 계정으로 로그인해 주세요.", 401)
                    user_id = auth.user_id
                    activate_due(session)
                data = schema.model_validate(body).model_dump()
                assistant = app.state.assistant
                if operation == "ai-status":
                    result = assistant.status()
                elif operation == "ai-evaluation":
                    result = assistant.evaluation()
                elif operation == "ai-list":
                    result = {"workflows": assistant.list(user_id)}
                elif operation == "ai-chat":
                    result = assistant.start(user_id, data)
                elif operation == "ai-ticket-draft":
                    from .ai.support_drafts import reply_draft
                    result = reply_draft(assistant, user_id, data)
                elif operation == "ai-resume":
                    result = assistant.resume(user_id, data["workflowId"], data["approved"])
                else:
                    result = assistant.retry(user_id, data["workflowId"])
                return JSONResponse(result, headers={"Cache-Control": "no-store"})
            with transaction(engine) as session:
                if operation == "login":
                    data = schema.model_validate(body).model_dump()
                    user = session.get(User, data["username"] or data["role"] + "-1")
                    require(data["password"] == "demo-bank" and user and user.role == data["role"], "시연 계정을 확인해 주세요.", 401)
                    import secrets
                    token = secrets.token_urlsafe(32)
                    session.add(AuthSession(token_hash=hashlib.sha256(token.encode()).hexdigest(), user_id=user.id, expires=int(time.time()) + 86400))
                    session.add(LoginEvent(user_id=user.id, body={"at": stamp(), "user": user.id, "role": user.role, "result": "시연 로그인 성공"}))
                    result = {"token": token, "user": {"id": user.id, "role": user.role, "name": user.name}}
                else:
                    authorization = request.headers.get("authorization", "")
                    token = authorization[7:] if authorization.startswith("Bearer ") else ""
                    auth = session.get(AuthSession, hashlib.sha256(token.encode()).hexdigest()) if token else None
                    require(auth and auth.expires > time.time(), "시연 계정으로 로그인해 주세요.", 401)
                    user = session.get(User, auth.user_id)
                    if operation in {"security-sessions", "security-revoke-session"}:
                        sessions = session.scalars(select(AuthSession).where(
                            AuthSession.user_id == user.id, AuthSession.expires > time.time()
                        ).order_by(AuthSession.expires.desc()))
                        if operation == "security-revoke-session":
                            target = next((item for item in sessions if session_reference(item) == body["id"]), None)
                            require(target, "현재 계정의 활성 세션을 찾을 수 없습니다.", 404)
                            is_current = target.token_hash == auth.token_hash
                            session.delete(target)
                            result = {"current": is_current}
                        else:
                            result = {"sessions": [{"id": session_reference(item), "current": item.token_hash == auth.token_hash,
                                                    "expiresAtMs": item.expires * 1000} for item in sessions]}
                    elif operation == "security-revoke-all":
                        revoked = session.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
                        result = {"revoked": revoked.rowcount}
                    else:
                        require(operation in ALLOWED[user.role], "이 역할에서 접근할 수 없는 업무입니다.", 403)
                        data = schema.model_validate(body).model_dump()
                        activate_due(session)
                        result = Banking(session, user).dispatch(operation, data, request.headers.get("idempotency-key"))
            if operation in {"stt-create", "stt-retry"}:
                app.state.transcription.schedule(result["id"], result["attempt"])
            return JSONResponse(result, headers={"Cache-Control": "no-store"})
        except ValidationError:
            raise DomainError("요청 필드와 입력 형식을 확인해 주세요.", 422)

    def typed_endpoint(operation, schema):
        def endpoint(request: Request, body):
            return api(operation, request, body.model_dump())
        endpoint.__annotations__["body"] = schema
        return endpoint

    for operation, schema in {"login": Login, **INPUTS}.items():
        app.add_api_route("/api/" + operation, typed_endpoint(operation, schema), methods=["POST"], name=operation)

    @app.post("/api/logout")
    def logout(request: Request, body: Empty):
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        require(scheme == "Bearer" and token, "시연 계정으로 로그인해 주세요.", 401)
        with transaction(engine) as session:
            auth = session.get(AuthSession, hashlib.sha256(token.encode()).hexdigest())
            if auth:
                session.delete(auth)
        return JSONResponse({"loggedOut": True}, headers={"Cache-Control": "no-store"})

    @app.post("/api/{operation}", include_in_schema=False)
    def unknown_api(operation: str):
        raise DomainError("경로를 찾을 수 없습니다.", 404)

    from fastapi.exceptions import RequestValidationError

    @app.exception_handler(RequestValidationError)
    async def invalid_json(request, error):
        return JSONResponse({"error": "JSON 요청과 입력 형식을 확인해 주세요."}, status_code=422)

    @app.exception_handler(Exception)
    async def unexpected(request, error):
        logging.getLogger(__name__).exception("은행 데모 요청 실패", exc_info=error)
        return JSONResponse({"error": "처리 중 오류가 발생했습니다. 다시 시도해 주세요."}, status_code=500)

    @app.get("/")
    def index():
        built = ROOT / "dist" / "web.html"
        return FileResponse(built if built.exists() else ROOT / "index.html")

    @app.get("/portfolio", include_in_schema=False)
    def portfolio():
        return FileResponse(ROOT / "portfolio.html")

    @app.get("/{filename:path}")
    def asset(filename: str):
        if filename in {"app.js", "style.css", "portfolio.css"}:
            return FileResponse(ROOT / filename)
        require(re.fullmatch(r"assets/[a-zA-Z0-9_-]+\.(?:js|css)", filename), "파일을 찾을 수 없습니다.", 404)
        target = ROOT / "dist" / filename
        require(target.is_file(), "파일을 찾을 수 없습니다.", 404)
        return FileResponse(target)

    return app
