"""Owner-scoped virtual account history and recipient favorites."""
from datetime import date, datetime
import re
import unicodedata

from .domain import SEOUL, require, stamp, uid
from .models import CardPayment, Payee, SavingsEntry, TransactionAnnotation, CashEntry


def entries(bank):
    rows = [{"id": "transfer:" + t["id"], "sourceId": t["id"], "kind": "transfer", "direction": "debit",
             "name": t["recipient"], "amount": t["amount"], "at": t["at"], "status": t["status"], "category": "transfer", "accountId":t.get('sourceAccountId','DEMO-CHECKING')} for t in bank.transfers()]
    for payment in bank.rows(CardPayment):
        b = payment.body
        rows.append({"id": "card:" + payment.id, "sourceId": payment.id, "kind": "card", "direction": "debit", "name": b["merchant"],
                     "amount": b.get('netAmount',payment.amount), "grossAmount":payment.amount,"discountAmount":b.get('discountAmount',0), "at": b["at"], "status": "승인 완료 · 이후 취소" if b["status"] == "취소 완료" else b["status"], "category": b["category"],'accountId':b.get('sourceAccountId') or 'DEMO-CHECKING'})
        if b["status"] == "취소 완료":
            rows.append({"id": "card-cancel:" + payment.id, "sourceId": payment.id, "kind": "card", "direction": "credit", "name": b["merchant"],
                         "amount": b.get('netAmount',payment.amount), "grossAmount":payment.amount,"discountAmount":b.get('discountAmount',0), "at": b["cancelledAt"], "status": "취소 금액 복구", "category": b["category"],'accountId':b.get('sourceAccountId') or 'DEMO-CHECKING'})
    rows += [{"id": "savings:"+row.id, "sourceId": row.body["depositId"], "kind": "savings", "direction": row.body["direction"],
              "name": row.body["name"], "amount": row.amount, "at": row.body["at"], "status": row.body["status"],
              "category": "savings", "mockDate": row.body["mockDate"], "interest": row.body["interest"],'accountId':row.body.get('accountId') or 'DEMO-CHECKING'} for row in bank.rows(SavingsEntry)]
    rows += [{"id":"cash:"+r.id, "sourceId":r.id, "amount":r.amount, "category":r.body['kind'], **r.body} for r in bank.rows(CashEntry)]
    annotations = {row.source_key: row for row in bank.rows(TransactionAnnotation)}
    for row in rows:
        row.setdefault('accountId','DEMO-CHECKING')
        annotation = annotations.get(row["kind"]+":"+row["sourceId"])
        original = row["name"]
        row.update(originalName=original, originalCategory=row["category"], alias="", annotationRevision=0)
        if annotation:
            row.update(alias=annotation.body["alias"], name=annotation.body["alias"] or original,
                       category=annotation.body.get("category") or row["category"], annotationRevision=annotation.revision)
    return sorted(rows, key=lambda r: (r["at"], r["id"]), reverse=True)


def search(bank, data):
    if data.get('accountId'):
        from .checking import owned
        owned(bank, data['accountId'], allow_closed=True)
    from_date, to_date = data.get("fromDate"), data.get("toDate")
    try:
        for value in (from_date, to_date):
            if value:
                date.fromisoformat(value)
    except ValueError:
        require(False, "실제 존재하는 날짜를 입력해 주세요.")
    require(not from_date or not to_date or from_date <= to_date, "조회 시작일과 종료일을 확인해 주세요.")
    low, high = data.get("minAmount"), data.get("maxAmount")
    require(low is None or high is None or low <= high, "최소 금액과 최대 금액을 확인해 주세요.")
    version, offset = bank.account().version, data.get("offset", 0)
    require(not offset or data.get("version") == version, "조회 중 원장이 바뀌었습니다. 처음부터 다시 조회해 주세요.", 409)
    name = unicodedata.normalize("NFKC", data.get("name", "")).casefold()
    filtered = []
    for row in entries(bank):
        if data.get('accountId') and row['accountId'] != data['accountId']:
            continue
        day = datetime.fromisoformat(row["at"].replace("Z", "+00:00")).astimezone(SEOUL).date().isoformat()
        names = unicodedata.normalize("NFKC", row["name"]+" "+row["originalName"]).casefold()
        if (not from_date or day >= from_date) and (not to_date or day <= to_date) and (low is None or row["amount"] >= low) and (high is None or row["amount"] <= high) and name in names and data.get("kind", "all") in {"all", row["kind"]} and data.get("direction", "all") in {"all", row["direction"]}:
            filtered.append(row)
    return {"transactions": filtered[offset:offset+50], "total": len(filtered), "nextOffset": offset+50 if offset+50 < len(filtered) else None,
            "version": version, "asOf": stamp(), "debitTotal": sum(r["amount"] for r in filtered if r["direction"] == "debit"),
            "creditTotal": sum(r["amount"] for r in filtered if r["direction"] == "credit"), "dateBasis": "은행 기록 시각 · 한국 시간"}


