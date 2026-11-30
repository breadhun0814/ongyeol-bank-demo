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
            "rule-approve": "rule-test", "match-confirm": "match-preview", "batch-match-confirm": "batch-match-preview"}
CONFIRMS.update({f"recurring{suffix}-confirm": f"recurring{suffix}-preview" for suffix in ("", "-update", "-stop")})
CONFIRMS["policy-publish-confirm"] = "policy-publish-preview"
CONFIRMS["remittance-draft-confirm"] = "remittance-draft-preview"
CONFIRMS["work-confirm"] = "work-preview"
CONFIRMS.update({f"{kind}-confirm": f"{kind}-preview" for kind in ("invoice", "deposit")})
CONFIRMS.update({f"savings-{action}-confirm": f"savings-{action}-preview" for action in ("open", "close")})
CONFIRMS.update({"rule-disable-confirm": "rule-disable-preview", "settlement-correction-confirm": "settlement-correction-preview"})
CARD_ACTIONS = ("limit", "lost", "replacement", "payment", "cancel", "product")
CONFIRMS.update({f"card-{action}-confirm": f"card-{action}-preview" for action in (*CARD_ACTIONS, "reissue")})
CONFIRMS["card-issue-confirm"] = "card-issue-preview"
CONFIRMS["savings-link-confirm"] = "savings-link-preview"
CONFIRMS["schedule-update-confirm"] = "schedule-update-preview"
RETAIL_OPERATIONS = ("internal-transfer", "card-controls", "card-dispute")
NEXT_OPERATIONS = ("extra-card-open", "extra-card-update", "extra-card-pay", "extra-card-close", "internal-schedule", "dispute-refund", "internal-recipient-trust", "internal-protection")
CONFIRMS.update({name+"-confirm": name+"-preview" for name in RETAIL_OPERATIONS})
CONFIRMS.update({name+"-confirm": name+"-preview" for name in NEXT_OPERATIONS})
CONFIRMS['transfer-limit-confirm']='transfer-limit-preview'
ALLOWED = {
    "personal": {"state", "chat", "ticket", "receipt", "statement", "transfer-preview", "transfer-confirm",
                 "schedule-preview", "schedule-confirm", "cancel-preview", "cancel-confirm", "card-preview", "card-confirm"},
    "business": {"state", "chat", "rule-test", "rule-approve", "match-preview", "match-confirm", "batch-match-preview", "batch-match-confirm", "advice-match-preview"},
    "staff": {"state", "chat", "reply"},
    "admin": {"state", "chat", "reply", "clock", "delay", "assign-ticket"},
}
for _permissions in ALLOWED.values():
    _permissions.update({"ai-status", "ai-list", "ai-evaluation", "ai-chat", "ai-resume", "ai-retry"})
for _role in ("personal", "staff", "admin"):
    ALLOWED[_role].add("attachment-read")
for _role in ("staff", "admin"):
    ALLOWED[_role].add("ticket-evidence-request")
ALLOWED["personal"].add("ticket-evidence-submit")
ALLOWED["personal"].update({"recurring-history", *[f"recurring{suffix}-{stage}" for suffix in ("", "-update", "-stop") for stage in ("preview", "confirm")]})
ALLOWED["personal"].update({"work-create", "work-update", "work-list", "work-parse", "work-get", "work-preview", "work-confirm", "work-cancel", "template-save", "template-run", "template-update", "template-delete"})
ALLOWED["business"].update({p for p in ALLOWED["personal"] if p.startswith(("work-", "template-"))})
ALLOWED["business"].update({f"{kind}-{stage}" for kind in ("invoice", "deposit") for stage in ("preview", "confirm")})
ALLOWED["business"].update({"advice-candidates", "advice-mail", "advice-analyze"})
ALLOWED["business"].update({"rule-disable-preview", "rule-disable-confirm", "rule-match-preview", "settlement-correction-preview", "settlement-correction-confirm"})
ALLOWED["personal"].update({f"card-{action}-{stage}" for action in CARD_ACTIONS for stage in ("preview", "confirm")})
ALLOWED["admin"].update({"card-reissue-preview", "card-reissue-confirm", "policy-publish-preview", "policy-publish-confirm"})
ALLOWED["personal"].update({"payee-create", "payee-delete", "ledger-search"})
ALLOWED["personal"].update({"transaction-details", "transaction-annotate"})
ALLOWED["personal"].update({"preferences-update", "notifications-read", "notifications-read-all", "login-history"})
ALLOWED["personal"].add("financial-summary")
ALLOWED['personal'].update({'account-overview','transfer-limit-preview','transfer-limit-confirm','payee-update'})
ALLOWED["personal"].update({"card-products", "card-benefit-quote"})
ALLOWED["personal"].update({"card-issue-preview", "card-issue-confirm"})
ALLOWED["personal"].update(name+"-"+step for name in RETAIL_OPERATIONS for step in ("preview", "confirm"))
ALLOWED["personal"].update(name+"-"+step for name in NEXT_OPERATIONS if name != "dispute-refund" for step in ("preview", "confirm"))
for role in ("staff", "admin"):
    ALLOWED[role].update({"dispute-refund-preview", "dispute-refund-confirm"})
ALLOWED["personal"].update({"savings-account-detail", "savings-nickname-update"})
ALLOWED["personal"].update({"savings-link-preview", "savings-link-confirm"})
ALLOWED["personal"].update({"schedule-detail", "schedule-update-preview", "schedule-update-confirm"})
ALLOWED["personal"].update({"navigation-settings", "navigation-favorites", "navigation-visit", "navigation-recent-clear"})
ALLOWED["personal"].update({"product-catalog", "product-detail", "product-compare", "product-calculate", "product-favorite"})
ALLOWED["personal"].update({"remittance-draft-create", "remittance-draft-get", "remittance-draft-preview", "remittance-draft-confirm"})
ALLOWED["personal"].add("attachment-replace")
ALLOWED["personal"].add("transfer-query")
ALLOWED["personal"].update({"stt-list", "stt-create", "stt-audio", "stt-retry"})
for _role in ("personal", "staff", "admin"):
    ALLOWED[_role].add("stt-ticket-audio")
