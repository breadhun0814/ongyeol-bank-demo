"""Approved additional cards, internal scheduling, refunds and recipient protection."""
import re
from calendar import monthrange
from datetime import date

from sqlalchemy import select

from .checking import PRIMARY, default_id, owned
from .domain import Banking, DomainError, require, stamp, uid, won
from .models import AccountPreference, Schedule, Ticket, User
from .recurring import base_date, clock_date


def protection(bank):
    row = bank.s.get(AccountPreference, bank.owner)
    body = row.body if row else {}
    return {"enabled": body.get("internalProtection", False), "trusted": body.get("internalTrusted", {}),
            "revision": body.get("internalProtectionRevision", 0)}


def trust_key(data):
    return data.get("payeeId") or data["accountNumber"]


def require_trust(bank, data):
    from .retail_services import favorite_revision
    settings = protection(bank)
    if settings["enabled"]:
        expected = {"number": data["accountNumber"], "revision": favorite_revision(bank, data)}
        require(settings["trusted"].get(trust_key(data)) == expected,
                "신규 또는 변경된 수취인입니다. 수취인 보호 확인을 먼저 완료해 주세요.", 409)


def monthly_dates(first, runs, day_of_month):
    for offset in range(runs):
        year, month = divmod(first.year * 12 + first.month - 1 + offset, 12)
        yield date(year, month + 1, min(day_of_month, monthrange(year, month + 1)[1]))


def saved_internal_payee(bank, name):
    from .ledger import payees
    from .retail_services import INTERNAL_NUMBER
    matches = [payee for payee in payees(bank) if name in {payee["name"], payee.get("alias")}]
    if len(matches) == 1 and INTERNAL_NUMBER.fullmatch(matches[0].get("accountNumber", "").upper()):
        return matches[0]
    return None


def refund_source(bank, ticket_id):
    from .cards import payment, profile
    ticket = next((item for item in bank.visible_tickets() if item.id == ticket_id), None)
    require(ticket, "배정된 이의제기를 찾을 수 없습니다.", 404)
    dispute = ticket.body.get("cardDispute", {})
    require(dispute.get("outcome") == "결제 이상 의심" and not dispute.get("refund"), "환급할 수 있는 검토 결과를 확인해 주세요.", 409)
    user = bank.s.scalar(select(User).where(User.owner == ticket.owner, User.role == "personal"))
    require(user, "고객 계정을 찾을 수 없습니다.", 404)
    customer = Banking(bank.s, user)
    charge = payment(customer, dispute["paymentId"])
    source = charge.body.get("sourceAccountId") or PRIMARY
    return ticket, customer, charge, source, profile(customer)


def preview(bank, operation, data):
    from .retail_services import favorite_revision, recipient
    if operation.startswith("extra-card-"):
        from .extra_cards import preview as card_preview
        return card_preview(bank, operation, data)
    if operation == "internal-protection-preview":
        return bank.preview(operation, {**data, "revision": protection(bank)["revision"]})
    if operation == "dispute-refund-preview":
        ticket, customer, charge, source, card = refund_source(bank, data["id"])
        return bank.preview(operation, {"ticketId": ticket.id, "paymentId": charge.id, "amount": charge.body.get("netAmount", charge.amount),
                                       "sourceAccountId": source, "accountVersion": customer.account().version, "cardRevision": card.revision})
    revision = favorite_revision(bank, data)
    _, _, name = recipient(bank, data["accountNumber"])
    owned(bank, data["sourceAccountId"])
    if operation == "internal-recipient-trust-preview":
        return bank.preview(operation, {**data, "recipient": name, "payeeRevision": revision})
    require_trust(bank, data)
    try:
        first = date.fromisoformat(data["firstDate"])
        dates = [day.isoformat() for day in monthly_dates(first, data["runs"], data.get("dayOfMonth") or first.day)]
    except ValueError:
        raise DomainError("예약 날짜를 확인해 주세요.", 422)
    require(first > clock_date(bank), "현재 모의 날짜 이후를 선택해 주세요.", 409)
    require(dates[0] == first.isoformat(), "첫 실행일과 월별 기준일을 확인해 주세요.", 422)
    return bank.preview(operation, {**data, "recipient": name, "payeeRevision": revision, "dates": dates})


