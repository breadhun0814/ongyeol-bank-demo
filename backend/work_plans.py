"""Editable, resumable personal task plans. Every changed ledger step needs its own approval."""
import re
import calendar
from datetime import datetime, timedelta

from pydantic import ValidationError
from sqlalchemy import select

from .domain import DomainError, SEOUL, require, stamp, uid
from .models import Deposit, Invoice, Preview, WorkPlan, WorkTemplate
from .schemas import WorkInput, WorkStep


def parse(text, role="personal"):
    if role == "business":
        return parse_business(text)
    clauses = re.split(r"\s*(?:그리고|그\s*다음|다음으로|→|;|\n|,\s+)\s*|(?<=고)\s*(?=카드|잔액|이번|지난|거래|[가-힣]{2,8}(?:에게|한테))", text)
    if not 2 <= len(clauses) <= 6:
        return None
    steps = []
    for clause in clauses:
        clause = clause.strip(" .!")
        transfer = re.fullmatch(r"([가-힣]{2,8})(?:에게|한테)\s*([1-9]\d*|[1-9]\d{0,2}(?:,\d{3})+)\s*(만|천)?\s*원\s*(?:보내(?:줘|고)|송금(?:해\s*줘|하고)?|이체(?:해\s*줘|하고)?)", clause)
        if transfer:
            steps.append({"kind": "transfer", "recipient": transfer[1], "amount": int(transfer[2].replace(",", "")) * {None: 1, "만": 10000, "천": 1000}[transfer[3]]})
        elif re.fullmatch(r"카드(?:를)?\s*(?:잠가(?:줘|고)?|잠금(?:해\s*줘|하고)?|잠궈줘|잠그고)", clause):
            steps.append({"kind": "card", "locked": True})
        elif re.fullmatch(r"카드(?:를)?\s*(?:잠금\s*)?해제(?:해\s*줘|하고)?", clause):
            steps.append({"kind": "card", "locked": False})
        elif re.fullmatch(r"잔액증명서(?:를)?\s*(?:발급(?:해\s*줘|하고)?|만들어(?:줘|고))", clause):
            steps.append({"kind": "balance-document"})
        elif re.fullmatch(r"잔액(?:을)?\s*(?:알려(?:줘|주고)|조회(?:해\s*줘|하고)?|확인(?:해\s*줘|하고)?)", clause):
            steps.append({"kind": "balance-query"})
        else:
            document = re.fullmatch(r"(?:(이번|지난)\s*달\s*)?(?:이체\s*)?거래내역서(?:를)?\s*(?:발급(?:해\s*줘|하고)?|만들어(?:줘|고))", clause)
            query = re.fullmatch(r"(?:(이번|지난)\s*달\s*)?거래\s*내역(?:을)?\s*(?:보여(?:줘|주고)|조회(?:해\s*줘|하고)?)", clause)
            if not document and not query:
                return None
            match = document or query
            steps.append({"kind": "transactions-document" if document else "transactions-query", "period": {None: "all", "이번": "this-month", "지난": "last-month"}[match[1]]})
    try:
        return WorkInput(name="대화에서 만든 업무", steps=steps).model_dump()
    except ValidationError:
        return None


def parse_business(text):
    clauses = re.split(r"\s*(?:그리고|그\s*다음|다음으로|→|;|\n)\s*|(?<=고)\s*(?=미수금|정산\s*보고서)", text)
    if not 2 <= len(clauses) <= 6:
        return None
    steps, previous = [], None
    for clause in clauses:
        clause = clause.strip(" .!")
        matched = re.fullmatch(r"(INV-[A-Z0-9-]+)\s*(?:(이번|지난)\s*달\s*)?미처리\s*입금(?:을)?\s*정산(?:해\s*줘|하고)?", clause, re.I)
        if matched:
            steps.append({"kind": "settlement", "invoiceId": matched[1].upper(), "selection": "matching-unprocessed", "period": {None: "all", "이번": "this-month", "지난": "last-month"}[matched[2]]})
            previous = len(steps)
        elif re.fullmatch(r"미수금(?:을)?\s*(?:알려(?:줘|주고)|조회(?:해\s*줘|하고)?|확인(?:해\s*줘|하고)?)", clause):
            steps.append({"kind": "receivables-query"})
        elif previous and re.fullmatch(r"정산\s*보고서(?:를)?\s*(?:열어(?:줘|주고)|보여(?:줘|주고))", clause):
            steps.append({"kind": "settlement-report", "sourceStep": previous})
        else:
            return None
    try:
        return WorkInput(name="대화에서 만든 기업 업무", steps=steps).model_dump()
    except ValidationError:
        return None


def normalize(steps):
    result=[WorkStep.model_validate(step).model_dump() for step in steps]
    for step in result:
        if step['kind']=='transfer':step['sourceAccountId']=step.get('sourceAccountId') or 'DEMO-CHECKING'
    return result


