"""Owner-scoped virtual account history and recipient favorites."""
from datetime import date, datetime
import unicodedata

from .domain import SEOUL, require, stamp, uid
from .models import CardPayment, Payee, SavingsEntry, TransactionAnnotation


def entries(bank):
    rows = [{"id": "transfer:" + t["id"], "sourceId": t["id"], "kind": "transfer", "direction": "debit",
             "name": t["recipient"], "amount": t["amount"], "at": t["at"], "status": t["status"], "category": "transfer"} for t in bank.transfers()]
    for payment in bank.rows(CardPayment):
        b = payment.body
        rows.append({"id": "card:" + payment.id, "sourceId": payment.id, "kind": "card", "direction": "debit", "name": b["merchant"],
                     "amount": payment.amount, "at": b["at"], "status": "승인 완료 · 이후 취소" if b["status"] == "취소 완료" else b["status"], "category": b["category"]})
        if b["status"] == "취소 완료":
            rows.append({"id": "card-cancel:" + payment.id, "sourceId": payment.id, "kind": "card", "direction": "credit", "name": b["merchant"],
                         "amount": payment.amount, "at": b["cancelledAt"], "status": "취소 금액 복구", "category": b["category"]})
    rows += [{"id": "savings:"+row.id, "sourceId": row.body["depositId"], "kind": "savings", "direction": row.body["direction"],
              "name": row.body["name"], "amount": row.amount, "at": row.body["at"], "status": row.body["status"],
              "category": "savings", "mockDate": row.body["mockDate"], "interest": row.body["interest"]} for row in bank.rows(SavingsEntry)]
    annotations = {row.source_key: row for row in bank.rows(TransactionAnnotation)}
    for row in rows:
        annotation = annotations.get(row["kind"]+":"+row["sourceId"])
        original = row["name"]
        row.update(originalName=original, originalCategory=row["category"], alias="", annotationRevision=0)
        if annotation:
            row.update(alias=annotation.body["alias"], name=annotation.body["alias"] or original,
                       category=annotation.body.get("category") or row["category"], annotationRevision=annotation.revision)
    return sorted(rows, key=lambda r: (r["at"], r["id"]), reverse=True)


def search(bank, data):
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
        day = datetime.fromisoformat(row["at"].replace("Z", "+00:00")).astimezone(SEOUL).date().isoformat()
        names = unicodedata.normalize("NFKC", row["name"]+" "+row["originalName"]).casefold()
        if (not from_date or day >= from_date) and (not to_date or day <= to_date) and (low is None or row["amount"] >= low) and (high is None or row["amount"] <= high) and name in names and data.get("kind", "all") in {"all", row["kind"]} and data.get("direction", "all") in {"all", row["direction"]}:
            filtered.append(row)
    return {"transactions": filtered[offset:offset+50], "total": len(filtered), "nextOffset": offset+50 if offset+50 < len(filtered) else None,
            "version": version, "asOf": stamp(), "debitTotal": sum(r["amount"] for r in filtered if r["direction"] == "debit"),
            "creditTotal": sum(r["amount"] for r in filtered if r["direction"] == "credit"), "dateBasis": "은행 기록 시각 · 한국 시간"}


def payees(bank):
    return [{"id": p.id, "name": p.name, **p.body} for p in sorted(bank.rows(Payee), key=lambda p: p.body["at"], reverse=True)]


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
    if path == "payee-create":
        rows = bank.rows(Payee)
        require(len(rows) < 20, "받는 분 즐겨찾기는 20명까지 저장할 수 있습니다.")
        require(not any(p.name == data["name"] for p in rows), "이미 저장한 받는 분입니다.", 409)
        row = Payee(id=uid(), owner=bank.owner, name=data["name"], body={"alias": data["alias"], "at": stamp()})
        bank.s.add(row)
        return {"id": row.id, "name": row.name, **row.body}
    row = bank.s.get(Payee, data["id"])
    require(row and row.owner == bank.owner, "받는 분을 찾을 수 없습니다.", 404)
    bank.s.delete(row)
    return {"deleted": True}