def confirm(bank, operation, data):
    from .retail_services import favorite_revision, recipient
    if operation.startswith("extra-card-"):
        from .extra_cards import confirm as card_confirm
        return card_confirm(bank, operation, data)
    if operation == "dispute-refund-confirm":
        from .cards import confirm as cancel
        ticket, customer, charge, source, _ = refund_source(bank, data["ticketId"])
        require(charge.id == data["paymentId"], "선택한 결제가 바뀌었습니다.", 409)
        result = cancel(customer, "card-cancel-confirm", {**data, "owner": customer.owner, "sourceAccountId": source},
                        performed_by=bank.user.id)
        ticket.body = {**ticket.body, "cardDispute": {**ticket.body["cardDispute"],
                       "refund": {"at": stamp(), "amount": data["amount"], "paymentId": result["id"], "by": bank.user.id}}}
        return {"amount": data["amount"], "ticketId": ticket.id}
    if operation in {"internal-recipient-trust-confirm", "internal-protection-confirm"}:
        settings = protection(bank)
        pref = bank.s.get(AccountPreference, bank.owner)
        body = dict(pref.body if pref else {})
        if operation == "internal-protection-confirm":
            require(settings["revision"] == data["revision"], "보호 설정이 바뀌었습니다.", 409)
            body["internalProtection"] = data["enabled"]
        else:
            recipient(bank, data["accountNumber"])
            revision = favorite_revision(bank, data)
            require(revision == data["payeeRevision"], "즐겨찾기가 바뀌었습니다.", 409)
            body["internalTrusted"] = {**settings["trusted"], trust_key(data): {"number": data["accountNumber"], "revision": revision}}
        body["internalProtectionRevision"] = settings["revision"] + 1
        if pref:
            pref.body = body
        else:
            bank.s.add(AccountPreference(owner=bank.owner, body=body))
        return {"accountNumber": data.get("accountNumber"), "enabled": body.get("internalProtection", False)}
    require_trust(bank, data)
    _, _, name = recipient(bank, data["accountNumber"])
    owned(bank, data["sourceAccountId"])
    require(favorite_revision(bank, data) == data["payeeRevision"] and name == data["recipient"], "수취 정보가 바뀌었습니다.", 409)
    require(date.fromisoformat(data["dates"][0]) > clock_date(bank), "예약일이 지났습니다.", 409)
    ids = []
    for value in data["dates"]:
        identifier = uid()
        ids.append(identifier)
        bank.s.add(Schedule(id=identifier, owner=bank.owner, amount=data["amount"],
                            body={**data, "day": (date.fromisoformat(value) - base_date(bank)).days,
                                  "internal": True, "status": "예약 중"}))
    return {"ids": ids, "dates": data["dates"]}


def run_schedule(bank, row, params):
    from .retail_services import execute_internal, favorite_revision, recipient
    user = bank.s.scalar(select(User).where(User.owner == row.owner, User.role == "personal"))
    customer = Banking(bank.s, user)
    data = {**row.body, **params}
    try:
        with bank.s.begin_nested():
            require_trust(customer, data)
            require(favorite_revision(customer, data) == data["payeeRevision"], "수취인 정보 변경", 409)
            owner, account, name = recipient(customer, data["accountNumber"])
            require(name == data["recipient"], "수취인 정보 변경", 409)
            return execute_internal(customer, data, owner, account), "처리 완료"
    except DomainError as error:
        bank.notify(row.owner, "내부 예약 이체 실패 · "+error.message)
        return None, "실패 · "+error.message