ALLOWED["personal"].update({"alert-list", "alert-create", "alert-update", "alert-delete"})
ALLOWED["personal"].update({f"savings-{action}-{stage}" for action in ("open", "close") for stage in ("preview", "confirm")})
READ_ONLY = {"state", "receipt", "statement", "work-list", "work-get", "work-parse", "recurring-history", "advice-candidates", "advice-mail", "advice-analyze",
             "ledger-search", "transaction-details", "login-history", "financial-summary", "alert-list", "attachment-read", "remittance-draft-get", "stt-list", "stt-audio", "stt-ticket-audio"}
READ_ONLY.update({"product-catalog", "product-detail", "product-compare", "product-calculate"})
READ_ONLY.add("savings-account-detail")
READ_ONLY.update({"card-products", "card-benefit-quote"})
READ_ONLY.add('account-overview')
READ_ONLY.add('schedule-detail')
READ_ONLY.add('navigation-settings')
from .schemas import EVERYDAY_INPUTS, EVERYDAY_CONFIRMS, EVERYDAY_READ_ONLY
CONFIRMS.update(EVERYDAY_CONFIRMS)
ALLOWED["personal"].update(EVERYDAY_INPUTS)
READ_ONLY.update(EVERYDAY_READ_ONLY)
from .schemas import REVISION_INPUTS
ALLOWED['admin'].update(REVISION_INPUTS)
READ_ONLY.update({'product-admin-list','product-admin-detail'})
CONFIRMS.update({'product-revision-confirm':'product-revision-preview','product-revision-cancel-confirm':'product-revision-cancel-preview'})
from .schemas import FUNDING_INPUTS
ALLOWED['personal'].update(FUNDING_INPUTS)
READ_ONLY.add('funding-settings')
CONFIRMS['funding-change-confirm']='funding-change-preview'
from .schemas import BILL_CONNECTION_INPUTS,BILL_CONNECTION_CONFIRMS,BILL_CONNECTION_READ_ONLY
ALLOWED['personal'].update(BILL_CONNECTION_INPUTS)
CONFIRMS.update(BILL_CONNECTION_CONFIRMS)
READ_ONLY.update(BILL_CONNECTION_READ_ONLY)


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


def normalize_transfer_followup(text):
    text = re.sub(r"^그\s+중(?=\s)", "그중", text.strip())
    recipient = re.fullmatch(r"수취인이\s+([가-힣]{2,8})인\s+거래만[.!]?", text)
    if recipient:
        return f"받는 분 {recipient[1]}만"
    less = re.fullmatch(r"여기서\s+([1-9][0-9]*|[1-9][0-9]{0,2}(?:,[0-9]{3})+)\s*원보다\s+적은\s+것만[.!]?", text)
    if less:
        return f"그중 금액 {less[1]}원 미만"
    bound = re.fullmatch(
        r"그중\s+(?:금액\s+)?([1-9][0-9]*|[1-9][0-9]{0,2}(?:,[0-9]{3})+)([천만]?)\s*원\s*(이상|이하|미만)"
        r"(?:만(?:\s+(?:골라\s*줘|보여\s*줘))?)?[.!]?", text,
    )
    if bound:
        number = int(bound[1].replace(",", "")) * {"": 1, "천": 1000, "만": 10000}[bound[2]]
        return f"그중 금액 {number}원 {bound[3]}"
    return text


