"""Synthetic invoices and explicitly approved one-off payment schedules."""
from datetime import date, timedelta
from sqlalchemy import select

from .checking import PRIMARY, cash_entry, owned as account_owned, same_state, touch, view as account_view
from .domain import require, stamp, uid, won
from .models import BillInvoice, User
from .recurring import clock_date

EXAMPLES = [("ELECTRIC", "가상 전기요금", 45000, 7), ("TELECOM", "가상 통신요금", 55000, 10), ("HOUSING", "가상 관리비", 120000, 14)]
NOTICE = "직접 확인해 불러온 가상 청구서만 처리합니다. 실제 기관 조회·지로 전송·자동 갱신은 없습니다. 예약은 금액을 미리 묶어 두지 않으며, 자동 납부도 기관별로 승인한 한도·계좌의 모의 납기일에 한 번만 시도합니다."


def owned(bank, identifier):
    row = bank.s.get(BillInvoice, identifier)
    require(row and row.owner == bank.owner, "이 고객의 가상 청구서를 찾을 수 없습니다.", 404)
    return row


def view(bank, row):
    return {"id": row.id, "reference": row.reference, "amount": row.amount, "revision": row.revision,
            **row.body, "overdue": row.body["status"] != "납부 완료" and row.body["dueDate"] < clock_date(bank).isoformat()}


def listing(bank):
    rows = [view(bank, row) for row in bank.rows(BillInvoice)]
    rows.sort(key=lambda r: (r["status"] == "납부 완료", r["dueDate"], r["reference"]))
    return {"bills": rows, "unpaidTotal": sum(r["amount"] for r in rows if r["status"] != "납부 완료"), "clockDate": clock_date(bank).isoformat(), "notice": NOTICE}


def route(bank, path, data):
    today = clock_date(bank)
    if path == "bill-list": return listing(bank)
    if path == "bill-import-preview":
        known = {b.reference for b in bank.rows(BillInvoice)}
        bills = [{"reference": "DEMO-"+code+"-"+today.isoformat()[:7], "name": name, "amount": amount,
                  "dueDate": (today+timedelta(days=days)).isoformat()} for code,name,amount,days in EXAMPLES]
        new = [b for b in bills if b["reference"] not in known]
        require(new, "이번 모의 월의 가상 청구서를 이미 불러왔습니다.", 409)
        require(len(bank.rows(BillInvoice))+len(new) <= 120, "시연 청구서 보관 한도에 도달했습니다.", 409)
        return bank.preview(path, {"bills": new, "total":sum(b["amount"] for b in new), "month": today.isoformat()[:7], "notice": NOTICE})
    row = owned(bank, data["id"])
    if path == "bill-receipt":
        require(row.body["status"] == "납부 완료", "완료한 납부의 확인증만 볼 수 있습니다.", 409)
        return row.body["receipt"]
    if path == "bill-stop-preview":
        require(row.body["status"] == "예약 중", "취소할 예약 납부가 없습니다.", 409)
        return bank.preview(path, {"bill":view(bank,row), "billRevision":row.revision, "notice":NOTICE})
    require(row.body["status"] in {"미납", "납부 실패"}, "이미 완료하거나 예약한 청구서입니다.", 409)
    account = account_owned(bank, data["accountId"])
    if data["scheduledDate"]:
        try: due = date.fromisoformat(data["scheduledDate"])
        except ValueError: require(False, "실제 존재하는 납부 예약일을 선택해 주세요.")
        require(1 <= (due-today).days <= 365, "예약 납부는 모의 날짜 다음 날부터 365일 이내로 지정해 주세요.")
    else:
        require(account.balance >= row.amount, "출금 계좌의 가상 잔액이 부족합니다.", 409)
    return bank.preview(path, {**{k:v for k,v in data.items() if k!='id'}, "bill":view(bank,row), "billRevision":row.revision,
                              "sourceAccount":account_view(bank,data["accountId"]), "accountVersion":bank.account().version,
                              "clockDate":today.isoformat(), "notice":NOTICE})


