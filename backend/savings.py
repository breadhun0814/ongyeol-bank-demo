"""Synthetic fixed deposits. Integer interest, immutable contracts and owned cash entries."""
from datetime import date
import re

from .domain import require, stamp, uid, won
from .models import SavingsEntry, TermDeposit
from .recurring import base_date, clock_date, occurrence_date
from .savings_link import account_id as linked_account_id


PRODUCTS = [
    {"id": "DEMO-FIXED-6", "version": 1, "name": "온결 차곡 예금", "months": 6, "annualBps": 300, "earlyBps": 50, "minimum": 10000, "maximum": 10000000},
    {"id": "DEMO-FIXED-12", "version": 1, "name": "온결 한해 예금", "months": 12, "annualBps": 340, "earlyBps": 50, "minimum": 10000, "maximum": 10000000},
    {"id": "DEMO-FIXED-1", "version": 1, "name": "온결 한달 쉼표 예금", "months": 1, "annualBps": 230, "earlyBps": 30, "minimum": 10000, "maximum": 5000000},
    {"id": "DEMO-FIXED-3", "version": 1, "name": "온결 짧은 여유 예금", "months": 3, "annualBps": 270, "earlyBps": 40, "minimum": 10000, "maximum": 10000000},
    {"id": "DEMO-FIXED-24", "version": 1, "name": "온결 내일 준비 예금", "months": 24, "annualBps": 360, "earlyBps": 50, "minimum": 100000, "maximum": 10000000},
]
INSTALLMENT_PRODUCTS = [
    {"id": "DEMO-MONTHLY-3", "kind": "installment", "version": 1, "name": "온결 석달 적금", "months": 3, "annualBps": 280, "earlyBps": 50, "minimum": 10000, "maximum": 1000000},
    {"id": "DEMO-MONTHLY-6", "kind": "installment", "version": 1, "name": "온결 반년 적금", "months": 6, "annualBps": 320, "earlyBps": 50, "minimum": 10000, "maximum": 1000000},
    {"id": "DEMO-MONTHLY-3-COMPLETE", "kind": "installment", "version": 1, "name": "온결 완납 적금", "months": 3,
     "annualBps": 280, "completionBonusBps": 40, "earlyBps": 50, "minimum": 10000, "maximum": 1000000},
    {"id": "DEMO-MONTHLY-6-TRAVEL", "kind": "installment", "version": 1, "name": "온결 여행 적금", "months": 6, "annualBps": 300, "completionBonusBps": 30, "earlyBps": 50, "minimum": 10000, "maximum": 500000},
    {"id": "DEMO-MONTHLY-12-START", "kind": "installment", "version": 1, "name": "온결 첫걸음 적금", "months": 12, "annualBps": 330, "completionBonusBps": 20, "earlyBps": 50, "minimum": 1000, "maximum": 300000},
    {"id": "DEMO-MONTHLY-12-GOAL", "kind": "installment", "version": 1, "name": "온결 목표 적금", "months": 12, "annualBps": 350, "earlyBps": 50, "minimum": 10000, "maximum": 1000000},
    {"id": "DEMO-MONTHLY-24", "kind": "installment", "version": 1, "name": "온결 든든 미래 적금", "months": 24, "annualBps": 370, "completionBonusBps": 30, "earlyBps": 50, "minimum": 10000, "maximum": 1000000},
]
CONVENTION = "가상 상품·시연 금리. 단리, 실제 경과일/365, 원 미만 버림. 세금·수수료 없이 계산합니다. 모의 만기일에 입출금계좌로 자동 지급합니다."
INSTALLMENT_CONVENTION = "시연 적금. 첫 납입은 가입 시, 이후 가입일 기준 매달 실행합니다. 잔액 부족 회차는 건너뛰며, 이자는 납입 건별 실제 경과일/365 단리, 원 미만 버림으로 계산합니다."
INSTALLMENT_BALANCE_REQUEST = re.compile(r"(?:내\s*)?(?:정기\s*)?적금\s*(?:잔액|원금)(?:을)?\s*(?:조회|확인|알려\s*줘|보여\s*줘)?[?!]?")


def interest(principal, bps, days):
    return principal*bps*max(0, days)//3650000


