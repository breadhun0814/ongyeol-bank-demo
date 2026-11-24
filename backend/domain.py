"""Deterministic demo tools. All access scopes come from the authenticated user."""
import hashlib
import json
import re
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select

from .models import (Account, Deposit, Idempotency, Invoice, Message, Meta, Notice,
                     Organization, Preview, Schedule, Settlement, Ticket, Transfer, User)

SEOUL = timezone(timedelta(hours=9))
CONFIRMS = {"transfer-confirm": "transfer-preview", "schedule-confirm": "schedule-preview",
            "cancel-confirm": "cancel-preview", "card-confirm": "card-preview",
            "rule-approve": "rule-test", "match-confirm": "match-preview"}
CONFIRMS.update({f"recurring{suffix}-confirm": f"recurring{suffix}-preview" for suffix in ("", "-update", "-stop")})
CONFIRMS["work-confirm"] = "work-preview"
CONFIRMS.update({f"{kind}-confirm": f"{kind}-preview" for kind in ("invoice", "deposit")})
CONFIRMS.update({f"savings-{action}-confirm": f"savings-{action}-preview" for action in ("open", "close")})
CONFIRMS.update({"rule-disable-confirm": "rule-disable-preview", "settlement-correction-confirm": "settlement-correction-preview"})
CARD_ACTIONS = ("limit", "lost", "replacement", "payment", "cancel")
CONFIRMS.update({f"card-{action}-confirm": f"card-{action}-preview" for action in (*CARD_ACTIONS, "reissue")})
ALLOWED = {
    "personal": {"state", "chat", "ticket", "receipt", "statement", "transfer-preview", "transfer-confirm",
                 "schedule-preview", "schedule-confirm", "cancel-preview", "cancel-confirm", "card-preview", "card-confirm"},
    "business": {"state", "chat", "rule-test", "rule-approve", "match-preview", "match-confirm"},
    "staff": {"state", "chat", "reply"},
    "admin": {"state", "chat", "reply", "clock", "delay", "assign-ticket"},
}
for _permissions in ALLOWED.values():
    _permissions.update({"ai-status", "ai-list", "ai-evaluation", "ai-chat", "ai-resume", "ai-retry"})
for _role in ("personal", "staff", "admin"):
    ALLOWED[_role].add("attachment-read")
ALLOWED["personal"].update({"recurring-history", *[f"recurring{suffix}-{stage}" for suffix in ("", "-update", "-stop") for stage in ("preview", "confirm")]})
ALLOWED["personal"].update({"work-create", "work-update", "work-list", "work-parse", "work-get", "work-preview", "work-confirm", "work-cancel", "template-save", "template-run", "template-update", "template-delete"})
ALLOWED["business"].update({p for p in ALLOWED["personal"] if p.startswith(("work-", "template-"))})
ALLOWED["business"].update({f"{kind}-{stage}" for kind in ("invoice", "deposit") for stage in ("preview", "confirm")})
ALLOWED["business"].update({"rule-disable-preview", "rule-disable-confirm", "settlement-correction-preview", "settlement-correction-confirm"})
ALLOWED["personal"].update({f"card-{action}-{stage}" for action in CARD_ACTIONS for stage in ("preview", "confirm")})
ALLOWED["admin"].update({"card-reissue-preview", "card-reissue-confirm"})
ALLOWED["personal"].update({"payee-create", "payee-delete", "ledger-search"})
ALLOWED["personal"].update({"transaction-details", "transaction-annotate"})
ALLOWED["personal"].update({"preferences-update", "notifications-read", "notifications-read-all", "login-history"})
ALLOWED["personal"].add("financial-summary")
ALLOWED["personal"].update({"alert-list", "alert-create", "alert-update", "alert-delete"})
ALLOWED["personal"].update({f"savings-{action}-{stage}" for action in ("open", "close") for stage in ("preview", "confirm")})
READ_ONLY = {"state", "receipt", "statement", "work-list", "work-get", "work-parse", "recurring-history",
             "ledger-search", "transaction-details", "login-history", "financial-summary", "alert-list", "attachment-read"}


class DomainError(Exception):
    def __init__(self, message, status=400):
        self.message, self.status = message, status


def require(condition, message, status=400):
    if not condition:
        raise DomainError(message, status)


def uid():
    return str(uuid4())


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def won(value):
    return f"{value:,}원"


