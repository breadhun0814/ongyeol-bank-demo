"""Owned one-occurrence schedule edits with explicit approval and immutable snapshots."""
import re
from datetime import date, timedelta

from .checking import PRIMARY, owned as account_owned, touch, view as account_view
from .domain import require, stamp, uid
from .models import Schedule
from .recurring import base_date, clock_date

NOTICE = "미실행 예약 1건만 변경합니다. 변경만으로 출금하지 않으며 실행일의 지정 계좌 잔액으로 처리합니다. 받는 분은 변경하지 않습니다. 매달 묶어서 등록한 내부 예약도 다른 회차는 그대로 유지합니다."


def owned(bank, identifier, active=False):
    row = bank.s.get(Schedule, identifier)
    require(row and row.owner == bank.owner, "내 예약 이체를 찾을 수 없습니다.", 404)
    require(not active or row.body["status"] == "예약 중", "실행하거나 취소한 예약은 변경할 수 없습니다.", 409)
    return row


def snapshot(bank, row):
    body = row.body
    return {"id": row.id, "recipient": body["recipient"], "amount": row.amount,
            "day": body["day"], "scheduledDate": (base_date(bank)+timedelta(days=body["day"])).isoformat(),
            "status": body["status"], "revision": body.get("revision", 1),
            "sourceAccountId": body.get("sourceAccountId") or PRIMARY, "sourceAccount": body.get("sourceAccount"),
            "internal": bool(body.get("internal")), "accountNumber": body.get("accountNumber"), "memo": body.get("memo", "")}


def details(bank, row):
    current = snapshot(bank, row)
    return {"schedule": current, "sourceAccount": account_view(bank, current["sourceAccountId"], allow_closed=True),
            "originalSchedule": row.body.get("originalSchedule") or current,
            "changes": list(reversed(row.body.get("changes", []))), "transferId": row.body.get("transferId"), "notice": NOTICE}


def validate_internal(bank, row):
    if not row.body.get("internal"):
        return {}
    from .next_banking import protection, require_trust
    from .retail_services import favorite_revision, recipient
    require_trust(bank, row.body)
    _, _, name = recipient(bank, row.body["accountNumber"])
    require(name == row.body["recipient"], "수취인 정보가 바뀌었습니다. 새 예약으로 확인해 주세요.", 409)
    return {"payeeRevision": favorite_revision(bank, row.body), "protectionRevision": protection(bank)["revision"]}


def preview(bank, data):
    row = owned(bank, data["id"], active=True)
    require(row.body.get("revision", 1) == data["revision"], "예약 조건이 바뀌었습니다. 최신 내용을 확인해 주세요.", 409)
    require(len(row.body.get("changes", [])) < 200, "시연 예약 변경 이력 한도에 도달했습니다.", 409)
    try:
        due = date.fromisoformat(data["scheduledDate"])
    except ValueError:
        require(False, "실제 존재하는 예약 날짜를 선택해 주세요.")
    require(1 <= (due-clock_date(bank)).days <= 365, "예약일은 모의 날짜 다음 날부터 365일 이내여야 합니다.", 409)
    previous = snapshot(bank, row)
    account = account_view(bank, data["sourceAccountId"])
    require((data["amount"], data["sourceAccountId"], data["scheduledDate"]) !=
            (row.amount, previous["sourceAccountId"], previous["scheduledDate"]), "현재 예약 조건과 같습니다.", 409)
    return bank.preview("schedule-update-preview", {
        "scheduleId": row.id, "scheduleRevision": previous["revision"], "previousSchedule": previous,
        "recipient": row.body["recipient"], "amount": data["amount"], "scheduledDate": data["scheduledDate"],
        "day": (due-base_date(bank)).days, "sourceAccountId": data["sourceAccountId"], "sourceAccount": account,
        "reason": data["reason"], "accountVersion": bank.account().version, "clockDate": clock_date(bank).isoformat(),
        "internal": previous["internal"], **validate_internal(bank, row), "notice": NOTICE,
    })