def installment_interest(payments, bps, end):
    return sum(interest(payment["amount"], bps, (end-date.fromisoformat(payment["date"])).days)
               for payment in payments if payment["amount"])


def installment_maturity_bps(contract, payments):
    complete = sum(payment["amount"] > 0 for payment in payments) == contract["months"]
    return contract["annualBps"] + (contract.get("completionBonusBps", 0) if complete else 0)


def installment_date(body, index):
    return occurrence_date(body["openedDate"], "month", 1, index)


def deposit_product(identifier, bank=None):
    if bank is not None:
        from .product_revisions import resolve
        return resolve(bank,'savings',identifier)
    return next((product for product in (*PRODUCTS, *INSTALLMENT_PRODUCTS) if product["id"] == identifier), None)


def view(row):
    return {"id": row.id, "principal": row.principal, "revision": row.revision, **row.body}


def state(bank):
    from .product_revisions import catalogue
    from .checking import listing as checking_list
    available=catalogue(bank,'savings')
    deposits = sorted(bank.rows(TermDeposit), key=lambda row: (row.body["openedAt"], row.id), reverse=True)
    active_principal = sum(row.principal for row in deposits if row.body["status"] == "운용 중")
    installment_principal = sum(row.principal for row in deposits if row.body["status"] == "운용 중" and "payments" in row.body)
    return {"products": [p for p in available if p.get('kind')!='installment'], "installmentProducts": [p for p in available if p.get('kind')=='installment'], "installmentConvention": INSTALLMENT_CONVENTION,
            "convention": CONVENTION, "deposits": [view(row) for row in deposits],
            "activePrincipal": active_principal, "installmentPrincipal": installment_principal,
            "termPrincipal": active_principal-installment_principal, "totalAssets": checking_list(bank)['totalBalance']+active_principal}


def balance_answer(bank, text):
    import re
    from .checking import listing as checking_list
    from .goals import listing as goal_list
    checking_data, goal_data = checking_list(bank), goal_list(bank)
    data = state(bank)
    active = [row for row in data["deposits"] if row["status"] == "운용 중"]
    checking, installment = "입출금" in text, "적금" in text
    deposit = "예금" in text or bool(re.search(r"예[·./\s]*적금", text))
    if re.search("제외|빼고|말고", text) and (checking or deposit or installment):
        return {"text": "조회 범위를 확인해 주세요. 입출금 잔액, 예금 원금, 전체 자산 중 하나로 요청할 수 있습니다.", "scopeUnclear": True}
    if (deposit or installment) and not checking:
        label = "예·적금" if deposit and installment else "적금" if installment else "예금"
        scoped = [row for row in active if installment and "payments" in row or deposit and "payments" not in row]
        amount = sum(row["principal"] for row in scoped)
        return {"text": "현재 운용 중인 가상 "+label+" 원금은 "+won(amount)+"입니다. 입출금 잔액과 예상 이자는 포함하지 않습니다.",
                "evidence": bank.evidence([row["id"] for row in scoped], "로그인 고객 · 운용 중인 "+label+" 원금")}
    if (checking and (deposit or installment)) or (not checking and re.search(r"총\s*(?:잔액|자산)|전체|모든\s*계좌|합계|합쳐", text)):
        scoped = [row for row in active if not (deposit or installment) or (installment and "payments" in row or deposit and "payments" not in row)]
        amount = sum(row["principal"] for row in scoped)
        label = "적금" if installment and not deposit else "예·적금" if any("payments" in row for row in scoped) else "예금"
        if len(checking_data['accounts'])>1 or goal_data['heldTotal']:
            include_goals=not (checking or deposit or installment)
            held=goal_data['heldTotal'] if include_goals else 0
            return {'text':'현재 전체 입출금 잔액 '+won(checking_data['totalBalance'])+', 운용 중인 가상 '+label+' 원금 '+won(amount)+
                    (', 목표저축 보관액 '+won(held) if include_goals else ' · 목표저축 보관액 제외')+', 합계 '+won(checking_data['totalBalance']+amount+held)+'입니다. 예상 이자·외화는 포함하지 않습니다.',
                    'evidence':bank.evidence([*[r['id'] for r in checking_data['accounts']],*[r['id'] for r in scoped]],'로그인 고객 · 원화 자산 원금 범위')}
        return {"text": "현재 입출금 "+won(bank.account().balance)+", 운용 중인 가상 "+label+" 원금 "+won(amount)+", 합계 "+won(bank.account().balance+amount)+"입니다. 예상 이자는 포함하지 않습니다. 외화 잔액은 별도로 조회할 수 있습니다.",
                "evidence": bank.evidence(["DEMO-CHECKING", *[row["id"] for row in scoped]], "로그인 고객 · 입출금 잔액과 운용 중인 "+label+" 원금 합계")}
    if len(checking_data['accounts'])>1 or goal_data['heldTotal']:
        return {'text':'현재 전체 입출금 잔액은 '+won(checking_data['totalBalance'])+'입니다.\n'+'\n'.join(r['name']+' · '+won(r['balance']) for r in checking_data['accounts'] if r['status']=='사용 중')+'\n목표저축 보관액과 예적금 원금은 입출금 잔액에 포함하지 않습니다.',
                'evidence':bank.evidence([r['id'] for r in checking_data['accounts']],'로그인 고객 · 전체 입출금 잔액')}
    return {"text": "현재 로그인한 고객의 가상 원화 잔액은 "+won(bank.account().balance)+"입니다.",
            "evidence": bank.evidence(["DEMO-CHECKING"], "로그인 고객 · 온결 입출금 · 조회 시점 잔액")}


