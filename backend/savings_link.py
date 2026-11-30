"""Explicitly change future servicing, preserving the original savings contract and entries."""
import re

from .checking import PRIMARY, owned as account_owned, touch, view as account_view
from .domain import require, stamp, uid
from .recurring import clock_date

NOTICE = "연결 변경만으로 돈을 옮기지 않습니다. 승인 후의 적금 자동 납입과 예·적금 중도 해지·만기 지급에 새 계좌를 사용합니다. 가입 당시 계약·기존 출금과 납입 기록은 그대로 보존합니다. 이미 건너뛴 회차를 다시 납입하지 않습니다."


def account_id(body):
    return body.get("linkedAccountId") or body.get("sourceAccountId") or PRIMARY


def preview(bank, data):
    from .savings import owned
    row = owned(bank, data["id"])
    require(row.revision == data["revision"], "예·적금 상태가 바뀌었습니다. 최신 내용을 확인해 주세요.", 409)
    previous = account_id(row.body)
    require(previous != data["accountId"], "이미 연결한 계좌입니다.", 409)
    require(len(row.body.get("linkChanges", [])) < 200, "시연 연결 변경 이력 한도에 도달했습니다.", 409)
    return bank.preview("savings-link-preview", {
        "depositId": row.id, "depositRevision": row.revision,
        "name": row.body.get("nickname") or row.body["contract"]["name"],
        "contract": dict(row.body["contract"]), "reason": data["reason"],
        "previousAccount": account_view(bank, previous),
        "sourceAccount": account_view(bank, data["accountId"]),
        "accountVersion": bank.account().version, "clockDate": clock_date(bank).isoformat(), "notice": NOTICE,
    })


def confirm(bank, data):
    from .savings import owned
    from .savings_management import details
    row = owned(bank, data["depositId"])
    require(row.revision == data["depositRevision"] and bank.account().version == data["accountVersion"]
            and clock_date(bank).isoformat() == data["clockDate"]
            and account_id(row.body) == data["previousAccount"]["id"],
            "예·적금이나 계좌·모의 날짜가 바뀌었습니다. 다시 미리보기해 주세요.", 409)
    target = account_owned(bank, data["sourceAccount"]["id"])
    require(target.version == data["sourceAccount"]["revision"], "새 연결 계좌가 바뀌었습니다. 다시 확인해 주세요.", 409)
    account_owned(bank, data["previousAccount"]["id"])
    history = [*row.body.get("linkChanges", []), {
        "id": uid(), "at": stamp(), "mockDate": data["clockDate"], "reason": data["reason"],
        "previousAccount": data["previousAccount"], "account": data["sourceAccount"], "approvedBy": bank.user.id,
    }]
    row.body = {**row.body, "linkedAccountId": data["sourceAccount"]["id"],
                "linkedAccount": data["sourceAccount"], "linkChanges": history}
    row.revision += 1
    touch(bank)
    bank.notify(bank.owner, data["name"]+" 연결 계좌 변경 · 앞으로의 납입·지급에 "+data["sourceAccount"]["name"]+" 사용")
    bank.s.flush()
    return details(bank, row)


def chat(bank, text):
    if bank.role != "personal":
        return None
    # Exact owned contract name or ID; ambiguous names never choose the newest account.
    match = re.fullmatch(r'["“]([^"”]{1,100})["”](?:의)?\s*연결\s*계좌(?:를)?\s*["“]([^"”]{1,40})["”](?:으로|로)\s*변경해\s*줘', text)
    if not match:
        return None
    from .models import TermDeposit
    from .everyday_chat import account_id as checking_id, request
    rows = [row for row in bank.rows(TermDeposit) if row.body["status"] == "운용 중"
            and match[1] in {row.id, row.body.get("nickname"), row.body["contract"]["name"]}]
    target = checking_id(bank, match[2])
    if len(rows) != 1 or not target:
        return {"text": "운용 중인 내 예·적금 계약과 새 입출금계좌를 하나씩 정확히 지정해 주세요. 같은 상품을 여러 개 가입했다면 계약 ID나 고유한 계좌 별명을 사용하세요.", "everydayPage": "계좌"}
    row = rows[0]
    return request("savings-link-preview", {"id": row.id, "revision": row.revision, "accountId": target,
                   "reason": "상담에서 명시 요청 · 연결 계좌 변경"}, "앞으로의 납입·지급 계좌 변경을 별도로 승인해 주세요. 지금은 돈을 옮기지 않습니다.", "계좌")