def confirm(bank, data):
    row = owned(bank, data["scheduleId"], active=True)
    require(row.body.get("revision", 1) == data["scheduleRevision"] and bank.account().version == data["accountVersion"]
            and clock_date(bank).isoformat() == data["clockDate"],
            "예약·계좌·모의 날짜가 바뀌었습니다. 다시 미리보기해 주세요.", 409)
    source = account_owned(bank, data["sourceAccountId"])
    require(source.version == data["sourceAccount"]["revision"], "출금 계좌가 바뀌었습니다. 다시 확인해 주세요.", 409)
    internal = validate_internal(bank, row)
    require(internal == {k: data[k] for k in internal}, "수취인 보호 정보가 바뀌었습니다. 다시 확인해 주세요.", 409)
    previous = snapshot(bank, row)
    original = row.body.get("originalSchedule") or previous
    row.amount = data["amount"]
    row.body = {**row.body, "day": data["day"], "sourceAccountId": data["sourceAccountId"],
                "sourceAccount": data["sourceAccount"], "revision": data["scheduleRevision"]+1,
                **({"amount": data["amount"], "payeeRevision": data["payeeRevision"]} if data["internal"] else {}),
                "originalSchedule": original}
    change = {"id": uid(), "at": stamp(), "mockDate": data["clockDate"], "reason": data["reason"],
              "approvedBy": bank.user.id, "before": previous, "after": snapshot(bank, row)}
    row.body = {**row.body, "changes": [*row.body.get("changes", []), change]}
    touch(bank)
    bank.notify(bank.owner, row.body["recipient"]+"님 예약 1건 변경 · 모의 "+data["scheduledDate"]+" · 지금은 출금하지 않았습니다.")
    return details(bank, row)


def chat(bank, text):
    if bank.role != "personal":
        return None
    if re.fullmatch(r'(?:내\s*)?(?:1회\s*)?예약(?:\s*이체)?\s*(?:목록|내역)(?:\s*(?:보여\s*줘|조회|확인))?', text):
        rows = sorted(bank.rows(Schedule), key=lambda row: (row.body["status"] != "예약 중", row.body["day"], row.id))
        items = [snapshot(bank, row) for row in rows[:20]]
        return {"text": ("내 예약 이체 "+str(len(rows))+"건 · 가까운 미실행 예약부터 최대 20건을 표시합니다.\n"+
                         "\n".join(str(i+1)+"번 · "+item["recipient"]+" · "+item["scheduledDate"]+" · "+str(item["amount"])+"원 · "+item["status"] for i, item in enumerate(items)))
                        if rows else "등록한 예약 이체가 없습니다.",
                "scheduleItems": items, "scheduleContext": {"items": [{"id": item["id"], "revision": item["revision"]} for item in items], "clockDate": clock_date(bank).isoformat()},
                "everydayPage": "이체"}
    match = re.fullmatch(r'예약\s+([0-9a-fA-F-]{36}|[1-9]\d{0,2}번)\s+(\d{4}-\d{2}-\d{2})에\s+(.+?)\s+(.+?)에서\s*출금하도록\s*변경해\s*줘', text)
    if not match:
        return None
    from .everyday_chat import account_id, amount, request
    if match[1].endswith("번"):
        context = next((message["scheduleContext"] for message in reversed(bank.history()) if message.get("scheduleContext")), None)
        index = int(match[1][:-1])-1
        if not context or context["clockDate"] != clock_date(bank).isoformat() or index >= len(context["items"]):
            return {"text": "먼저 ‘내 예약 목록 보여줘’로 최신 목록을 조회한 뒤 그 목록의 번호를 지정해 주세요.", "everydayPage": "이체"}
        selected = context["items"][index]
        row = owned(bank, selected["id"], active=True)
        if row.body.get("revision", 1) != selected["revision"]:
            return {"text": "목록을 조회한 뒤 예약 조건이 바뀌었습니다. 내 예약 목록을 다시 조회해 주세요.", "everydayPage": "이체"}
    else:
        row = owned(bank, match[1].lower(), active=True)
    source, value = account_id(bank, match[4]), amount(match[3])
    if not source or not value:
        return {"text": "예약 ID, 실행 날짜, 원화 금액과 내 출금 계좌를 한 가지씩 정확히 지정해 주세요.", "everydayPage": "이체"}
    return request("schedule-update-preview", {"id": row.id, "revision": row.body.get("revision", 1),
        "scheduledDate": match[2], "amount": value, "sourceAccountId": source, "reason": "상담에서 명시 요청 · 예약 1건 변경"},
        "선택한 예약 1건의 변경 전후를 확인하고 별도로 승인해 주세요. 다른 회차는 변경하지 않습니다.", "이체")