def search_policies(query, at=None, updates=()):
    from .policy_updates import merge_revisions, policy_day
    as_of = datetime.fromisoformat(at.replace("Z", "+00:00")).astimezone(SEOUL).date().isoformat() if at else policy_day()
    searchable = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", query))
    ranked = []
    source = json.loads((Path(__file__).resolve().parents[1] / "policy-data.json").read_text(encoding="utf-8"))
    documents = [{**doc, "id": f'{doc["id"]}-v{doc["version"]}'} for doc in source]
    for doc in merge_revisions(documents, updates):
        if doc["effective"] > as_of or doc.get("until", "9999") <= as_of:
            continue
        score = sum(len(term) for term in doc["terms"] if term in searchable)
        if score:
            ranked.append({**{k: v for k, v in doc.items() if k not in {"terms", "until"}},
                           "score": score})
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

    def policy_search(self, query, at=None):
        from .policy_updates import revisions
        return search_policies(query, at, revisions(self.s))

    def view(self):
        from .next_banking import protection
        from .cards import state as card_state
        from .ledger import payees, search as ledger_search
        from .preferences import view as preference_view, notifications
        from .recurring import clock_date, view as plan_view
        from .models import RecurringPlan
        if self.role == "personal":
            a = self.account()
            from .checking import listing as checking_list
            from .goals import listing as goal_list
            from .maturity_alerts import evaluate as maturity_evaluate
            maturity_evaluate(self, owner=self.owner)
            from .account_services import overview as account_overview
            from .foreign_exchange import state as foreign_state
            from .savings import state as savings_state
            from .funding_accounts import defaults as payment_accounts
            from .navigation import view as navigation_view
            checking_data, goal_data, savings_data = checking_list(self), goal_list(self), savings_state(self)
            notification_items = notifications(self)
            return {"balance": a.balance, "locked": a.locked, "transfers": self.transfers(), 'accountOverview':account_overview(self),
                    "notices": [n["text"] for n in notification_items], "messages": self.history(),
                    "schedules": [transfer_body(t) for t in self.rows(Schedule)], "day": self.day(),
                    "clockDate": clock_date(self).isoformat(), "recurringPlans": [plan_view(p) for p in sorted(self.rows(RecurringPlan), key=lambda p: (p.body["status"] != "진행 중", p.body["createdAt"]), reverse=False)],
                    "card": card_state(self), "savings": savings_data, "foreignExchange": foreign_state(self),'paymentAccounts':payment_accounts(self),
                    "checking": checking_data, "goals":goal_data, "internalProtectionEnabled": protection(self)["enabled"], "navigation": navigation_view(self),
                    "portfolio":{"checkingTotal":checking_data['totalBalance'],"goalHeld":goal_data['heldTotal'],"termPrincipal":savings_data['activePrincipal'],
                                 "totalAssets":checking_data['totalBalance']+goal_data['heldTotal']+savings_data['activePrincipal']},
                    "payees": payees(self), "ledger": ledger_search(self, {}), "accountVersion": a.version,
                    "preferences": preference_view(self), "notifications": notification_items,
                    "tickets": [{k: v for k, v in self.ticket_body(t).items() if k in {"id", "subject", "status", "reply", "assignee", "attachments", "attachmentRevision", "transferId", "at", "voiceShare", "evidenceRequest", "cardDispute"}} for t in self.visible_tickets()]}
        if self.role == "business":
            from .business_records import available
            from .reconciliation import state as reconciliation_state
            return {"businessDate": datetime.now(SEOUL).date().isoformat(), "messages": self.history(), "invoices": [{"id": i.id, "amount": i.amount, "paid": i.paid, **i.body} for i in self.rows(Invoice)],
                    "deposits": [{"id": d.id, "amount": d.amount, **d.body, "available": available(d)} for d in self.rows(Deposit)],
                    "settlements": [{"id": t.id, "total": t.total, **t.body} for t in reversed(self.rows(Settlement))],
                    "rule": self.org().rule, "version": self.org().version, **reconciliation_state(self)}
        tickets = []
        for ticket in self.visible_tickets():
            transfer = self.s.get(Transfer, ticket.transfer_id) if ticket.transfer_id else None
            policy = self.policy_search("이체 출금 수취", transfer.body["at"])["matches"][:1] if transfer else []
            sources = [{"source": p["title"], "detail": f'v{p["version"]} · {p["article"]} · {p["text"]}'} for p in policy]
            sources += ([{"source": "합성 통화 전사", "detail": "재생 위치 00:18 · 이체 확인증 문의"},
                        {"source": "가상 웹채팅 원문", "detail": "발송 시각 미확인 · 이체가 출금되었는지 확인하고 싶습니다."}] if transfer else
                        [{"source": "고객 문의 원문", "detail": ticket.body["subject"]+" · 접수 시각 "+ticket.body["at"]}])
            shared_transfer = transfer_body(transfer) if transfer else None
            if shared_transfer and shared_transfer.get("destinationNumber"):
                shared_transfer.pop("memo", None)
            tickets.append({**self.ticket_body(ticket), "transfer": shared_transfer, "evidence": sources})
        from .cards import info as card_info
        from .policy_updates import list_public, scheduled
        return {**({"publicPolicies": list_public(self), "scheduledPolicies": scheduled(self)} if self.role == "admin" else {}), "messages": self.history(), "tickets": tickets, "day": self.day(), "clockDate": clock_date(self).isoformat(),
                "cards": [{"customerId": owner, **card_info(self, owner)} for owner in ("customer-1", "customer-2")] if self.role == "admin" else [],
                "delayed": self.account("customer-1").delayed,
                "staff": [{"id": u.id, "name": u.name} for u in self.s.scalars(select(User).where(User.role == "staff"))] if self.role == "admin" else []}

    def preview(self, kind, body):
        preview = Preview(id=uid(), user_id=self.user.id, kind=kind, body=body, expires=int(time.time()) + 600)
        self.s.add(preview)
        return {"id": preview.id, **body}

    def execute_transfer(self, data, owner=None):
        from .recurring import clock_date
        from .checking import owned, PRIMARY, touch, view as checking_view
        owner = owner or self.owner
        source_id = data.get('sourceAccountId') or PRIMARY
        account = owned(self, source_id, owner=owner)
        source_snapshot = checking_view(self, source_id, owner=owner)
        require(account.balance >= data["amount"], "가상 잔액이 부족합니다.", 409)
        account.balance -= data["amount"]
        touch(self, account, owner=owner)
        entry = Transfer(id=uid(), owner=owner, amount=data["amount"],
                         body={"recipient": data["recipient"], "at": stamp(), "status": "처리 완료", "recipientStatus": data.get("recipientStatus", "미확인"),
                               **({"destinationNumber": data["destinationNumber"]} if "destinationNumber" in data else {}),
                               **{k:data[k] for k in ('memo','senderName','payeeSnapshot') if data.get(k)},
                               'mockDate':data.get('mockDate',clock_date(self).isoformat()),
                               'transferType':data.get('transferType','instant'), 'sourceAccountId':source_id,
                               **({'sourceAccount':source_snapshot} if source_snapshot else {})})
        self.s.add(entry)
        from .alerts import evaluate
        evaluate(self, owner, "transfer", data["amount"], account.balance+data["amount"], account.balance, "transfer:"+entry.id,account_id=source_id)
        self.notify(owner, data["recipient"] + "님에게 " + won(data["amount"]) + " 이체 완료")
        return transfer_body(entry)

    def dispatch(self, path, data, key=None, work_plan_id=None):
        require(path in ALLOWED[self.role], "이 역할에서 접근할 수 없는 업무입니다.", 403)
        # Queries must recheck current assignment and return current data even when
        # a client supplies a mutation header. Older query caches are ignored too.
        if path in READ_ONLY:
            key = None
        if path in {"reply", "ticket-evidence-request"}:
            require(any(ticket.id == data["id"] for ticket in self.visible_tickets()), "현재 배정된 문의를 찾을 수 없습니다.", 404)
            if path == "reply":
                data = {key: value for key, value in data.items()
                        if key not in {"attachmentRevision", "disputeOutcome"} or value is not None}
        # Confirmation ID itself is a durable idempotency key, scoped to a principal.
        key = key or ("confirm:" + data["id"] if path in CONFIRMS else None)
        fingerprint = hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        if key:
            require(0 < len(key) <= 200, "멱등성 키를 확인해 주세요.")
            cached = self.s.scalar(select(Idempotency).where(Idempotency.user_id == self.user.id, Idempotency.key == key))
            if cached:
                require(cached.operation == path and cached.fingerprint == fingerprint, "같은 멱등성 키의 요청 내용이 바뀌었습니다.", 409)
                if path == "chat":
                    from .ai.scope import visible_cached_response
                    return visible_cached_response(self, cached.result)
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
        if path == "schedule-update-confirm":
            from .schedule_management import confirm
            return confirm(self, data)
        if path == "savings-link-confirm":
            from .savings_link import confirm
            return confirm(self, data)
        if path.removesuffix("-confirm") in NEXT_OPERATIONS:
            from .next_banking import confirm
            return confirm(self, path, data)
        if path.removesuffix("-confirm") in RETAIL_OPERATIONS:
            from .retail_services import confirm
            return confirm(self, path, data)
        if path in BILL_CONNECTION_CONFIRMS:
            if path.startswith('bill-connection-'):
                from .bill_connections import confirm
                return confirm(self,path,data)
            from .bill_sources import confirm
            return confirm(self,path,data)
        if path=='funding-change-confirm':
            from .funding_accounts import confirm
            return confirm(self,data)
        if path in {'product-revision-confirm','product-revision-cancel-confirm'}:
            from .product_revisions import confirm
            return confirm(self,path,data)
        if path.startswith('bill-'):
            from .bill_payments import confirm
            return confirm(self,path,data)
        if path.startswith('goal-auto-'):
            from .goal_automatic import confirm
            return confirm(self,path,data)
        if path.startswith('goal-'):
            from .goals import confirm
            return confirm(self,path,data)
        if path.startswith(('checking-', 'own-move-')):
            from .checking import confirm
            return confirm(self, path, data)
        if path=='transfer-limit-confirm':
            from .account_services import confirm
            return confirm(self,data)
        if path in {"card-product-confirm", "card-issue-confirm"}:
            from .card_products import confirm
            return confirm(self, data, issue=path == "card-issue-confirm")
        if path == "remittance-draft-confirm":
            from .foreign_exchange import confirm_draft
            return confirm_draft(self, data)
        if path == "policy-publish-confirm":
            from .policy_updates import confirm
            return confirm(self, data)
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
            from .account_services import confirm_transfer
            from .checking import owned, PRIMARY
            confirm_transfer(self,data)
            source = owned(self, data.get('sourceAccountId') or PRIMARY)
            require(source.balance == data["balance"] and self.account().version == data["version"], "잔액이 바뀌었습니다. 다시 미리보기를 생성해 주세요.", 409)
            entry = self.execute_transfer(data)
            if data.get("fromChat"):
                self.message("가상 이체가 처리되었습니다. 수취 확인은 미확인입니다.", transferId=entry["id"], evidence=self.evidence([entry["id"]], "입출금계좌 · 가상 이체"))
            return entry
        if path == "schedule-confirm":
            require(data["day"] > self.day(), "예약일이 지났습니다. 다시 미리보기를 생성해 주세요.", 409)
            from .checking import owned, PRIMARY
            owned(self,data.get('sourceAccountId') or PRIMARY)
            entry = Schedule(id=uid(), owner=self.owner, amount=data["amount"], body={k: v for k, v in data.items() if k != "amount"} | {"status": "예약 중"})
            self.s.add(entry)
            return transfer_body(entry)
        if path == "cancel-confirm":
            row = self.s.get(Schedule, data["scheduleId"])
            require(row and row.owner == self.owner and row.body["status"] == "예약 중", "예약이 이미 처리되었습니다.", 409)
            require(row.body.get("revision", 1) == data.get("scheduleRevision", 1), "예약 조건이 바뀌었습니다. 최신 예약을 확인한 뒤 취소해 주세요.", 409)
            row.body = {**row.body, "status": "취소 완료", "revision": row.body.get("revision", 1)+1}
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
        if path == "batch-match-confirm":
            from .business_records import batch_confirm
            return batch_confirm(self, data)
        if path in {"invoice-confirm", "deposit-confirm"}:
            from .business_records import confirm
            return confirm(self, path, data)
        raise DomainError("업무를 찾을 수 없습니다.", 404)

    def route(self, path, data):
        if path.startswith("navigation-"):
            from .navigation import route
            return route(self, path, data)
        if path in {"schedule-detail", "schedule-update-preview"}:
            from .schedule_management import details, owned, preview
            return details(self, owned(self, data["id"])) if path == "schedule-detail" else preview(self, data)
        if path == "savings-link-preview":
            from .savings_link import preview
            return preview(self, data)
        if path.removesuffix("-preview") in NEXT_OPERATIONS:
            from .next_banking import preview
            return preview(self, path, data)
        if path.removesuffix("-preview") in RETAIL_OPERATIONS:
            from .retail_services import preview
            return preview(self, path, data)
        if path == "financial-calendar":
            from .financial_calendar import listing
            return listing(self,data)
        if path in BILL_CONNECTION_INPUTS:
            if path=='bill-connections' or path.startswith('bill-connection-'):
                from .bill_connections import route
            else:from .bill_sources import route
            return route(self,path,data)
        if path in FUNDING_INPUTS:
            from .funding_accounts import route
            return route(self,path,data)
        if path in REVISION_INPUTS:
            from .product_revisions import route
            return route(self,path,data)
        if path.startswith('bill-'):
            from .bill_payments import route
            return route(self,path,data)
        if path.startswith('goal-auto-'):
            from .goal_automatic import route
            return route(self,path,data)
        if path.startswith('goal-'):
            from .goals import route
            return route(self,path,data)
        if path.startswith('maturity-'):
            from .maturity_alerts import route
            return route(self,path,data)
        if path.startswith(('checking-', 'own-move-')):
            from .checking import route
            return route(self, path, data)
        if path == "policy-publish-preview":
            from .policy_updates import preview
            return preview(self, data)
        if path.startswith("stt-"):
            from .transcription import route
            return route(self, path, data)
        if path.startswith("remittance-draft-"):
            from .foreign_exchange import route
            return route(self, path, data)
        if path == "attachment-read":
            from .attachments import read
            return read(self, data["id"])
        if path == "attachment-replace":
            from .attachments import replace
            return replace(self, data)
        if path in {"ticket-evidence-request", "ticket-evidence-submit"}:
            from .attachments import request_evidence, submit_evidence
            return (request_evidence if path == "ticket-evidence-request" else submit_evidence)(self, data)
        if path.startswith("alert-"):
            from .alerts import route
            return route(self, path, data)
        if path in {'account-overview','transfer-limit-preview'}:
            from .account_services import route
            return route(self,path,data)
        if path in {"card-products", "card-benefit-quote", "card-product-preview", "card-issue-preview"}:
            from .card_products import route
            return route(self, path, data)
        if path.startswith("product-"):
            from .products import route
            return route(self, path, data)
        if path in {"savings-account-detail", "savings-nickname-update"}:
            from .savings_management import route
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
        if path in {"rule-test", "rule-disable-preview", "rule-match-preview", "settlement-correction-preview"}:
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
        if path == "transfer-query":
            require(data["min"] is None or data["max"] is None or data["min"] <= data["max"],
                    "최소 금액과 최대 금액의 범위를 확인해 주세요.")
            previous = self.latest_transfer_filters()
            self.message("이체 조회 조건을 직접 수정했습니다.", user=True)
            return self.message(**self.transfer_list_result(data, self.transfers(), previous), directFilterEdit=True)
        if path == "transfer-preview":
            from .account_services import prepare_transfer
            from .checking import owned
            data=prepare_transfer(self,data)
            source = owned(self, data['sourceAccountId'])
            require(data["amount"] <= source.balance, "출금 계좌의 가상 잔액은 " + won(source.balance) + "입니다.")
            return self.preview(path, {**data, "balance": source.balance, "version": self.account().version})
        if path == "schedule-preview":
            from .checking import view, PRIMARY
            from .funding_accounts import source_id
            source=data.get('sourceAccountId') or source_id(self,'schedule')
            return self.preview(path, {"recipient": data["recipient"], "amount": data["amount"], "day": self.day() + data["days"], 'sourceAccountId':source,'sourceAccount':view(self,source)})
        if path == "cancel-preview":
            row = self.s.get(Schedule, data["scheduleId"])
            require(row and row.owner == self.owner and row.body["status"] == "예약 중", "취소할 예약을 찾을 수 없습니다.", 409)
            return self.preview(path, {"scheduleId": row.id, "recipient": row.body["recipient"], "amount": row.amount,
                                      "scheduleRevision": row.body.get("revision", 1), "day": row.body["day"],
                                      "sourceAccountId": row.body.get("sourceAccountId") or "DEMO-CHECKING"})
        if path == "card-preview":
            from .cards import profile
            require(not profile(self).body["lost"], "분실 신고한 카드는 재발급 후에 해제할 수 있습니다.", 409)
            return self.preview(path, {"locked": not self.account().locked, "version": self.account().version})
        if path == "ticket":
            transfer = self.s.get(Transfer, data["transferId"]) if data.get("transferId") else None
            require(not data.get("transferId") or transfer and transfer.owner == self.owner, "문의 내용과 공유할 거래를 확인해 주세요.", 404)
            ticket = Ticket(id=uid(), owner=self.owner, transfer_id=transfer.id if transfer else None, assignee="staff-1",
                            body={"subject": data["subject"], "status": "접수", "at": stamp(), "reviews": []})
            if data.get("voiceShare"):
                from .transcription import share_snapshot
                ticket.body = {**ticket.body, "voiceShare": share_snapshot(self, data["voiceShare"])}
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
            if data["kind"] == "term-deposit":
                from .savings import certificate
                return certificate(self, data.get("depositId"))
            from .checking import PRIMARY, view as checking_view, owned as checking_owned
            from .models import CheckingAccount
            account_id=data.get('accountId')
            account=checking_owned(self,account_id,allow_closed=True) if account_id else self.account()
            label=checking_view(self,account_id,True)['name'] if account_id else '온결 입출금'
            if not account_id and data['kind']=='transactions' and self.rows(CheckingAccount):
                label='전체 입출금계좌'
            document = {"kind": data["kind"], "issuedAt": stamp(), "account": label, "currency": "KRW", "version": account.version,
                        **({'accountId':account_id,'demoAccountNumber':checking_view(self,account_id,True)['number']} if account_id else {})}
            if data["kind"] == "balance":
                return {**document, "balance": account.balance}
            transfers = [t for t in self.transfers() if not data["month"] or datetime.fromisoformat(t["at"].replace("Z", "+00:00")).astimezone(SEOUL).strftime("%Y-%m") == data["month"]]
            if account_id: transfers=[t for t in transfers if t.get('sourceAccountId',PRIMARY)==account_id]
            return {**document, "month": data["month"], "transfers": transfers, "total": sum(t["amount"] for t in transfers)}
        if path == "clock":
            from .recurring import advance
            from .maturity_alerts import evaluate
            from .recurring import base_date
            day = self.day() + data["days"]
            evaluate(self, base_date(self)+timedelta(days=day))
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
            require((data.get("attachmentRevision") or 0) == ticket.body.get("attachmentRevision", 0),
                    "문의 첨부가 바뀌었습니다. 최신 문의 내용을 확인해 주세요.", 409)
            require(bool(ticket.body.get("cardDispute")) == bool(data.get("disputeOutcome")),
                    "카드 결제 이의제기에만 검토 결과를 지정해 주세요.", 422)
            if outcome := data.get("disputeOutcome"):
                ticket.body = {**ticket.body, "cardDispute": {**ticket.body["cardDispute"], "outcome": outcome}}
            ticket.body = {**ticket.body, "status": "답변 완료", "reply": data["reply"],
                           "reviews": [*ticket.body.get("reviews", []), {"action": "답변 확정", "by": self.user.id, "at": stamp()}]}
            request = ticket.body.get("evidenceRequest")
            if request and request["status"] == "보완 대기":
                ticket.body = {**ticket.body, "evidenceRequest": {**request, "status": "답변으로 종료"}}
            t = self.s.get(Transfer, ticket.transfer_id) if ticket.transfer_id else None
            docs = self.policy_search("이체 출금 수취", t.body["at"])["matches"][:1] if t else []
            from .attachments import listed
            attachment_ids = [item["id"] for item in listed(self, ticket.id) if not item.get("replacedBy")]
            reply_text = outcome+" · "+data["reply"] if outcome else data["reply"]
            result = self.message(reply_text, owner=ticket.owner, ticketId=ticket.id, type="reply", attachmentIds=attachment_ids, evidence={
                **self.evidence([*([t.id] if t else [ticket.id]), *[d["id"] for d in docs]], "직원 검토 · 선택 이체의 거래일 기준" if t else "직원 검토 · 일반 문의 원문 확인", ticket.owner), "documents": docs})
            ticket.body = {**ticket.body, "replyMessageId": result["id"]}
            return result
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
        if path == "batch-match-preview":
            from .business_records import batch_preview
            return batch_preview(self, data)
        if path == "advice-match-preview":
            from .business_records import advice_preview
            return advice_preview(self, data["id"])
        if path == "advice-candidates":
            from .business_records import advice_candidates
            return {"targets": advice_candidates(data["text"])}
        if path == "advice-analyze":
            from .advice_analysis import analyze
            return analyze(data["text"])
        if path == "advice-mail":
            from .business_records import advice_mail_body
            return advice_mail_body(data["payload"])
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
        from .everyday_chat import chat as everyday_chat
        if everyday_answer := everyday_chat(self,text):
            if request := everyday_answer.pop('_everydayRequest',None):
                previous = next((m for m in reversed(self.history()) if not m.get('user')), {})
                if old_id := previous.get('everydayPreviewId'):
                    old = self.s.get(Preview,old_id)
                    if old and old.user_id == self.user.id: old.expires=0
                proposal=self.dispatch(request['operation'],request['data'])
                everyday_answer.update(proposal=proposal,proposalKind='everyday',proposalOperation=request['operation'].replace('-preview','-confirm'),everydayPreviewId=proposal['id'])
            return self.message(**everyday_answer)
        from .account_services import chat as account_chat
        if account_answer:=account_chat(self,text):
            if request:=account_answer.pop('_limitRequest',None):
                account_answer.update(proposal=self.dispatch('transfer-limit-preview',request),proposalKind='transfer-limit')
            return self.message(**account_answer)
        from .card_products import chat as card_chat
        if card_answer := card_chat(self, text):
            card_answer.pop("cardMode", None)
            card_answer.pop("cardExtraction", None)
            if request := card_answer.pop("_cardProductRequest", None):
                card_answer.update(proposal=self.dispatch("card-product-preview", request), proposalKind="card-product")
            return self.message(**card_answer)
        from .savings_management import chat as savings_chat
        if savings_answer := savings_chat(self, text):
            return self.message(**savings_answer)
        from .products import chat as product_chat
        if product_answer := product_chat(self, text):
            product_answer.pop("productMode", None)
            product_answer.pop("productExtraction", None)
            if request := product_answer.pop("_openRequest", None):
                previous = next((m for m in reversed(self.history()) if not m.get("user")), {}).get("productContext", {})
                proposal = self.dispatch("savings-open-preview", request)
                if previous.get("previewId") and re.search("바꿔|변경|수정", text):
                    old = self.s.get(Preview, previous["previewId"])
                    if old and old.user_id == self.user.id and old.kind == "savings-open-preview":
                        old.expires = 0
                product_answer.update(proposal=proposal, proposalKind="savings-open")
                product_answer["productContext"]["previewId"] = proposal["id"]
            return self.message(**product_answer)
        from .foreign_exchange import BALANCE_REQUEST, balance_answer as foreign_balance, remittance_chat_answer
        from .savings import CERTIFICATE_REQUEST, INSTALLMENT_BALANCE_REQUEST, balance_answer, certificate_answer
        if request := CERTIFICATE_REQUEST.fullmatch(text.strip()):
            return self.message(**certificate_answer(self, request[1], request[2]))
        if request := BALANCE_REQUEST.fullmatch(text.strip()):
            return self.message(**foreign_balance(self, request[1]))
        if remittance := remittance_chat_answer(text):
            return self.message(**remittance)
        if INSTALLMENT_BALANCE_REQUEST.fullmatch(text.strip()):
            return self.message(**balance_answer(self, text))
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
            return self.message(**balance_answer(self, text))
        if re.search("약관|조항|규정", text):
            start = time.perf_counter()
            query = "이체 " + text if transfer and not re.search("이체|송금|예약|카드", text) else text
            result = self.policy_search(query, transfer["at"] if transfer else None)
            docs = result["matches"]
            dependency = {"policyDependency": {"ids": [docs[0]["id"]], "asOf": result["asOf"],
                                                "basis": "transaction" if transfer else "current"}} if docs else {}
            return self.message(docs[0]["text"] if docs else "관련 약관을 찾지 못했습니다. 이체, 예약 이체, 카드 중 어떤 업무인지 알려 주세요.", evidence={
                **self.evidence([d["id"] for d in docs], "선택 이체의 거래일 기준" if transfer else "조회일 기준 고객용 가상 문서"),
                "documents": docs, "trace": {"tool": "가상 약관 키워드 검색", "intent": "문서 근거 조회", "asOf": result["asOf"], "count": len(docs), "elapsedMs": round((time.perf_counter() - start) * 1000, 2)}}, **dependency)
        if re.search("월세|지연 거래", text):
            delayed = self.account().delayed
            return self.message("지난달 월세 출금 1건 · " + won(650000) if delayed else "지난달 월세 조회 결과 0건입니다. 지연 거래가 반영될 수 있습니다.", type="rent", evidence=self.evidence(["RENT-1103"] if delayed else [], "입출금계좌 · 지난달 · 월세"))
        if "확인증" in text:
            return self.message(**self.transfer_receipt(text, selected, transfers))
        if re.search(r"이체\s*내역|^(그중|그대로|받는 분|금액)", normalize_transfer_followup(text)):
            return self.message(**self.transfer_search(text, transfers))
        if '메모' in text and re.search('이체|보내',text):
            from .account_services import metadata
            from .ai.workflow import money_in_text,invalid_money_literal,recipient_literals
            base=text[:text.index('메모')].strip().rstrip(',; ')
            amounts,names=money_in_text(base),recipient_literals(base)
            if len(amounts)!=1 or len(names)!=1 or invalid_money_literal(base,amounts) or not re.fullmatch(r'[가-힣]{2,8}(?:에게|한테)\s*[0-9,]+\s*(?:만|천)?\s*원\s*(?:이체(?:해\s*줘)?|보내\s*줘|보내고)',base):
                return self.message('받는 분과 정수 원화 금액, 마지막 메모를 지정해 주세요. 예: 홍길동에게 5만 원 이체 메모 "회비"')
            proposal=self.dispatch('transfer-preview',{'recipient':names[0],'amount':amounts[0],**metadata(text),'fromChat':True})
            return self.message('받는 분·금액·이체 메모를 확인해 주세요.',proposal=proposal)
        if "이체" in text:
            fields = re.fullmatch(r"([가-힣]{2,8})에게\s+([1-9]\d*|[1-9]\d{0,2}(?:,\d{3})+)원\s+이체(?:해\s*줘)?[.!]?", text)
            if not fields:
                return self.message("받는 분과 원화 금액을 알려 주세요. 예를 들어 “홍길동에게 50,000원 이체해 줘”라고 입력할 수 있습니다.")
            amount = int(fields[2].replace(",", ""))
            from .checking import default_id, owned
            source=owned(self,default_id(self))
            if not 0 < amount <= min(100000000, source.balance):
                return self.message("기본 출금 계좌의 이체 가능 금액을 확인해 주세요. 가상 잔액은 " + won(source.balance) + "입니다.", evidence=self.evidence([], "기본 출금 계좌 · 이체 가능 금액"))
            proposal = self.dispatch("transfer-preview", {"recipient": fields[1], "amount": amount, "fromChat": True})
            return self.message("받는 분과 금액을 확인해 주세요.", proposal=proposal)
        return self.message("“지난달 월세 찾아줘” 또는 “이체확인증 발급”으로 조회할 수 있습니다.", status="미조회")

    def transfer_receipt(self, text, selected, transfers, previous_search=None):
        ordinals = list(re.finditer(r"(?:([1-9][0-9]*)|([첫두세네]))\s*번째", text))
        if len(ordinals) > 1:
            return {"text": "확인증을 발급할 거래 번호를 하나만 알려 주세요."}
        ordinal = ordinals[0] if ordinals else None
        if ordinal:
            prior = previous_search or next((m for m in reversed(self.history()) if m.get("type") == "transfer-search"), {})
            index = int(ordinal[1]) if ordinal[1] else "첫두세네".index(ordinal[2]) + 1
            items = prior.get("items", [])
            selected = items[index - 1]["id"] if index <= len(items) else None
        elif re.search("번째|그중", text):
            selected = None
        elif not selected and transfers:
            selected = transfers[0]["id"]
        transfer = next((row for row in transfers if row["id"] == selected), None)
        if (ordinal or re.search("번째|그중", text)) and not transfer:
            return {"text": "직전 이체 조회 결과에서 발급할 번호를 알려 주세요."}
        if not transfer:
            return {"text": "확인증을 발급할 이체가 없습니다."}
        return {"text": transfer["recipient"] + "님 이체 " + won(transfer["amount"]) + " · 은행 처리 완료 · 수취 확인 미확인",
                "transferId": transfer["id"], "evidence": self.evidence([transfer["id"]], "입출금계좌 · 선택 거래")}

    def latest_transfer_filters(self):
        return next((m["filters"] for m in reversed(self.history()) if m.get("type") == "transfer-search"), None)

    def transfer_search(self, text, transfers, previous_search=None):
        text = normalize_transfer_followup(text)
        continuation = re.match(r"^(그중|그대로|받는 분|금액)", text)
        previous = (previous_search["filters"] if previous_search else self.latest_transfer_filters()) if continuation else None
        if continuation and not previous:
            return {"text": "먼저 이체 내역을 조회해 주세요."}
        filters = {"month": None, "recipient": None, "min": None, "max": None}
        if continuation:
            filters.update(previous)
        current_month = bool(re.search(r"이번\s*달", text))
        last_month = bool(re.search(r"지난\s*달", text))
        all_time = bool(re.search(r"전체\s*기간", text))
        if sum((current_month, last_month, all_time)) > 1:
            return {"text": "이체 조회 기간을 하나로 지정해 주세요. 이번 달, 지난달 또는 전체 기간을 선택할 수 있습니다."}
        if current_month or last_month:
            now = datetime.now(SEOUL)
            selected_month = now.replace(day=1) - timedelta(days=1) if last_month else now
            filters["month"] = selected_month.strftime("%Y-%m")
        if all_time:
            filters["month"] = None
        clear_recipient = bool(re.fullmatch(r"(?:그중\s+)?받는 분\s*조건\s*(?:빼고|해제)", text))
        clear_amount = bool(re.fullmatch(r"(?:그중\s+)?금액\s*조건\s*(?:빼고|해제)", text))
        recipient = None if clear_recipient else re.search(r"받는 분\s+([가-힣]{2,8}?)\s*(?:만)?$", text)
        bounds = re.findall(r"(?<![0-9,.+-])([1-9][0-9]{0,2}(?:,[0-9]{3})+|[1-9][0-9]*)\s*원\s*(이상|이하|미만)", text)
        if "받는 분" in text and not (recipient or clear_recipient):
            return {"text": "받는 분 이름을 지정해 주세요. 예를 들어 “받는 분 홍길동만”으로 조회할 수 있습니다."}
        operators = re.findall(r"이상|이하|미만", text)
        if not clear_amount and ((re.search("금액", text) and not bounds) or len(bounds) != len(operators)):
            return {"text": "“금액 10,000원 이상” 또는 “금액 50,000원 이하” 형식으로 지정해 주세요."}
        if clear_recipient:
            filters["recipient"] = None
        if clear_amount:
            filters.update(min=None, max=None)
        if recipient:
            filters["recipient"] = recipient[1]
        keys = set()
        for raw, operator in bounds:
            key = "min" if operator == "이상" else "max"
            if key in keys:
                return {"text": "최소 금액과 최대 금액은 각각 한 번씩 지정해 주세요."}
            keys.add(key)
            amount = int(raw.replace(",", ""))
            if not 0 < amount <= 100000000:
                return {"text": "조회 금액을 1원 이상 1억원 이하로 입력해 주세요."}
            filters[key] = amount - (operator == "미만")
        if filters["min"] is not None and filters["max"] is not None and filters["min"] > filters["max"]:
            return {"text": "최소 금액과 최대 금액의 범위를 확인해 주세요."}
        return self.transfer_list_result(filters, transfers, previous)

    def transfer_list_result(self, filters, transfers, previous=None):
        matches = [t for t in transfers if (not filters["month"] or datetime.fromisoformat(t["at"].replace("Z", "+00:00")).astimezone(SEOUL).strftime("%Y-%m") == filters["month"]) and
                   (not filters["recipient"] or t["recipient"] == filters["recipient"]) and
                   (filters["min"] is None or t["amount"] >= filters["min"]) and (filters["max"] is None or t["amount"] <= filters["max"])]
        items = [{k: t[k] for k in ["id", "recipient", "amount"]} for t in matches[:10]]
        range_labels = [won(filters[key]) + suffix for key, suffix in (("min", " 이상"), ("max", " 이하")) if filters[key] is not None]
        scope = " · ".join(["입출금계좌", filters["month"] or "전체 기간", "받는 분 " + filters["recipient"] if filters["recipient"] else "모든 수취인", *(range_labels or ["모든 금액"])])
        changes = {}
        if previous is not None:
            for key in ("month", "recipient", "min", "max"):
                prior, current = previous.get(key), filters[key]
                if prior != current:
                    changes[key] = "cleared" if current is None else "changed"
                elif current is not None:
                    changes[key] = "retained"
        return {"text": f"이체 내역 {len(matches)}건" + (" · 최근 10건 표시" if len(matches) > 10 else ""),
                "type": "transfer-search", "filters": filters, "items": items,
                **({"filterChanges": changes} if changes else {}),
                "evidence": self.evidence([t["id"] for t in items], scope)}

    def other_chat(self, data):
        text = data["text"]
        from .ai.scope import financial_scope_warning
        scope_warning = financial_scope_warning(text, self.role)
        if scope_warning:
            return {"text": scope_warning, "status": "미조회"}
        if self.role in {"staff", "admin"}:
            from .transcription import VOICE_EVIDENCE_REQUEST, voice_evidence_answer
            if request := VOICE_EVIDENCE_REQUEST.fullmatch(text.strip()):
                return voice_evidence_answer(self, request[1].lower())
            if self.role == "admin" and re.search("지연|모의 시계", text):
                delayed = self.account("customer-1").delayed
                return {"text": f'모의 {self.day()}일차 · 지연 월세 데이터 ' + ("반영 완료" if delayed else "반영 대기"), "evidence": self.evidence(["RENT-1103"] if delayed else [], "관리자 시연 데이터", "customer-1")}
            if re.search("문의|접수|답변", text):
                tickets = [t for t in self.visible_tickets() if t.body["status"] == "접수"]
                return {"text": f"답변 대기 문의 {len(tickets)}건 · 고객 문의 검토 화면에서 근거를 확인할 수 있습니다.", "evidence": self.evidence([t.id for t in tickets], "직원 문의 검토 · 접수 상태")}
            return {"text": "“지연 거래 상태”, “모의 시계”, “접수 문의”를 조회할 수 있습니다." if self.role == "admin" else "“접수 문의”로 답변 대기 건을 조회할 수 있습니다."}
        from .business_records import ADVICE_CHAT, BATCH_CHAT_HELP, batch_chat_request
        advice = ADVICE_CHAT.fullmatch(text.strip())
        batch, request = batch_chat_request(text)
        if advice:
            batch, request = True, {"id": advice[1].upper()}
        if batch:
            if request is None:
                return {"text": BATCH_CHAT_HELP, "status": "미조회"}
            proposal = self.dispatch("advice-match-preview" if advice else "batch-match-preview", request)
            saved = self.s.get(Preview, proposal["id"])
            saved.body = {**saved.body, "fromChat": True}
            return {"text": "청구서별 배분과 이월액을 확인해 주세요.", "proposal": proposal}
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
            from .business_records import available
            deposits = [{"id": d.id, **d.body, "amount": available(d)} for d in self.rows(Deposit) if available(d) > 0 and available(d) >= minimum]
            return {"text": f"미처리 입금 {len(deposits)}건", "deposits": deposits, "evidence": self.evidence([d["id"] for d in deposits], "기업 미처리 입금" + (" · " + won(minimum) + " 이상" if minimum else ""))}
        if re.search("미수금|자금 일정", text):
            from .business_records import receivables_answer
            return receivables_answer(self, text)
        return {"text": "“미처리 중 10만 원 이상”, “D-101 D-102 정산 미리보기”, “미수금”을 요청할 수 있습니다."}