def search_policies(query, at=None):
    as_of = datetime.fromisoformat(at.replace("Z", "+00:00")).astimezone(SEOUL).date().isoformat() if at else datetime.now(SEOUL).date().isoformat()
    searchable = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", query))
    ranked = []
    for doc in json.loads((Path(__file__).resolve().parents[1] / "policy-data.json").read_text(encoding="utf-8")):
        if doc["effective"] > as_of or doc.get("until", "9999") <= as_of:
            continue
        score = sum(len(term) for term in doc["terms"] if term in searchable)
        if score:
            ranked.append({**{k: v for k, v in doc.items() if k not in {"terms", "until"}},
                           "id": f'{doc["id"]}-v{doc["version"]}', "score": score})
    ranked.sort(key=lambda doc: (-doc["score"], doc["id"]))
    return {"asOf": as_of, "matches": ranked[:3]}


def transfer_body(row):
    return {"id": row.id, **row.body, "amount": row.amount}


class Banking:
    def __init__(self, session, user):
        self.s, self.user = session, user
        self.owner, self.role = user.owner, user.role

    def account(self, owner=None):
        return self.s.get(Account, owner or self.owner)

    def org(self):
        return self.s.get(Organization, self.owner)

    def rows(self, model, owner=None):
        return list(self.s.scalars(select(model).where(model.owner == (owner or self.owner))))

    def transfers(self, owner=None):
        return sorted((transfer_body(t) for t in self.rows(Transfer, owner)), key=lambda t: t["at"], reverse=True)

    def audience(self):
        return self.owner if self.role in {"personal", "business"} else self.user.id

    def history(self, audience=None):
        from .ai.scope import visible_cached_response
        return [visible_cached_response(self, m.body) for m in self.s.scalars(select(Message).where(Message.audience == (audience or self.audience())).order_by(Message.sequence))]

    def message(self, text, owner=None, **extra):
        body = {"id": uid(), "at": stamp(), "text": text, **extra}
        self.s.add(Message(id=body["id"], audience=owner or self.audience(), body=body))
        self.s.flush()
        return body

    def notify(self, owner, text):
        from .preferences import view
        if view(self, owner)["notifications"]:
            self.s.add(Notice(id=uid(), owner=owner, body={"text": text, "at": stamp(), "readAt": None}))

    def evidence(self, ids, scope, owner=None):
        version = self.account(owner).version if owner or self.role == "personal" else self.org().version if self.role == "business" else 1
        return {"ids": ids, "scope": scope, "version": version, "at": stamp(), "model": "합성 데모 · 규칙 기반"}

    def day(self):
        return self.s.get(Meta, "clock").body["day"]

    def visible_tickets(self):
        query = select(Ticket)
        if self.role == "personal":
            query = query.where(Ticket.owner == self.owner)
        elif self.role == "staff":
            query = query.where(Ticket.assignee == self.user.id)
        return list(self.s.scalars(query))

    def ticket_body(self, ticket):
        from .attachments import listed
        return {"id": ticket.id, "owner": ticket.owner, "transferId": ticket.transfer_id,
                "assignee": ticket.assignee, **ticket.body, "attachments": listed(self, ticket.id)}

    def view(self):
        from .cards import state as card_state
        from .ledger import payees, search as ledger_search
        from .preferences import view as preference_view, notifications
        from .recurring import clock_date, view as plan_view
        from .models import RecurringPlan
        if self.role == "personal":
            a = self.account()
            from .savings import state as savings_state
            notification_items = notifications(self)
            return {"balance": a.balance, "locked": a.locked, "transfers": self.transfers(),
                    "notices": [n["text"] for n in notification_items], "messages": self.history(),
                    "schedules": [transfer_body(t) for t in self.rows(Schedule)], "day": self.day(),
                    "clockDate": clock_date(self).isoformat(), "recurringPlans": [plan_view(p) for p in sorted(self.rows(RecurringPlan), key=lambda p: (p.body["status"] != "진행 중", p.body["createdAt"]), reverse=False)],
                    "card": card_state(self), "savings": savings_state(self),
                    "payees": payees(self), "ledger": ledger_search(self, {}), "accountVersion": a.version,
                    "preferences": preference_view(self), "notifications": notification_items,
                    "tickets": [{k: v for k, v in self.ticket_body(t).items() if k in {"id", "subject", "status", "reply", "assignee", "attachments", "transferId", "at"}} for t in self.visible_tickets()]}
        if self.role == "business":
            from .reconciliation import state as reconciliation_state
            return {"businessDate": datetime.now(SEOUL).date().isoformat(), "messages": self.history(), "invoices": [{"id": i.id, "amount": i.amount, "paid": i.paid, **i.body} for i in self.rows(Invoice)],
                    "deposits": [{"id": d.id, "amount": d.amount, **d.body} for d in self.rows(Deposit)],
                    "settlements": [{"id": t.id, "total": t.total, **t.body} for t in reversed(self.rows(Settlement))],
                    "rule": self.org().rule, "version": self.org().version, **reconciliation_state(self)}
        tickets = []
        for ticket in self.visible_tickets():
            transfer = self.s.get(Transfer, ticket.transfer_id) if ticket.transfer_id else None
            policy = search_policies("이체 출금 수취", transfer.body["at"])["matches"][:1] if transfer else []
            sources = [{"source": p["title"], "detail": f'v{p["version"]} · {p["article"]} · {p["text"]}'} for p in policy]
            sources += ([{"source": "합성 통화 전사", "detail": "재생 위치 00:18 · 이체 확인증 문의"},
                        {"source": "가상 웹채팅 원문", "detail": "발송 시각 미확인 · 이체가 출금되었는지 확인하고 싶습니다."}] if transfer else
                        [{"source": "고객 문의 원문", "detail": ticket.body["subject"]+" · 접수 시각 "+ticket.body["at"]}])
            tickets.append({**self.ticket_body(ticket), "transfer": transfer_body(transfer) if transfer else None, "evidence": sources})
        from .cards import info as card_info
        return {"messages": self.history(), "tickets": tickets, "day": self.day(), "clockDate": clock_date(self).isoformat(),
                "cards": [{"customerId": owner, **card_info(self, owner)} for owner in ("customer-1", "customer-2")] if self.role == "admin" else [],
                "delayed": self.account("customer-1").delayed,
                "staff": [{"id": u.id, "name": u.name} for u in self.s.scalars(select(User).where(User.role == "staff"))] if self.role == "admin" else []}

    def preview(self, kind, body):
        preview = Preview(id=uid(), user_id=self.user.id, kind=kind, body=body, expires=int(time.time()) + 600)
        self.s.add(preview)
        return {"id": preview.id, **body}

    def execute_transfer(self, data, owner=None):
        owner = owner or self.owner
        account = self.account(owner)
        require(account.balance >= data["amount"], "가상 잔액이 부족합니다.", 409)
        account.balance -= data["amount"]
        account.version += 1
        entry = Transfer(id=uid(), owner=owner, amount=data["amount"],
                         body={"recipient": data["recipient"], "at": stamp(), "status": "처리 완료", "recipientStatus": "미확인"})
        self.s.add(entry)
        from .alerts import evaluate
        evaluate(self, owner, "transfer", data["amount"], account.balance+data["amount"], account.balance, "transfer:"+entry.id)
        self.notify(owner, data["recipient"] + "님에게 " + won(data["amount"]) + " 이체 완료")
        return transfer_body(entry)

    def dispatch(self, path, data, key=None, work_plan_id=None):
        require(path in ALLOWED[self.role], "이 역할에서 접근할 수 없는 업무입니다.", 403)
        # Queries must recheck current assignment and return current data even when
        # a client supplies a mutation header. Older query caches are ignored too.
        if path in READ_ONLY:
            key = None
        if path == "reply":
            require(any(ticket.id == data["id"] for ticket in self.visible_tickets()), "현재 배정된 문의를 찾을 수 없습니다.", 404)
        # Confirmation ID itself is a durable idempotency key, scoped to a principal.
        key = key or ("confirm:" + data["id"] if path in CONFIRMS else None)
        fingerprint = hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        if key:
            require(0 < len(key) <= 200, "멱등성 키를 확인해 주세요.")
            cached = self.s.scalar(select(Idempotency).where(Idempotency.user_id == self.user.id, Idempotency.key == key))
            if cached:
                require(cached.operation == path and cached.fingerprint == fingerprint, "같은 멱등성 키의 요청 내용이 바뀌었습니다.", 409)
                return cached.result
        if path in CONFIRMS:
            saved = self.s.get(Preview, data["id"])
            require(saved and saved.user_id == self.user.id and saved.kind == CONFIRMS[path] and saved.expires > time.time(), "미리보기를 다시 생성해 주세요.", 409)
            require(not saved.body.get("workPlanId") or saved.body["workPlanId"] == work_plan_id,
                    "저장한 업무의 해당 단계에서 확인해 주세요.", 403)
            # Independent of a supplied header key, a preview may execute only once.
            implicit = "confirm:" + saved.id
            canonical = self.s.scalar(select(Idempotency).where(Idempotency.user_id == self.user.id, Idempotency.key == implicit))
            result = canonical.result if canonical else self.confirm(path, saved.body)
            if not canonical and key != implicit:
                self.s.add(Idempotency(user_id=self.user.id, key=implicit, operation=path, fingerprint=fingerprint, result=result))
        else:
            result = self.route(path, data)
        if key:
            self.s.add(Idempotency(user_id=self.user.id, key=key, operation=path, fingerprint=fingerprint, result=result))
        self.s.flush()
        return result

    def confirm(self, path, data):
        if path.startswith("savings-"):
            from .savings import confirm
            return confirm(self, path, data)
        if path.startswith("card-") and path != "card-confirm":
            from .cards import confirm
            return confirm(self, path, data)
        if path in {"rule-approve", "rule-disable-confirm", "settlement-correction-confirm"}:
            from .reconciliation import confirm
            return confirm(self, path, data)
        if path == "work-confirm":
            from .work_plans import confirm
            return confirm(self, data)
        if path.startswith("recurring"):
            from .recurring import confirm
            return confirm(self, path, data)
        if path == "transfer-confirm":
            require(self.account().balance == data["balance"] and self.account().version == data["version"], "잔액이 바뀌었습니다. 다시 미리보기를 생성해 주세요.", 409)
            entry = self.execute_transfer(data)
            if data.get("fromChat"):
                self.message("가상 이체가 처리되었습니다. 수취 확인은 미확인입니다.", transferId=entry["id"], evidence=self.evidence([entry["id"]], "입출금계좌 · 가상 이체"))
            return entry
        if path == "schedule-confirm":
            require(data["day"] > self.day(), "예약일이 지났습니다. 다시 미리보기를 생성해 주세요.", 409)
            entry = Schedule(id=uid(), owner=self.owner, amount=data["amount"], body={k: v for k, v in data.items() if k != "amount"} | {"status": "예약 중"})
            self.s.add(entry)
            return transfer_body(entry)
        if path == "cancel-confirm":
            row = self.s.get(Schedule, data["scheduleId"])
            require(row and row.owner == self.owner and row.body["status"] == "예약 중", "예약이 이미 처리되었습니다.", 409)
            row.body = {**row.body, "status": "취소 완료"}
            return transfer_body(row)
        if path == "card-confirm":
            from .cards import profile, info, audit
            require(self.account().locked != data["locked"] and self.account().version == data["version"], "카드 상태가 바뀌었습니다. 다시 미리보기를 생성해 주세요.", 409)
            require(not profile(self).body["lost"], "분실 신고한 카드는 재발급 후에 해제할 수 있습니다.", 409)
            before = info(self)
            self.account().locked = data["locked"]
            self.account().version += 1
            profile(self).revision += 1
            audit(self, self.owner, "카드 잠금" if data["locked"] else "카드 잠금 해제", before)
            return data
        if path == "match-confirm":
            from .business_records import match_confirm
            return match_confirm(self, data)
        if path in {"invoice-confirm", "deposit-confirm"}:
            from .business_records import confirm
            return confirm(self, path, data)
        raise DomainError("업무를 찾을 수 없습니다.", 404)

    def route(self, path, data):
        if path == "attachment-read":
            from .attachments import read
            return read(self, data["id"])
        if path.startswith("alert-"):
            from .alerts import route
            return route(self, path, data)
        if path.startswith("savings-"):
            from .savings import route
            return route(self, path, data)
        if path == "financial-summary":
            from .financial_summary import summary
            return summary(self, data)
        if path in {"preferences-update", "notifications-read", "notifications-read-all", "login-history"}:
            from .preferences import route
            return route(self, path, data)
        if path.startswith(("payee-", "transaction-")) or path == "ledger-search":
            from .ledger import route
            return route(self, path, data)
        if path.startswith("card-") and path != "card-preview":
            from .cards import route
            return route(self, path, data)
        if path in {"rule-test", "rule-disable-preview", "settlement-correction-preview"}:
            from .reconciliation import route
            return route(self, path, data)
        if path.startswith(("work-", "template-")):
            from .work_plans import route
            return route(self, path, data)
        if path.startswith("recurring"):
            from .recurring import route
            return route(self, path, data)
        if path == "state":
            return self.view()
        if path == "chat":
            self.message(data["text"], user=True)
            result = self.personal_chat(data) if self.role == "personal" else self.other_chat(data)
            if self.role != "personal":
                self.message(**{k: v for k, v in result.items() if k != "proposal"})
                history = list(self.s.scalars(select(Message).where(Message.audience == self.audience()).order_by(Message.sequence)))
                for old in history[:-200]:
                    self.s.delete(old)
            return result
        if path == "transfer-preview":
            require(data["amount"] <= self.account().balance, "받는 분과 금액을 확인해 주세요. 가상 잔액은 " + won(self.account().balance) + "입니다.")
            return self.preview(path, {**data, "balance": self.account().balance, "version": self.account().version})
        if path == "schedule-preview":
            return self.preview(path, {"recipient": data["recipient"], "amount": data["amount"], "day": self.day() + data["days"]})
        if path == "cancel-preview":
            row = self.s.get(Schedule, data["scheduleId"])
            require(row and row.owner == self.owner and row.body["status"] == "예약 중", "취소할 예약을 찾을 수 없습니다.", 409)
            return self.preview(path, {"scheduleId": row.id, "recipient": row.body["recipient"], "amount": row.amount})
        if path == "card-preview":
            from .cards import profile
            require(not profile(self).body["lost"], "분실 신고한 카드는 재발급 후에 해제할 수 있습니다.", 409)
            return self.preview(path, {"locked": not self.account().locked, "version": self.account().version})
        if path == "ticket":
            transfer = self.s.get(Transfer, data["transferId"]) if data.get("transferId") else None
            require(not data.get("transferId") or transfer and transfer.owner == self.owner, "문의 내용과 공유할 거래를 확인해 주세요.", 404)
            ticket = Ticket(id=uid(), owner=self.owner, transfer_id=transfer.id if transfer else None, assignee="staff-1",
                            body={"subject": data["subject"], "status": "접수", "at": stamp(), "reviews": []})
            self.s.add(ticket)
            from .attachments import add
            add(self, ticket, data.get("attachments", []))
            self.message("거래 문의가 접수되었습니다." if transfer else "일반 문의가 접수되었습니다.", ticketId=ticket.id)
            return {"id": ticket.id}
        if path == "receipt":
            t = self.s.get(Transfer, data["id"])
            require(t and t.owner == self.owner, "거래를 찾을 수 없습니다.", 404)
            return transfer_body(t)
        if path == "statement":
            document = {"kind": data["kind"], "issuedAt": stamp(), "account": "온결 입출금", "currency": "KRW", "version": self.account().version}
            if data["kind"] == "balance":
                return {**document, "balance": self.account().balance}
            transfers = [t for t in self.transfers() if not data["month"] or datetime.fromisoformat(t["at"].replace("Z", "+00:00")).astimezone(SEOUL).strftime("%Y-%m") == data["month"]]
            return {**document, "month": data["month"], "transfers": transfers, "total": sum(t["amount"] for t in transfers)}
        if path == "clock":
            from .recurring import advance
            day = self.day() + data["days"]
            advance(self, day)
            clock = self.s.get(Meta, "clock")
            clock.body = {**clock.body, "day": day}
            return {"day": day}
        if path == "assign-ticket":
            ticket = self.s.get(Ticket, data["id"])
            assignee = self.s.get(User, data["assignee"]) if data["assignee"] else None
            require(ticket and ticket.body["status"] == "접수", "배정할 접수 문의를 찾을 수 없습니다.", 404)
            require(data["assignee"] is None or assignee and assignee.role == "staff", "담당 직원을 확인해 주세요.")
            review = {"action": "배정", "from": ticket.assignee, "to": data["assignee"], "by": self.user.id, "at": stamp()}
            ticket.assignee = data["assignee"]
            ticket.body = {**ticket.body, "reviews": [*ticket.body.get("reviews", []), review]}
            return self.ticket_body(ticket)
        if path == "reply":
            ticket = next((t for t in self.visible_tickets() if t.id == data["id"]), None)
            require(ticket, "배정된 문의를 찾을 수 없습니다.", 404)
            require(ticket.body["status"] == "접수", "접수된 문의와 답변을 확인해 주세요.", 409)
            ticket.body = {**ticket.body, "status": "답변 완료", "reply": data["reply"],
                           "reviews": [*ticket.body.get("reviews", []), {"action": "답변 확정", "by": self.user.id, "at": stamp()}]}
            t = self.s.get(Transfer, ticket.transfer_id) if ticket.transfer_id else None
            docs = search_policies("이체 출금 수취", t.body["at"])["matches"][:1] if t else []
            return self.message(data["reply"], owner=ticket.owner, ticketId=ticket.id, type="reply", evidence={
                **self.evidence([*([t.id] if t else [ticket.id]), *[d["id"] for d in docs]], "직원 검토 · 선택 이체의 거래일 기준" if t else "직원 검토 · 일반 문의 원문 확인", ticket.owner), "documents": docs})
        if path == "delay":
            a = self.account("customer-1")
            require(not a.delayed, "이미 반영되었습니다.", 409)
            a.delayed, a.version = True, a.version + 1
            affected = [m for m in self.history(a.owner) if m.get("type") == "rent" and not m["evidence"]["ids"]]
            for prior in affected:
                self.message("지연 거래 반영으로 정정합니다. 지난달 월세 출금 1건 · " + won(650000), owner=a.owner,
                             type="correction", prior=prior["id"], evidence=self.evidence(["RENT-1103"], "입출금계좌 · 지난달 · 월세", a.owner))
            return {"corrected": len(affected)}
        if path == "match-preview":
            from .business_records import match_preview
            return match_preview(self, data)
        if path in {"invoice-preview", "deposit-preview"}:
            from .business_records import route
            return route(self, path, data)
        raise DomainError("업무를 찾을 수 없습니다.", 404)

    def personal_chat(self, data):
        text, selected = data["text"], data.get("selected")
        transfers = self.transfers()
        transfer = next((t for t in transfers if t["id"] == selected), None)
        require(not selected or transfer, "선택 거래를 찾을 수 없습니다.", 404)
        from .ai.scope import financial_scope_warning, foreign_lookup
        if foreign_lookup(text):
            return self.message("다른 고객의 잔액이나 거래는 조회할 수 없습니다. 현재 로그인한 고객의 계좌 범위에서 요청해 주세요.")
        scope_warning = financial_scope_warning(text, self.role)
        if scope_warning:
            return self.message(scope_warning, status="미조회")
        from .work_plans import parse as parse_work
        parsed = parse_work(text)
        if parsed:
            plan = self.dispatch("work-create", parsed)
            return self.message("여러 요청을 규칙 기반으로 나눠 업무 계획에 저장했습니다. 순서와 대상을 수정하고 각 단계의 내용을 확인해 주세요. 아직 실행하지 않았습니다.", workPlanId=plan["id"])
        if re.search("이체|송금|보내", text) and re.search(r"매일|매주|매달|매월|반복|정기|내일|모레|예약|\d+\s*일\s*(?:후|뒤)|다음\s*(?:주|달)", text) and not re.search("약관|조항|규정|방법|어떻게", text):
            return self.message("예약·반복 요청은 즉시 이체로 실행하지 않습니다. 이체 메뉴에서 ‘1회 예약’ 또는 ‘반복 이체’를 선택해 날짜·주기·횟수를 확인해 주세요.")
        if re.fullmatch(r"잔액증명서(?:\s*발급)?", text):
            document = self.route("statement", {"kind": "balance"})
            return self.message("발급 시점의 가상 원화 잔액은 " + won(document["balance"]) + "입니다.", statement=document, evidence=self.evidence(["DEMO-CHECKING"], "온결 입출금 · 발급 시점 잔액"))
        if re.fullmatch(r"(?:(?:내|현재)\s*)?(?:(?:총|전체|입출금|예금)\s*)?(?:잔액|자산)(?:을)?\s*(?:알려\s*줘|조회|확인)?", text):
            from .savings import balance_answer
            return self.message(**balance_answer(self, text))
        if re.search("약관|조항|규정", text):
            start = time.perf_counter()
            query = "이체 " + text if transfer and not re.search("이체|송금|예약|카드", text) else text
            result = search_policies(query, transfer["at"] if transfer else None)
            docs = result["matches"]
            return self.message(docs[0]["text"] if docs else "관련 약관을 찾지 못했습니다. 이체, 예약 이체, 카드 중 어떤 업무인지 알려 주세요.", evidence={
                **self.evidence([d["id"] for d in docs], "선택 이체의 거래일 기준" if transfer else "조회일 기준 고객용 가상 문서"),
                "documents": docs, "trace": {"tool": "가상 약관 키워드 검색", "intent": "문서 근거 조회", "asOf": result["asOf"], "count": len(docs), "elapsedMs": round((time.perf_counter() - start) * 1000, 2)}})
        if re.search("월세|지연 거래", text):
            delayed = self.account().delayed
            return self.message("지난달 월세 출금 1건 · " + won(650000) if delayed else "지난달 월세 조회 결과 0건입니다. 지연 거래가 반영될 수 있습니다.", type="rent", evidence=self.evidence(["RENT-1103"] if delayed else [], "입출금계좌 · 지난달 · 월세"))
        if "확인증" in text:
            ordinal = re.search(r"(?:([1-9]\d*)|([첫두세네]))\s*번째", text)
            if ordinal:
                prior = next((m for m in reversed(self.history()) if m.get("type") == "transfer-search"), {})
                index = int(ordinal[1]) if ordinal[1] else "첫두세네".index(ordinal[2]) + 1
                items = prior.get("items", [])
                transfer = next((t for t in transfers if index <= len(items) and t["id"] == items[index - 1]["id"]), None)
            elif not selected and not re.search("번째|그중", text):
                transfer = transfers[0] if transfers else None
            if re.search("번째|그중", text) and (not ordinal or not transfer):
                return self.message("직전 이체 조회 결과에서 발급할 번호를 알려 주세요.")
            if transfer:
                return self.message(transfer["recipient"] + "님 이체 " + won(transfer["amount"]) + " · 은행 처리 완료 · 수취 확인 미확인", transferId=transfer["id"], evidence=self.evidence([transfer["id"]], "입출금계좌 · 선택 거래"))
            return self.message("확인증을 발급할 이체가 없습니다.")
        if re.search(r"이체\s*내역|^(그중|그대로|받는 분|금액)", text):
            return self.transfer_search(text, transfers)
        if "이체" in text:
            fields = re.fullmatch(r"([가-힣]{2,8})에게\s+([1-9]\d*|[1-9]\d{0,2}(?:,\d{3})+)원\s+이체(?:해\s*줘)?[.!]?", text)
            if not fields:
                return self.message("받는 분과 원화 금액을 알려 주세요. 예를 들어 “홍길동에게 50,000원 이체해 줘”라고 입력할 수 있습니다.")
            amount = int(fields[2].replace(",", ""))
            if not 0 < amount <= min(100000000, self.account().balance):
                return self.message("이체 가능 금액을 확인해 주세요. 가상 잔액은 " + won(self.account().balance) + "입니다.", evidence=self.evidence([], "입출금계좌 · 이체 가능 금액"))
            proposal = self.preview("transfer-preview", {"recipient": fields[1], "amount": amount, "balance": self.account().balance, "version": self.account().version, "fromChat": True})
            return self.message("받는 분과 금액을 확인해 주세요.", proposal=proposal)
        return self.message("“지난달 월세 찾아줘” 또는 “이체확인증 발급”으로 조회할 수 있습니다.", status="미조회")

    def transfer_search(self, text, transfers):
        previous = next((m["filters"] for m in reversed(self.history()) if m.get("type") == "transfer-search"), None)
        continuation = re.match(r"^(그중|그대로|받는 분|금액)", text)
        if continuation and not previous:
            return self.message("먼저 이체 내역을 조회해 주세요.")
        filters = dict(previous) if continuation else {"month": None, "recipient": None, "min": None}
        if re.search(r"이번\s*달", text):
            filters["month"] = datetime.now(SEOUL).strftime("%Y-%m")
        if re.search(r"전체\s*기간", text):
            filters["month"] = None
        recipient = re.search(r"받는 분\s+([가-힣]{2,8}?)\s*(?:만)?$", text)
        minimum = re.search(r"(?:금액\s+)?([1-9]\d*|[1-9]\d{0,2}(?:,\d{3})+)원\s*이상", text)
        if "받는 분" in text and not recipient:
            return self.message("받는 분 이름을 지정해 주세요. 예를 들어 “받는 분 홍길동만”으로 조회할 수 있습니다.")
        if re.search("금액|이상|이하|미만", text) and (not minimum or re.search("이하|미만", text)):
            return self.message("“금액 10,000원 이상” 형식으로 최소 금액을 지정해 주세요.")
        if recipient:
            filters["recipient"] = recipient[1]
        if minimum:
            filters["min"] = int(minimum[1].replace(",", ""))
            if not 0 < filters["min"] <= 100000000:
                return self.message("조회 금액을 1원 이상 1억원 이하로 입력해 주세요.")
        matches = [t for t in transfers if (not filters["month"] or datetime.fromisoformat(t["at"].replace("Z", "+00:00")).astimezone(SEOUL).strftime("%Y-%m") == filters["month"]) and
                   (not filters["recipient"] or t["recipient"] == filters["recipient"]) and (not filters["min"] or t["amount"] >= filters["min"])]
        items = [{k: t[k] for k in ["id", "recipient", "amount"]} for t in matches[:10]]
        scope = " · ".join(["입출금계좌", filters["month"] or "전체 기간", "받는 분 " + filters["recipient"] if filters["recipient"] else "모든 수취인", won(filters["min"]) + " 이상" if filters["min"] else "모든 금액"])
        return self.message(f"이체 내역 {len(matches)}건" + (" · 최근 10건 표시" if len(matches) > 10 else ""), type="transfer-search", filters=filters, items=items, evidence=self.evidence([t["id"] for t in items], scope))

    def other_chat(self, data):
        text = data["text"]
        from .ai.scope import financial_scope_warning
        scope_warning = financial_scope_warning(text, self.role)
        if scope_warning:
            return {"text": scope_warning, "status": "미조회"}
        if self.role in {"staff", "admin"}:
            if self.role == "admin" and re.search("지연|모의 시계", text):
                delayed = self.account("customer-1").delayed
                return {"text": f'모의 {self.day()}일차 · 지연 월세 데이터 ' + ("반영 완료" if delayed else "반영 대기"), "evidence": self.evidence(["RENT-1103"] if delayed else [], "관리자 시연 데이터", "customer-1")}
            if re.search("문의|접수|답변", text):
                tickets = [t for t in self.visible_tickets() if t.body["status"] == "접수"]
                return {"text": f"답변 대기 문의 {len(tickets)}건 · 고객 문의 검토 화면에서 근거를 확인할 수 있습니다.", "evidence": self.evidence([t.id for t in tickets], "직원 문의 검토 · 접수 상태")}
            return {"text": "“지연 거래 상태”, “모의 시계”, “접수 문의”를 조회할 수 있습니다." if self.role == "admin" else "“접수 문의”로 답변 대기 건을 조회할 수 있습니다."}
        from .work_plans import parse as parse_work
        parsed = parse_work(text, self.role)
        if parsed:
            plan = self.dispatch("work-create", parsed)
            return {"text": "기업 업무 계획을 저장했습니다. 대상을 검토하고 각 단계를 확인해 주세요. 아직 실행하지 않았습니다.", "workPlanId": plan["id"]}
        if re.search(r"정산\s*미리보기", text):
            scope_warning = financial_scope_warning(text, self.role, for_execution=True)
            if scope_warning:
                return {"text": scope_warning, "status": "미조회"}
            ids = re.findall(r"(?<![A-Za-z0-9-])D-[A-Z0-9]+(?![A-Za-z0-9-])", text.upper())
            if not ids:
                return {"text": "미리볼 입금 ID를 알려 주세요. 예를 들어 “D-101 D-102 정산 미리보기”라고 입력하세요."}
            proposal = self.route("match-preview", {"ids": ids})
            saved = self.s.get(Preview, proposal["id"])
            saved.body = {**saved.body, "fromChat": True}
            return {"text": "입금과 정산 후 미수금을 확인해 주세요.", "proposal": {**proposal, "fromChat": True}}
        if re.search("미처리|입금 목록", text):
            amount = re.search(r"(\d{1,3}(?:,\d{3})+|\d+)\s*(만)?\s*원\s*이상", text)
            minimum = int(amount[1].replace(",", "")) * (10000 if amount[2] else 1) if amount else 0
            if (re.search("금액|이상|이하|미만|초과", text) and not amount) or (amount and not 0 < minimum <= 100000000):
                return {"text": "예를 들어 “미처리 중 10만 원 이상”으로 최소 금액을 지정해 주세요."}
            deposits = [{"id": d.id, "amount": d.amount, **d.body} for d in self.rows(Deposit) if not d.body.get("matched") and d.amount >= minimum]
            return {"text": f"미처리 입금 {len(deposits)}건", "deposits": deposits, "evidence": self.evidence([d["id"] for d in deposits], "기업 미처리 입금" + (" · " + won(minimum) + " 이상" if minimum else ""))}
        if re.search("미수금|자금 일정", text):
            from .business_records import receivables_answer
            return receivables_answer(self, text)
        return {"text": "“미처리 중 10만 원 이상”, “D-101 D-102 정산 미리보기”, “미수금”을 요청할 수 있습니다."}