def pay(bank, row, on_date, automatic=False):
    body = row.body
    account = account_owned(bank, body["accountId"])
    require(body["status"] != "납부 완료", "이미 납부한 청구서입니다.", 409)
    require(account.balance >= row.amount, "출금 계좌의 가상 잔액이 부족합니다.", 409)
    before = account.balance
    account.balance -= row.amount
    touch(bank, account)
    group = uid()
    source = account_view(bank, body["accountId"])
    receipt = {"id": group, "billId":row.id, "reference":row.reference, "name":body["name"], "amount":row.amount,
               "sourceAccount":source, "balanceBefore":before, "balanceAfter":account.balance,
               "paidDate":on_date.isoformat(), "at":stamp(), "automatic":automatic, "status":"납부 완료",
               "notice":"가상 납부 확인증 · 외부 기관의 수납 확인이 아닙니다."}
    receipt.update({k:body.get(k) for k in ('origin','sourceId','sourceFilename','sourceRow','sourceLineStart','sourceLineEnd','connectionId','billerId','billingMonth','customerNumberMasked','memo','reservationKind','autoPayConsent')})
    corrections = body.get("corrections", [])
    if corrections:
        latest = corrections[-1]
        receipt["correctionSummary"] = {
            "count": len(corrections), "previousAmount": latest["amount"],
            "previousDueDate": latest["dueDate"], "previousSourceId": latest["sourceId"],
            "appliedDueDate": body["dueDate"],
        }
    entry = cash_entry(bank, body["accountId"], row.amount, "debit", "bill", body["name"], group,
                       billId=row.id, reference=row.reference, mockDate=on_date.isoformat(), receipt=receipt)
    row.body = {**body, "status":"납부 완료", "receipt":receipt, "entryId":entry.id,
                "attempts":[*body.get("attempts",[]), {"date":on_date.isoformat(),"status":"납부 완료","automatic":automatic}]}
    row.revision += 1
    bank.notify(bank.owner, body["name"]+" 가상 납부 완료 · "+won(row.amount))
    return receipt


def confirm(bank, path, data):
    today = clock_date(bank)
    if path == "bill-import-confirm":
        require(data["month"] == today.isoformat()[:7], "모의 월이 변경됐습니다. 청구서를 다시 불러와 주세요.", 409)
        known = {b.reference for b in bank.rows(BillInvoice)}
        require(len(known)+sum(b['reference'] not in known for b in data['bills'])<=120,'시연 청구서 보관 한도에 도달했습니다.',409)
        created = []
        for b in data["bills"]:
            if b["reference"] in known: continue
            row = BillInvoice(id=uid(), owner=bank.owner, reference=b["reference"], amount=b["amount"], revision=1,
                              body={"name":b["name"], "dueDate":b["dueDate"], "status":"미납", "createdAt":stamp(), "attempts":[]})
            bank.s.add(row)
            created.append(row.id)
        touch(bank)
        return {"created":created, "count":len(created)}
    row = owned(bank, data["bill"]["id"])
    require(row.revision == data["billRevision"], "청구서 상태가 변경됐습니다. 다시 확인해 주세요.", 409)
    if path == "bill-stop-confirm":
        require(row.body["status"] == "예약 중", "예약 납부 상태가 변경됐습니다.", 409)
        row.body = {**row.body, "status":"미납", "scheduledDate":None,'reservationKind':None,
                    "attempts":[*row.body.get('attempts',[]), {"date":today.isoformat(), "status":"예약 취소",'accountId':row.body['accountId'],'scheduledDate':row.body['scheduledDate'],'autoPayConsent':row.body.get('autoPayConsent'),'by':bank.user.id}]}
        row.revision += 1
        touch(bank)
        return view(bank,row)
    same_state(bank,data)
    require(data["clockDate"] == today.isoformat(), "모의 날짜가 변경됐습니다. 다시 확인해 주세요.", 409)
    account_owned(bank,data["accountId"])
    require(row.body["status"] in {"미납", "납부 실패"}, "청구서 상태가 변경됐습니다.", 409)
    row.body = {**row.body, "accountId":data["accountId"], "scheduledDate":data["scheduledDate"],'reservationKind':'manual','autoPayConsent':None}
    if data["scheduledDate"]:
        row.body = {**row.body, "status":"예약 중", "reservedAt":stamp()}
        row.revision += 1
        touch(bank)
        return view(bank,row)
    return pay(bank,row,today)


def execute_scheduled(bank, row, due_date):
    """One attempt per approved invoice; failure requires another explicit approval."""
    actor = type(bank)(bank.s, bank.s.scalar(select(User).where(User.owner == row.owner, User.role == "personal")))
    account = account_owned(actor,row.body["accountId"])
    if account.balance >= row.amount:
        return pay(actor,row,due_date,automatic=True)
    row.body = {**row.body, "status":"납부 실패", "failure":"예약일 잔액 부족 · 자동 재시도 없음",
                "attempts":[*row.body.get('attempts',[]), {"date":due_date.isoformat(),"status":"잔액 부족","automatic":True}]}
    row.revision += 1
    touch(actor)
    actor.notify(actor.owner,row.body["name"]+" 예약 납부 실패 · 출금되지 않았습니다.")