def owned(bank, identifier):
    row = bank.s.get(TermDeposit, identifier)
    require(row and row.owner == bank.owner, "이 고객의 가상 예금 계좌를 찾을 수 없습니다.", 404)
    require(row.body["status"] == "운용 중", "이미 지급을 완료한 예금입니다.", 409)
    return row


def certificate(bank, identifier):
    from .checking import view as account_view
    require(identifier, "증명서를 발급할 가상 예금 계좌를 선택해 주세요.")
    row = bank.s.get(TermDeposit, identifier)
    require(row and row.owner == bank.owner, "이 고객의 가상 예금 계좌를 찾을 수 없습니다.", 404)
    body = row.body
    return {"kind": "term-deposit", "issuedAt": stamp(), "asOf": clock_date(bank).isoformat(),
            "currency": "KRW", "depositId": row.id, "revision": row.revision,
            "principal": row.principal, "status": body["status"], "openedDate": body["openedDate"],
            "maturityDate": body["maturityDate"], "contract": body["contract"],
            "estimatedInterest": body["estimatedInterest"], "payout": body.get("payout"),
            'sourceAccountId':body.get('sourceAccountId','DEMO-CHECKING'),'sourceAccount':body.get('sourceAccount'),
            'linkedAccountId':linked_account_id(body),'linkedAccount':account_view(bank,linked_account_id(body),allow_closed=True),
            'linkChanges':body.get('linkChanges',[]),
            **({"estimatedBaseInterest": body["estimatedBaseInterest"]} if "estimatedBaseInterest" in body else {})}


CERTIFICATE_REQUEST = re.compile(
    r"(?:가상\s*)?(?:정기\s*)?(예금|적금)\s*증명서"
    r"(?:\s+([0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}))?"
    r"(?:\s*발급(?:해\s*줘)?)?"
)


def certificate_answer(bank, product, identifier):
    if not identifier:
        return {"text": "계좌 화면의 가상 "+product+" 계좌 ID를 확인해 “"+product+" 증명서 계좌ID”로 요청해 주세요."}
    row = bank.s.get(TermDeposit, identifier.lower())
    if not row or row.owner != bank.owner or ("payments" in row.body) != (product == "적금"):
        return {"text": "현재 로그인한 고객의 가상 "+product+" 계좌 ID를 확인해 주세요."}
    document = certificate(bank, row.id)
    return {"text": document["contract"]["name"]+"의 가상 정기"+product+" 증명서를 발급했습니다.",
            "statement": document, "evidence": bank.evidence([row.id], "로그인 고객 · 가상 정기"+product+" 증명서")}


