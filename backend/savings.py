"""Synthetic fixed deposits. Integer interest, immutable contracts and owned cash entries."""
from datetime import date

from .domain import require, stamp, uid, won
from .models import SavingsEntry, TermDeposit
from .recurring import base_date, clock_date, occurrence_date


PRODUCTS = [
    {"id": "DEMO-FIXED-6", "version": 1, "name": "온결 차곡 예금", "months": 6, "annualBps": 300, "earlyBps": 50, "minimum": 10000, "maximum": 10000000},
    {"id": "DEMO-FIXED-12", "version": 1, "name": "온결 한해 예금", "months": 12, "annualBps": 340, "earlyBps": 50, "minimum": 10000, "maximum": 10000000},
]
CONVENTION = "가상 상품·시연 금리. 단리, 실제 경과일/365, 원 미만 버림. 세금·수수료 없이 계산합니다. 모의 만기일에 입출금계좌로 자동 지급합니다."


def interest(principal, bps, days):
    return principal*bps*max(0, days)//3650000


def view(row):
    return {"id": row.id, "principal": row.principal, "revision": row.revision, **row.body}


def state(bank):
    deposits = sorted(bank.rows(TermDeposit), key=lambda row: (row.body["openedAt"], row.id), reverse=True)
    active_principal = sum(row.principal for row in deposits if row.body["status"] == "운용 중")
    return {"products": PRODUCTS, "convention": CONVENTION, "deposits": [view(row) for row in deposits],
            "activePrincipal": active_principal, "totalAssets": bank.account().balance+active_principal}


def balance_answer(bank, text):
    import re
    data = state(bank)
    active = [row for row in data["deposits"] if row["status"] == "운용 중"]
    checking, deposit = "입출금" in text, "예금" in text
    if re.search("제외|빼고|말고", text) and (checking or deposit):
        return {"text": "조회 범위를 확인해 주세요. 입출금 잔액, 예금 원금, 전체 자산 중 하나로 요청할 수 있습니다.", "scopeUnclear": True}
    if deposit and not checking:
        return {"text": "현재 운용 중인 가상 예금 원금은 "+won(data["activePrincipal"])+"입니다. 입출금 잔액과 예상 이자는 포함하지 않습니다.",
                "evidence": bank.evidence([row["id"] for row in active], "로그인 고객 · 운용 중인 예금 원금")}
    if (checking and deposit) or (not checking and re.search(r"총\s*(?:잔액|자산)|전체|모든\s*계좌|합계|합쳐", text)):
        return {"text": "현재 입출금 "+won(bank.account().balance)+", 운용 중인 가상 예금 원금 "+won(data["activePrincipal"])+", 합계 "+won(data["totalAssets"])+"입니다. 예상 이자는 포함하지 않습니다.",
                "evidence": bank.evidence(["DEMO-CHECKING", *[row["id"] for row in active]], "로그인 고객 · 입출금 잔액과 운용 중인 예금 원금 합계")}
    return {"text": "현재 로그인한 고객의 가상 원화 잔액은 "+won(bank.account().balance)+"입니다.",
            "evidence": bank.evidence(["DEMO-CHECKING"], "로그인 고객 · 온결 입출금 · 조회 시점 잔액")}


def owned(bank, identifier):
    row = bank.s.get(TermDeposit, identifier)
    require(row and row.owner == bank.owner, "이 고객의 가상 예금 계좌를 찾을 수 없습니다.", 404)
    require(row.body["status"] == "운용 중", "이미 지급을 완료한 예금입니다.", 409)
    return row


def quote(row, at):
    body = row.body
    maturity = date.fromisoformat(body["maturityDate"])
    mature = at >= maturity
    end = maturity if mature else at
    days = (end-date.fromisoformat(body["openedDate"])).days
    bps = body["contract"]["annualBps" if mature else "earlyBps"]
    earned = interest(row.principal, bps, days)
    return {"principal": row.principal, "interest": earned, "payout": row.principal+earned,
            "days": max(0, days), "appliedBps": bps, "payoutDate": end.isoformat(), "mature": mature}