def validate_role(bank, steps):
    corporate = {"settlement", "batch-settlement", "receivables-query", "settlement-report"}
    require(all((step["kind"] in corporate) == (bank.role == "business") for step in steps), "현재 역할에 맞는 업무 종류를 선택해 주세요.", 403)
    for step in steps:
        if step.get('sourceAccountId'):
            from .checking import owned as checking_owned
            checking_owned(bank,step['sourceAccountId'])
        if step.get("invoiceId"):
            require(bank.s.get(Invoice, (bank.owner, step["invoiceId"])), "이 기업의 청구서를 찾을 수 없습니다.", 404)
        for target in step.get("targets") or []:
            require(bank.s.get(Invoice, (bank.owner, target["invoiceId"])), "이 기업의 청구서를 찾을 수 없습니다.", 404)
        if step.get("settlementId"):
            from .business_records import report
            report(bank, step["settlementId"])
        for identifier in [*(step.get("ids") or []), *([step["depositId"]] if step.get("depositId") else [])]:
            require(bank.s.get(Deposit, (bank.owner, identifier)), "이 기업의 입금을 찾을 수 없습니다.", 404)


def pending_steps(bank, definitions, at):
    result = []
    for definition in definitions:
        kind = definition["kind"]
        step = {"definition": definition, "status": "대기"}
        if kind in {"transactions-document", "transactions-query", "settlement"}:
            step["resolvedMonth"] = relative_month(definition.get("period") or "all", at)
        if kind == "settlement":
            if definition["selection"] == "explicit":
                step["resolvedIds"] = list(definition["ids"])
            else:
                month = step["resolvedMonth"]
                step["resolvedIds"] = [d.id for d in bank.rows(Deposit) if not d.body.get("matched") and d.body.get("invoice") == definition["invoiceId"] and (not month or d.body.get("receivedDate", "")[:7] == month)]
            require(len(step["resolvedIds"]) <= 100, "한 단계에서 입금은 100건까지 선택할 수 있습니다. 기간을 줄이거나 ID를 지정해 주세요.")
        result.append(step)
    return result


def definitions(steps):
    return [s["definition"] for s in steps]


def view(plan):
    steps = plan.body["steps"]
    status = "취소" if plan.body.get("cancelled") else "완료" if all(s["status"] == "완료" for s in steps) else "승인 대기" if plan.body.get("approvalNonce") else "일부 실패" if any(s["status"] == "실패" for s in steps) else "진행 대기"
    approval = plan.body.get("approval") if plan.body.get("approvalNonce") else None
    return {"id": plan.id, "revision": plan.revision, **{k: v for k, v in plan.body.items() if k not in {"approvalNonce", "approval"}}, "status": status,
            "pendingPreview": {k: v for k, v in approval.items() if k != "nonce"} if approval else None}


def template_view(template):
    return {"id": template.id, "revision": template.revision, **template.body}


def owned(bank, model, identifier):
    row = bank.s.get(model, identifier)
    require(row and row.user_id == bank.user.id, "저장한 업무를 찾을 수 없습니다.", 404)
    return row


def checked(bank, model, data):
    row = owned(bank, model, data["id"])
    require(row.revision == data["revision"], "다른 화면에서 변경되었습니다. 새로고침 후 다시 확인해 주세요.", 409)
    return row


def relative_month(period, at):
    today = datetime.fromisoformat(at.replace("Z", "+00:00")).astimezone(SEOUL).date()
    if period == "all":
        return ""
    if period == "last-month":
        today = today.replace(day=1) - timedelta(days=1)
    return today.strftime("%Y-%m")


def create(bank, data, template=None):
    at = stamp()
    normalized = normalize(data["steps"])
    validate_role(bank, normalized)
    steps = pending_steps(bank, normalized, at)
    plan = WorkPlan(id=uid(), user_id=bank.user.id, revision=1, body={"name": data["name"], "steps": steps,
                    "createdAt": at, "asOf": at, "changes": [], "template": {"id": template.id, "revision": template.revision} if template else None})
    bank.s.add(plan)
    return view(plan)


def changed(plan, action, before):
    changes = [*plan.body.get("changes", []), {"action": action, "at": stamp(), "before": before, "after": definitions(plan.body["steps"])}]
    plan.body = {**plan.body, "changes": changes[-30:]}


def revoke(bank, plan):
    approval = plan.body.get("approval") or {}
    for identifier in (approval.get("id"), approval.get("proposal", {}).get("id")):
        preview = bank.s.get(Preview, identifier) if identifier else None
        if preview and preview.user_id == bank.user.id:
            preview.expires = 0