def quote(row, at):
    body = row.body
    maturity = date.fromisoformat(body["maturityDate"])
    mature = at >= maturity
    end = maturity if mature else at
    days = (end-date.fromisoformat(body["openedDate"])).days
    bps = body["contract"]["annualBps" if mature else "earlyBps"]
    if mature and "payments" in body:
        bps = installment_maturity_bps(body["contract"], body["payments"])
    earned = installment_interest(body["payments"], bps, end) if "payments" in body else interest(row.principal, bps, days)
    return {"principal": row.principal, "interest": earned, "payout": row.principal+earned,
            "days": max(0, days), "appliedBps": bps, "payoutDate": end.isoformat(), "mature": mature}


def route(bank, path, data):
    from .checking import owned as checking_owned, view as account_view, PRIMARY
    today = clock_date(bank)
    if path == "savings-open-preview":
        product = deposit_product(data["productId"],bank)
        require(product, "가상 예금 상품을 찾을 수 없습니다.", 404)
        require(product.get('availableForNew',True),'신규 가입을 중지한 가상 상품입니다.',409)
        from .funding_accounts import source_id
        source=data.get('sourceAccountId') or source_id(bank,'savings')
        account=checking_owned(bank,source)
        require(product["minimum"] <= data["amount"] <= product["maximum"], "상품의 가입·납입 금액 범위를 확인해 주세요.")
        require(data["amount"] <= account.balance, "선택한 입출금계좌의 가상 잔액이 부족합니다.", 409)
        require(sum(row.body["status"] == "운용 중" for row in bank.rows(TermDeposit)) < 10, "운용 중인 가상 예금은 10개까지 가입할 수 있습니다.", 409)
        maturity = occurrence_date(today.isoformat(), "month", product["months"], 1)
        days = (maturity-today).days
        installment = product.get("kind") == "installment"
        expected = [{"amount": data["amount"], "date": installment_date({"openedDate": today.isoformat()}, i).isoformat()}
                    for i in range(product["months"])] if installment else []
        if installment:
            estimated = installment_interest(expected, installment_maturity_bps(product, expected), maturity)
        else:
            estimated = interest(data["amount"], product["annualBps"], days)
        bonus_estimate = {"estimatedBaseInterest": installment_interest(expected, product["annualBps"], maturity)} if product.get("completionBonusBps") else {}
        return bank.preview(path, {"amount": data["amount"], "contract": dict(product), "openedDate": today.isoformat(),
            "maturityDate": maturity.isoformat(), "maturityDay": (maturity-base_date(bank)).days,
            "estimatedInterest": estimated, **bonus_estimate,
            "days": days, "balance": account.balance, "version": bank.account().version,
            'sourceAccountId':source,'sourceAccount':account_view(bank,source),
            "clockDay": bank.day(), "convention": INSTALLMENT_CONVENTION if installment else CONVENTION})
    row = owned(bank, data["id"])
    source=linked_account_id(row.body)
    account=checking_owned(bank,source)
    return bank.preview(path, {"depositId": row.id, "depositRevision": row.revision, "name": row.body["contract"]["name"],
        **quote(row, today), "version": bank.account().version, "balance": account.balance, 'sourceAccountId':source,'sourceAccount':account_view(bank,source), "clockDay": bank.day(), "convention": row.body["convention"]})


def pay_installment(bank, row, due):
    from .checking import owned as checking_owned, touch, PRIMARY
    source=linked_account_id(row.body)
    account = checking_owned(bank,source,owner=row.owner)
    amount = row.body["monthlyAmount"]
    entry_id = uid()
    paid = account.balance >= amount
    if paid:
        account.balance -= amount
        touch(bank,account,owner=row.owner)
        row.principal += amount
        bank.s.add(SavingsEntry(id=entry_id, owner=row.owner, amount=amount, body={"depositId": row.id,
            "direction": "debit", "name": row.body["contract"]["name"], "status": "적금 납입", "at": stamp(),
            "mockDate": due.isoformat(), "principal": amount, "interest": 0, "automatic": True,'accountId':source}))
        from .alerts import evaluate
        evaluate(bank, row.owner, "savings", amount, account.balance+amount, account.balance, "savings:"+entry_id,account_id=source)
    else:
        bank.notify(row.owner, row.body["contract"]["name"]+" 가상 월 납입 회차 건너뜀 · 잔액 부족")
    payment = {"date": due.isoformat(), "amount": amount if paid else 0, "status": "납입 완료" if paid else "잔액 부족"}
    row.body = {**row.body, "payments": [*row.body["payments"], payment]}
    row.revision += 1