def payees(bank):
    return [{"id": p.id, "name": p.name, 'revision':p.body.get('revision',1), **p.body} for p in sorted(bank.rows(Payee), key=lambda p: p.body["at"], reverse=True)]


def route(bank, path, data):
    if path.startswith("transaction-"):
        entry = next((row for row in entries(bank) if row["id"] == data["id"]), None)
        require(entry, "이 고객의 거래를 찾을 수 없습니다.", 404)
        key = entry["kind"]+":"+entry["sourceId"]
        annotation = bank.s.get(TransactionAnnotation, (bank.owner, key))
        if path == "transaction-details":
            return {**entry, "changes": annotation.body.get("changes", []) if annotation else []}
        require(data["revision"] == entry["annotationRevision"], "다른 화면에서 거래 표시를 변경했습니다. 다시 조회해 주세요.", 409)
        require(entry["kind"] == "card" or data["category"] is None, "소비 분류는 카드 거래에서만 변경할 수 있습니다.")
        before = {"alias": annotation.body["alias"], "category": annotation.body.get("category")} if annotation else {"alias": "", "category": None}
        after = {"alias": data["alias"], "category": data["category"]}
        changes = [*(annotation.body.get("changes", []) if annotation else []), {"at": stamp(), "before": before, "after": after}][-30:]
        if not annotation:
            annotation = TransactionAnnotation(owner=bank.owner, source_key=key, revision=0, body={})
            bank.s.add(annotation)
        annotation.revision += 1
        annotation.body = {**after, "changes": changes}
        bank.account().version += 1
        bank.s.flush()
        return {"saved": True, "revision": annotation.revision}
    if path == "ledger-search":
        return search(bank, data)
    if path in {'payee-create','payee-update'}:
        rows = bank.rows(Payee)
        previous=next((p for p in rows if p.id==data.get('id')),None)
        if path=='payee-update':
            require(previous,'이 고객의 저장한 받는 분을 찾을 수 없습니다.',404)
            require(previous.body.get('revision',1)==data['revision'],'받는 분 정보가 변경됐습니다. 다시 확인해 주세요.',409)
        else:require(len(rows) < 20, "받는 분 즐겨찾기는 20명까지 저장할 수 있습니다.")
        require(not any(p.name==data['name'] and p is not previous for p in rows),'이미 저장한 받는 분입니다.',409)
        require(bool(data['bankName'])==bool(data['accountNumber']),'은행명과 시연 계좌번호를 함께 입력해 주세요.')
        require(not data['accountNumber'] or re.fullmatch(r'[A-Za-z0-9 -]{3,40}',data['accountNumber']),'시연 계좌번호의 형식을 확인해 주세요.')
        body={'alias':data['alias'],'at':previous.body['at'] if previous else stamp(),'revision':previous.body.get('revision',1)+1 if previous else 1,
              **{k:data[k] for k in ('bankName','accountNumber','memo') if data.get(k)}}
        row=previous or Payee(id=uid(),owner=bank.owner,name=data['name'],body=body)
        row.name,row.body=data['name'],body
        if not previous:bank.s.add(row)
        else:bank.account().version+=1
        return {"id": row.id, "name": row.name, **row.body}
    row = bank.s.get(Payee, data["id"])
    require(row and row.owner == bank.owner, "받는 분을 찾을 수 없습니다.", 404)
    bank.s.delete(row)
    return {"deleted": True}