def chat(bank, text):
    from .everyday_chat import amount, request
    from .extra_cards import chat as card_chat
    if answer := card_chat(bank, text):
        return answer
    if re.fullmatch(r"(?:카드 )?이의제기\s*환급\s*(?:됐어|상태|조회|확인)", text):
        refunds = [t.body["cardDispute"]["refund"] for t in bank.visible_tickets() if t.body.get("cardDispute", {}).get("refund")]
        return {"text": "\n".join("이의제기 환급 "+won(row["amount"]) for row in refunds[:5]) or "완료된 이의제기 환급이 없습니다.",
                "everydayPage": "고객 문의"}
    toggle = re.fullmatch(r"수취인 보호\s*(켜|꺼)\s*줘", text)
    if toggle:
        return request("internal-protection-preview", {"enabled": toggle[1] == "켜"}, "수취인 보호 설정을 확인해 주세요.", "설정")
    trust = re.fullmatch(r"(OG-DEMO-[A-Z0-9-]{4,30})\s*수취인\s*확인", text)
    if trust:
        return request("internal-recipient-trust-preview", {"accountNumber": trust[1], "amount": 1,
                       "sourceAccountId": default_id(bank)}, "수취인 계좌 확인 후 이체를 별도로 요청해 주세요.", "이체")
    favorite = re.fullmatch(r'즐겨찾기\s+["“]([^"”]{1,40})["”]\s*수취인\s*확인', text)
    if favorite:
        payee = saved_internal_payee(bank, favorite[1])
        if payee:
            return request("internal-recipient-trust-preview", {"accountNumber": payee["accountNumber"].upper(), "payeeId": payee["id"],
                           "amount": 1, "sourceAccountId": default_id(bank)}, "저장한 수취인을 확인해 주세요.", "이체")
        return {"text": "내부 이체용 즐겨찾기 하나를 정확히 지정해 주세요.", "everydayPage": "이체"}
    schedule_favorite = re.fullmatch(r'매달\s*(\d{1,2})일에\s*(?:즐겨찾기\s*)?["“]([^"”]{1,40})["”](?:으로|로|에게)\s*(.+?)\s*보내\s*줘', text)
    if schedule_favorite:
        due_day = int(schedule_favorite[1])
        value = amount(schedule_favorite[3])
        payee = saved_internal_payee(bank, schedule_favorite[2])
        if not (1 <= due_day <= 31 and value and payee):
            return {"text": "날짜, 내 즐겨찾기 이름과 원화 금액을 확인해 주세요.", "everydayPage": "이체"}
        today = clock_date(bank)
        first = today.replace(day=min(due_day, monthrange(today.year, today.month)[1]))
        if first <= today:
            year, month = divmod(today.year * 12 + today.month, 12)
            first = date(year, month + 1, min(due_day, monthrange(year, month + 1)[1]))
        return request("internal-schedule-preview", {"accountNumber": payee["accountNumber"].upper(), "payeeId": payee["id"],
                       "memo": payee.get("memo", ""), "amount": value, "firstDate": first.isoformat(),
                       "runs": 12, "dayOfMonth": due_day, "sourceAccountId": default_id(bank)},
                       "첫 실행일과 매월 12회 일정을 확인해 주세요.", "이체")
    schedule = re.fullmatch(r"(OG-DEMO-[A-Z0-9-]{4,30})\s*(?:으로|로)\s*(.+?)\s*(\d{4}-\d{2}-\d{2})(?:부터\s*매달\s*(\d{1,2})회)?\s*예약해\s*줘", text)
    if schedule and (value := amount(schedule[2])):
        runs = int(schedule[4] or 1)
        if 1 <= runs <= 12:
            return request("internal-schedule-preview", {"accountNumber": schedule[1], "amount": value,
                           "firstDate": schedule[3], "runs": runs, "sourceAccountId": default_id(bank)},
                           "내부 이체 일정과 출금 계좌를 확인해 주세요.", "이체")
    return None