def payout(bank, row, at, automatic=False):
    require(row.body["status"] == "운용 중", "이미 지급을 완료한 예금입니다.", 409)
    result = quote(row, at)
    from .checking import owned as checking_owned, touch, PRIMARY,view as account_view
    source=linked_account_id(row.body)
    account = checking_owned(bank,source,owner=row.owner)
    account.balance += result["payout"]
    touch(bank,account,owner=row.owner)
    row.revision += 1
    status = "만기 지급" if result["mature"] else "중도 해지"
    recorded = stamp()
    identifier = uid()
    row.body = {**row.body, "status": status, "paidAt": recorded, "payout": result, "payoutEntryId": identifier,'payoutAccount':account_view(bank,source,owner=row.owner)}
    bank.s.add(SavingsEntry(id=identifier, owner=row.owner, amount=result["payout"], body={"depositId": row.id,
        "direction": "credit", "name": row.body["contract"]["name"], "status": status, "at": recorded,
        "mockDate": result["payoutDate"], "principal": row.principal, "interest": result["interest"], "automatic": automatic,'accountId':source}))
    bank.notify(row.owner, row.body["contract"]["name"]+" 가상 "+status+" · 원금과 이자를 입출금계좌로 지급했습니다.")
    return view(row)


def confirm(bank, path, data):
    from .checking import owned as checking_owned, touch, PRIMARY
    source=data.get('sourceAccountId') or PRIMARY
    account=checking_owned(bank,source)
    require(bank.day() == data["clockDay"] and bank.account().version == data["version"] and account.balance == data["balance"],
            "모의 날짜 또는 입출금 잔액이 바뀌었습니다. 미리보기를 다시 생성해 주세요.", 409)
    if path == "savings-close-confirm":
        row = owned(bank, data["depositId"])
        require(linked_account_id(row.body)==source,'계약의 연결 계좌가 바뀌었습니다. 다시 확인해 주세요.',409)
        require(row.revision == data["depositRevision"], "예금 상태가 바뀌었습니다. 다시 확인해 주세요.", 409)
        return payout(bank, row, clock_date(bank))
    current = deposit_product(data["contract"]["id"],bank)
    require(current == data["contract"], "상품 조건이 바뀌었습니다. 다시 확인해 주세요.", 409)
    require(sum(row.body["status"] == "운용 중" for row in bank.rows(TermDeposit)) < 10, "운용 중인 가상 예금은 10개까지 가입할 수 있습니다.", 409)
    require(account.balance >= data["amount"], "입출금 잔액이 부족합니다.", 409)
    account.balance -= data["amount"]
    touch(bank,account)
    at, identifier, entry_id = stamp(), uid(), uid()
    installments = {"monthlyAmount": data["amount"], "payments": [{"date": data["openedDate"], "amount": data["amount"], "status": "납입 완료"}]} if current.get("kind") == "installment" else {}
    row = TermDeposit(id=identifier, owner=bank.owner, principal=data["amount"], revision=1,
        body={key: data[key] for key in ("contract", "openedDate", "maturityDate", "maturityDay", "estimatedInterest", "days", "convention")} |
             {"status": "운용 중", "openedAt": at, "fundingEntryId": entry_id,'sourceAccountId':source,'sourceAccount':data.get('sourceAccount')} | installments |
             ({"estimatedBaseInterest": data["estimatedBaseInterest"]} if "estimatedBaseInterest" in data else {}))
    bank.s.add(row)
    bank.s.add(SavingsEntry(id=entry_id, owner=bank.owner, amount=data["amount"], body={"depositId": identifier,
        "direction": "debit", "name": data["contract"]["name"], "status": "적금 첫 납입" if installments else "예금 가입", "at": at,
        "mockDate": data["openedDate"], "principal": data["amount"], "interest": 0, "automatic": False,'accountId':source}))
    from .alerts import evaluate
    evaluate(bank, bank.owner, "savings", data["amount"], account.balance+data["amount"], account.balance, "savings:"+entry_id,account_id=source)
    bank.notify(bank.owner, data["contract"]["name"]+" 가상 가입 완료 · 모의 만기 "+data["maturityDate"])
    return view(row)