def route(bank, path, data):
    if path == "work-parse":
        parsed = parse(data["text"], bank.role)
        require(parsed, "지원하는 업무를 명확하게 나눠 주세요. 예: 홍길동에게 5만원 보내고 카드 잠가줘. 날짜 예약·조건부·알 수 없는 단계는 자동 분해하지 않습니다.")
        return {**parsed, "method": "규칙 기반 문장 분해 · 실행 전 수정 가능"}
    if path == "work-list":
        plans = list(bank.s.scalars(select(WorkPlan).where(WorkPlan.user_id == bank.user.id)))
        templates = list(bank.s.scalars(select(WorkTemplate).where(WorkTemplate.user_id == bank.user.id)))
        return {"plans": [view(p) for p in sorted(plans, key=lambda p: p.body["createdAt"], reverse=True)],
                "templates": [template_view(t) for t in templates if not t.body.get("deleted")]}
    if path == "work-create":
        return create(bank, data)
    if path == "work-get":
        return view(owned(bank, WorkPlan, data["id"]))
    if path.startswith("template-") and path != "template-save":
        template = checked(bank, WorkTemplate, data)
        require(not template.body.get("deleted"), "삭제된 업무 양식입니다.", 409)
        if path == "template-run":
            return create(bank, template.body, template)
        if path == "template-update":
            validate_role(bank, data["steps"])
        before = {"name": template.body["name"], "steps": template.body["steps"]}
        template.revision += 1
        template.body = {**template.body, **({"name": data["name"], "steps": data["steps"]} if path == "template-update" else {"deleted": True}),
                         "changes": [*template.body.get("changes", []), {"at": stamp(), "before": before}][-30:]}
        return template_view(template)
    plan = checked(bank, WorkPlan, data)
    if path == "template-save":
        require(view(plan)["status"] == "완료", "완료한 업무만 재사용 양식으로 저장할 수 있습니다.", 409)
        template = WorkTemplate(id=uid(), user_id=bank.user.id, revision=1, body={"name": data["name"],
                     "steps": definitions(plan.body["steps"]), "sourcePlanId": plan.id, "createdAt": stamp(), "changes": []})
        bank.s.add(template)
        return template_view(template)
    require(not plan.body.get("cancelled") and view(plan)["status"] != "완료", "종료된 업무는 수정하거나 실행할 수 없습니다.", 409)
    if path == "work-cancel":
        revoke(bank, plan)
        before = definitions(plan.body["steps"])
        plan.body = {**plan.body, "cancelled": True, "approvalNonce": None,
                     "steps": [{**s, "status": "취소"} if s["status"] != "완료" else s for s in plan.body["steps"]]}
        plan.revision += 1
        changed(plan, "남은 단계 취소", before)
        return view(plan)
    if path == "work-update":
        previous = plan.body["steps"]
        completed = next((i for i, s in enumerate(previous) if s["status"] != "완료"), len(previous))
        validate_role(bank, data["steps"])
        require(len(data["steps"]) > completed and normalize(data["steps"][:completed]) == normalize(definitions(previous[:completed])), "완료한 단계는 보존해야 합니다. 남은 단계만 변경해 주세요.", 409)
        revoke(bank, plan)
        steps = previous[:completed] + pending_steps(bank, data["steps"][completed:], plan.body["asOf"])
        plan.body = {**plan.body, "name": data["name"], "steps": steps, "approvalNonce": None}
        plan.revision += 1
        changed(plan, "이번 실행 수정", definitions(previous))
        return view(plan)
    index = next(i for i, step in enumerate(plan.body["steps"]) if step["status"] != "완료")
    step = plan.body["steps"][index]
    definition = step["definition"]
    kind = definition["kind"]
    proposal, operation = {}, None
    revoke(bank, plan)
    try:
        if kind == "transfer":
            proposal = bank.dispatch("transfer-preview", {"recipient": definition["recipient"], "amount": definition["amount"], 'sourceAccountId':definition.get('sourceAccountId') or 'DEMO-CHECKING'})
            operation = "transfer-confirm"
        elif kind == "settlement":
            require(step["resolvedIds"], "시작할 때 선택 조건에 맞는 미처리 입금이 없었습니다. 이번 실행을 수정해 대상을 다시 선택해 주세요.", 409)
            proposal = bank.dispatch("match-preview", {"ids": step["resolvedIds"], "invoiceId": definition["invoiceId"], "overrideReason": definition.get("overrideReason") or ""})
            operation = "match-confirm"
        elif kind == "batch-settlement":
            proposal = bank.dispatch("batch-match-preview", {
                "depositId": definition["depositId"], "targets": definition["targets"],
                "overrideReason": definition.get("overrideReason") or "",
            })
            operation = "batch-match-confirm"
        elif kind == "receivables-query":
            proposal = {"invoiceId": definition.get("invoiceId")}
        elif kind == "settlement-report":
            from .business_records import report
            identifier = definition.get("settlementId")
            if definition.get("sourceStep"):
                source = plan.body["steps"][definition["sourceStep"]-1]
                require(source["status"] == "완료" and source["definition"]["kind"] in {"settlement", "batch-settlement"}, "앞선 정산 단계를 먼저 완료해 주세요.", 409)
                if source["definition"]["kind"] == "batch-settlement":
                    identifiers = [item["settlementId"] for item in source["result"]["settlements"]]
                    for item in identifiers:
                        report(bank, item)
                    proposal = {"settlementIds": identifiers, "batchId": source["result"]["batchId"]}
                    identifier = None
                else:
                    identifier = source["result"]["settlementId"]
            if identifier:
                report(bank, identifier)
                proposal = {"settlementId": identifier}
        elif kind == "card":
            if bank.account().locked == definition["locked"]:
                proposal = {"noChange": True, "locked": definition["locked"], "version": bank.account().version}
            else:
                proposal = bank.dispatch("card-preview", {})
                operation = "card-confirm"
        elif kind in {"balance-query", "transactions-query"}:
            proposal = {"kind": kind, "month": step.get("resolvedMonth", "")}
        else:
            proposal = {"kind": "balance" if kind == "balance-document" else "transactions", "month": step.get("resolvedMonth", "")}
    except DomainError as error:
        steps = [*plan.body["steps"]]
        steps[index] = {**step, "status": "실패", "error": error.message}
        plan.body = {**plan.body, "steps": steps, "approvalNonce": None}
        plan.revision += 1
        return {"failed": True, "error": error.message, "plan": view(plan)}
    nonce = uid()
    if operation:
        tool_preview = bank.s.get(Preview, proposal["id"])
        tool_preview.body = {**tool_preview.body, "workPlanId": plan.id}
    plan.revision += 1
    approval = {"planId": plan.id, "revision": plan.revision, "index": index, "nonce": nonce,
                "definition": definition, "proposal": proposal, "operation": operation}
    preview = bank.preview("work-preview", approval)
    plan.body = {**plan.body, "approvalNonce": nonce, "approval": {"id": preview["id"], **approval}}
    return {**preview, "plan": view(plan)}


