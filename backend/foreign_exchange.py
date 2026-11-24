"""Synthetic currency balances and owned, non-executable application drafts."""
import re

from .domain import require, stamp, uid
from .models import ForeignAccount, RemittanceDraft

CURRENCIES = {"USD": {"digits": 2, "destinations": ["US"]},
              "JPY": {"digits": 0, "destinations": ["JP"]},
              "EUR": {"digits": 2, "destinations": ["DE", "FR"]}}
DEMO_BALANCES = {
    "customer-1": {"USD": 125000, "JPY": 48000, "EUR": 25000},
    "customer-2": {"USD": 45000, "JPY": 17000, "EUR": 0},
}
BALANCE_REQUEST = re.compile(
    r"(?:내\s*)?(외화(?:\s*계좌)?|USD|EUR|JPY|달러|유로|엔화)\s*잔액(?:을)?\s*(?:조회|확인|알려\s*줘|보여\s*줘)?[?!]?",
    re.IGNORECASE,
)
DRAFT_REQUEST = re.compile(
    r"(?:(?:가상|시연용)\s*)?해외\s*송금\s*(?:신청서\s*)?초안(?:을)?"
    r"\s*(?:(?:작성|만들어|열어)(?:\s*해)?(?:\s*줘|\s*주세요)?)?[?!]?"
)


def remittance_chat_answer(text):
    if DRAFT_REQUEST.fullmatch(text.strip()):
        return {"text": "받는 분, 통화와 국가, 금액, 목적을 입력하면 가상 해외송금 초안을 확인할 수 있습니다.",
                "remittanceForm": True}
    if re.search(r"해외\s*송금", text) and not re.search(r"약관|규정|조항|정책|절차|방법|어떻게", text):
        return {"text": "해외송금은 가상 초안으로 작성할 수 있습니다. 채팅에 ‘해외송금 초안’을 입력해 주세요."}
    return None


def balance_answer(bank, scope):
    code = {"달러": "USD", "유로": "EUR", "엔화": "JPY"}.get(scope, scope.upper())
    accounts = sorted(bank.rows(ForeignAccount), key=lambda row: row.currency)
    if code in CURRENCIES:
        accounts = [row for row in accounts if row.currency == code]
    amounts = []
    for row in accounts:
        digits = CURRENCIES[row.currency]["digits"]
        whole, fraction = divmod(row.balance_minor, 10**digits)
        number = f"{whole:,}"+(f".{fraction:0{digits}d}" if digits else "")
        amounts.append(row.currency+" "+number)
    label = code if code in CURRENCIES else "전체 외화"
    return {"text": "가상 외화 잔액 · "+" / ".join(amounts) if amounts else "해당 통화의 가상 외화 계좌가 없습니다.",
            "evidence": bank.evidence(["DEMO-FX-"+row.currency for row in accounts], "로그인 고객 · "+label+" 잔액")}


def ensure_demo_balances(session, owner):
    for currency, balance in DEMO_BALANCES.get(owner, {}).items():
        if not session.get(ForeignAccount, (owner, currency)):
            session.add(ForeignAccount(owner=owner, currency=currency, balance_minor=balance))


def state(bank):
    accounts = [{"currency": row.currency, "balanceMinor": row.balance_minor, **CURRENCIES[row.currency]}
                for row in bank.rows(ForeignAccount)]
    drafts = sorted(bank.rows(RemittanceDraft), key=lambda row: (row.body["at"], row.id), reverse=True)
    return {"accounts": accounts, "drafts": [{"id": row.id, **row.body} for row in drafts]}


def route(bank, path, data):
    if path == "remittance-draft-get":
        row = bank.s.get(RemittanceDraft, data["id"])
        require(row and row.owner == bank.owner, "이 고객의 해외송금 초안을 찾을 수 없습니다.", 404)
        return {"id": row.id, **row.body}
    settings = validate_draft(bank, data)
    if path == "remittance-draft-preview":
        return bank.preview(path, {**data, "digits": settings["digits"]})
    return store_draft(bank, data, settings)


def validate_draft(bank, data):
    account = bank.s.get(ForeignAccount, (bank.owner, data["currency"]))
    require(account, "이 고객의 가상 외화 계좌가 없습니다.", 404)
    settings = CURRENCIES[account.currency]
    require(data["destination"] in settings["destinations"], "선택한 통화와 국가 조합을 확인해 주세요.")
    require(data["amountMinor"] <= account.balance_minor, "가상 외화 잔액 이내에서 초안을 작성해 주세요.", 409)
    require(len(bank.rows(RemittanceDraft)) < 50, "해외송금 초안은 고객당 50개까지 작성할 수 있습니다.", 409)
    return settings


def store_draft(bank, data, settings):
    row = RemittanceDraft(id=uid(), owner=bank.owner, body={
        **data, "digits": settings["digits"], "at": stamp(), "status": "시연용 초안",
    })
    bank.s.add(row)
    return {"id": row.id, **row.body}


def confirm_draft(bank, data):
    result = store_draft(bank, data, validate_draft(bank, data))
    bank.message("가상 해외송금 초안을 저장했습니다.", remittanceDraftId=result["id"])
    return result