def route(bank, path, data):
    today = clock_date(bank)
    if path == "savings-open-preview":
        product = next((p for p in PRODUCTS if p["id"] == data["productId"]), None)
        require(product, "가상 예금 상품을 찾을 수 없습니다.", 404)
        require(product["minimum"] <= data["amount"] <= product["maximum"], "가입 금액은 1만원부터 1천만원까지입니다.")
        require(data["amount"] <= bank.account().balance, "입출금계좌의 가상 잔액이 부족합니다.", 409)
        require(sum(row.body["status"] == "운용 중" for row in bank.rows(TermDeposit)) < 10, "운용 중인 가상 예금은 10개까지 가입할 수 있습니다.", 409)
        maturity = occurrence_date(today.isoformat(), "month", product["months"], 1)
        days = (maturity-today).days
        return bank.preview(path, {"amount": data["amount"], "contract": dict(product), "openedDate": today.isoformat(),
            "maturityDate": maturity.isoformat(), "maturityDay": (maturity-base_date(bank)).days,
            "estimatedInterest": interest(data["amount"], product["annualBps"], days), "days": days,
            "balance": bank.account().balance, "version": bank.account().version, "clockDay": bank.day(), "convention": CONVENTION})
    row = owned(bank, data["id"])
    return bank.preview(path, {"depositId": row.id, "depositRevision": row.revision, "name": row.body["contract"]["name"],
        **quote(row, today), "version": bank.account().version, "balance": bank.account().balance, "clockDay": bank.day(), "convention": CONVENTION})


def payout(bank, row, at, automatic=False):
    require(row.body["status"] == "운용 중", "이미 지급을 완료한 예금입니다.", 409)
    result = quote(row, at)
    account = bank.account(row.owner)
    account.balance += result["payout"]
    account.version += 1
    row.revision += 1
    status = "만기 지급" if result["mature"] else "중도 해지"
    recorded = stamp()
    identifier = uid()
    row.body = {**row.body, "status": status, "paidAt": recorded, "payout": result, "payoutEntryId": identifier}
    bank.s.add(SavingsEntry(id=identifier, owner=row.owner, amount=result["payout"], body={"depositId": row.id,
        "direction": "credit", "name": row.body["contract"]["name"], "status": status, "at": recorded,
        "mockDate": result["payoutDate"], "principal": row.principal, "interest": result["interest"], "automatic": automatic}))
    bank.notify(row.owner, row.body["contract"]["name"]+" 가상 "+status+" · 원금과 이자를 입출금계좌로 지급했습니다.")
    return view(row)


def confirm(bank, path, data):
    require(bank.day() == data["clockDay"] and bank.account().version == data["version"] and bank.account().balance == data["balance"],
            "모의 날짜 또는 입출금 잔액이 바뀌었습니다. 미리보기를 다시 생성해 주세요.", 409)
    if path == "savings-close-confirm":
        row = owned(bank, data["depositId"])
        require(row.revision == data["depositRevision"], "예금 상태가 바뀌었습니다. 다시 확인해 주세요.", 409)
        return payout(bank, row, clock_date(bank))
    current = next((p for p in PRODUCTS if p["id"] == data["contract"]["id"]), None)
    require(current == data["contract"], "상품 조건이 바뀌었습니다. 다시 확인해 주세요.", 409)
    require(sum(row.body["status"] == "운용 중" for row in bank.rows(TermDeposit)) < 10, "운용 중인 가상 예금은 10개까지 가입할 수 있습니다.", 409)
    account = bank.account()
    require(account.balance >= data["amount"], "입출금 잔액이 부족합니다.", 409)
    account.balance -= data["amount"]
    account.version += 1
    at, identifier, entry_id = stamp(), uid(), uid()
    row = TermDeposit(id=identifier, owner=bank.owner, principal=data["amount"], revision=1,
        body={key: data[key] for key in ("contract", "openedDate", "maturityDate", "maturityDay", "estimatedInterest", "days", "convention")} |
             {"status": "운용 중", "openedAt": at, "fundingEntryId": entry_id})
    bank.s.add(row)
    bank.s.add(SavingsEntry(id=entry_id, owner=bank.owner, amount=data["amount"], body={"depositId": identifier,
        "direction": "debit", "name": data["contract"]["name"], "status": "예금 가입", "at": at,
        "mockDate": data["openedDate"], "principal": data["amount"], "interest": 0, "automatic": False}))
    from .alerts import evaluate
    evaluate(bank, bank.owner, "savings", data["amount"], account.balance+data["amount"], account.balance, "savings:"+entry_id)
    bank.notify(bank.owner, data["contract"]["name"]+" 가상 가입 완료 · 모의 만기 "+data["maturityDate"])
    return view(row)