def confirm(bank, data):
    plan = owned(bank, WorkPlan, data["planId"])
    require(plan.revision == data["revision"] and plan.body.get("approvalNonce") == data["nonce"] and not plan.body.get("cancelled"),
            "업무 내용이 변경되었습니다. 미리보기를 다시 생성해 주세요.", 409)
    index, proposal = data["index"], data["proposal"]
    step = plan.body["steps"][index]
    require(step["status"] != "완료" and step["definition"] == data["definition"], "단계가 변경되었습니다. 다시 확인해 주세요.", 409)
    try:
        with bank.s.begin_nested():
            if data["operation"]:
                result = bank.dispatch(data["operation"], {"id": proposal["id"]}, work_plan_id=plan.id)
            elif step["definition"]["kind"] == "card":
                require(bank.account().locked == proposal["locked"] and bank.account().version == proposal["version"], "카드 상태가 변경되었습니다. 다시 확인해 주세요.", 409)
                result = {"locked": proposal["locked"], "noChange": True}
            elif step["definition"]["kind"] == "balance-query":
                result = {"balance": bank.account().balance, "at": stamp(), "version": bank.account().version}
            elif step["definition"]["kind"] == "transactions-query":
                from .ledger import search
                month = proposal["month"]
                filters = {}
                if month:
                    year, number = map(int, month.split("-"))
                    filters = {"fromDate": month+"-01", "toDate": month+"-"+str(calendar.monthrange(year, number)[1])}
                result = search(bank, filters)
            elif step["definition"]["kind"] == "receivables-query":
                from .business_records import receivables
                result = receivables(bank, proposal.get("invoiceId"))
            elif step["definition"]["kind"] == "settlement-report":
                from .business_records import report
                if proposal.get("settlementIds"):
                    reports = [report(bank, identifier) for identifier in proposal["settlementIds"]]
                    result = {"batchId": proposal["batchId"], "reports": reports, "total": sum(item["total"] for item in reports)}
                else:
                    result = report(bank, proposal["settlementId"])
            else:
                result = bank.route("statement", proposal)
        updated = {**step, "status": "완료", "result": result, "finishedAt": stamp()}
        updated.pop("error", None)
    except DomainError as error:
        updated = {**step, "status": "실패", "error": error.message}
    steps = [*plan.body["steps"]]
    steps[index] = updated
    plan.body = {**plan.body, "steps": steps, "approvalNonce": None, "approval": None}
    plan.revision += 1
    return {"failed": updated["status"] == "실패", "plan": view(plan), **({"error": updated["error"]} if updated.get("error") else {})}
