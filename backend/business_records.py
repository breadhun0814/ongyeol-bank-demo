"""Owned synthetic receivables and deposits; recording and matching require approval."""
from datetime import date, datetime

from .domain import SEOUL, require, stamp, uid, won
from .models import Deposit, Invoice, Settlement


def checked_date(value):
    try:
        return date.fromisoformat(value)
    except ValueError:
        require(False, "올바른 날짜를 입력해 주세요.")


def invoice_for(bank, data, deposits):
    identifier = data.get("invoiceId")
    if not identifier:
        references = {d.body.get("invoice") for d in deposits}
        require(len(references) == 1 and next(iter(references)), "대상 청구서를 선택해 주세요.")
        identifier = next(iter(references))
    invoice = bank.s.get(Invoice, (bank.owner, identifier))
    require(invoice, "이 기업의 청구서를 찾을 수 없습니다.", 404)
    return invoice


def selected(bank, ids):
    require(len(ids) == len(set(ids)), "입금 항목을 중복 선택할 수 없습니다.")
    rows = [bank.s.get(Deposit, (bank.owner, identifier)) for identifier in ids]
    require(rows and all(d and not d.body.get("matched") for d in rows), "선택한 입금 중 정산할 수 없는 항목이 있습니다. 다시 선택해 주세요.", 409)
    return rows


def match_preview(bank, data):
    deposits = selected(bank, data["ids"])
    invoice = invoice_for(bank, data, deposits)
    exceptions = [d.id for d in deposits if d.body.get("invoice") != invoice.id]
    reason = data.get("overrideReason", "").strip()
    require(not exceptions or (data.get("invoiceId") and reason), "청구서 번호가 누락되거나 다릅니다. 대상 청구서와 수동 대조 사유를 입력해 주세요.")
    total = sum(d.amount for d in deposits)
    require(0 < total <= invoice.amount - invoice.paid, "선택한 입금 합계가 미수금을 초과합니다. 입금 건별 분할 배분은 지원하지 않습니다.")
    return bank.preview("match-preview", {"ids": [d.id for d in deposits], "invoiceId": invoice.id,
        "customer": invoice.body["customer"], "total": total, "paid": invoice.paid,
        "remaining": invoice.amount-invoice.paid-total, "due": invoice.body["due"], "version": bank.org().version,
        "overrideReason": reason, "exceptionIds": exceptions,
        "referenceEvidence": [{"id": d.id, "invoice": d.body.get("invoice", ""), "payer": d.body.get("payer", "")} for d in deposits]})


def match_confirm(bank, data):
    deposits = selected(bank, data["ids"])
    # 0.4 previews had no invoiceId and always targeted the initial INV-204.
    invoice = invoice_for(bank, {**data, "invoiceId": data.get("invoiceId") or "INV-204"}, deposits)
    require(bank.org().version == data["version"] and invoice.paid == data["paid"] and
            sum(d.amount for d in deposits) == data["total"] and data["total"] <= invoice.amount-invoice.paid,
            "정산 상태가 바뀌었습니다. 다시 미리보기를 생성해 주세요.", 409)
    exceptions = [d.id for d in deposits if d.body.get("invoice") != invoice.id]
    require(not exceptions or (set(exceptions) == set(data.get("exceptionIds", [])) and data.get("overrideReason")), "수동 대조 내용을 다시 확인해 주세요.", 409)
    if "referenceEvidence" in data:
        current = [{"id": d.id, "invoice": d.body.get("invoice", ""), "payer": d.body.get("payer", "")} for d in deposits]
        require(current == data["referenceEvidence"], "입금 근거가 바뀌었습니다. 다시 확인해 주세요.", 409)
    included = [{"id": d.id, "amount": d.amount} for d in deposits]
    excluded = [{"id": d.id, "amount": d.amount, "reason": "이미 확정된 입금" if d.body.get("matched") else "이번 정산에서 선택되지 않음"} for d in bank.rows(Deposit) if d.id not in data["ids"]]
    identifier = uid()
    invoice.paid += data["total"]
    for deposit in deposits:
        deposit.body = {**deposit.body, "matched": invoice.id, "settlementId": identifier}
    bank.org().version += 1
    bank.s.add(Settlement(id=identifier, owner=bank.owner, total=data["total"], body={
        "at": stamp(), "invoiceId": invoice.id, "customer": invoice.body["customer"], "invoiceAmount": invoice.amount,
        "previousDue": invoice.amount-data["paid"], "remaining": invoice.amount-invoice.paid,
        "due": invoice.body["due"], "included": included, "excluded": excluded,
        "overrideReason": data.get("overrideReason", ""), "referenceEvidence": data.get("referenceEvidence", []), "by": bank.user.id}))
    if data.get("fromChat"):
        bank.message("정산을 확정했습니다. 확정 기록에서 보고서를 열 수 있습니다.")
    return {**data, "settlementId": identifier}


def route(bank, path, data):
    if path == "invoice-preview":
        checked_date(data["due"])
        require(not bank.s.get(Invoice, (bank.owner, data["invoiceId"])), "이미 등록한 청구서 번호입니다.", 409)
    else:
        require(checked_date(data["receivedDate"]) <= datetime.now(SEOUL).date(), "입금일은 오늘까지 입력할 수 있습니다.")
    return bank.preview(path, {**data, "orgVersion": bank.org().version})


def confirm(bank, path, data):
    require(bank.org().version == data["orgVersion"], "기업 기록이 바뀌었습니다. 다시 미리보기를 생성해 주세요.", 409)
    if path == "invoice-confirm":
        require(not bank.s.get(Invoice, (bank.owner, data["invoiceId"])), "이미 등록한 청구서 번호입니다.", 409)
        row = Invoice(owner=bank.owner, id=data["invoiceId"], amount=data["amount"], paid=0,
                      body={"customer": data["customer"], "due": data["due"], "createdAt": stamp(), "by": bank.user.id})
    else:
        row = Deposit(owner=bank.owner, id="D-"+uid().replace("-", "")[:12].upper(), amount=data["amount"],
                      body={"payer": data["payer"], "invoice": data["invoice"], "receivedDate": data["receivedDate"], "createdAt": stamp(), "by": bank.user.id})
    bank.s.add(row)
    bank.org().version += 1
    return {"id": row.id, "amount": row.amount, **row.body}


def receivables(bank, invoice_id=None):
    invoices = bank.rows(Invoice)
    if invoice_id:
        invoices = [i for i in invoices if i.id == invoice_id]
        require(invoices, "이 기업의 청구서를 찾을 수 없습니다.", 404)
    items = [{"id": i.id, "customer": i.body["customer"], "amount": i.amount, "paid": i.paid, "remaining": i.amount-i.paid, "due": i.body["due"]} for i in invoices]
    return {"items": items, "remaining": sum(i["remaining"] for i in items), "at": stamp(), "version": bank.org().version}


def receivables_answer(bank, text):
    import re
    import unicodedata
    text = unicodedata.normalize("NFKC", text)
    identifiers = set(re.findall(r"(?<![A-Z0-9-])INV-[A-Z0-9-]+(?![A-Z0-9-])", text.upper()))
    invoices = bank.rows(Invoice)
    if identifiers and re.search("제외|빼고|말고", text):
        return {"text": "청구서 제외 조건을 임의로 계산하지 않습니다. 조회할 청구서 하나 또는 기업 전체 미수금을 지정해 주세요.", "scopeUnclear": True}
    if len(identifiers) > 1:
        return {"text": "한 번에 조회할 청구서 하나를 지정하거나 기업 전체 미수금을 요청해 주세요.", "scopeUnclear": True}
    if identifiers:
        invoices = [row for row in invoices if row.id in identifiers]
        if not invoices:
            return {"text": "현재 기업에서 조회할 수 있는 청구서 번호를 확인해 주세요.", "scopeUnclear": True}
    total = sum(row.amount-row.paid for row in invoices)
    label = invoices[0].id if identifiers else "합계"
    return {"text": "가상 기업 미수금 "+label+" "+won(total)+" · "+" / ".join(row.id+" · 입금 예정일 "+row.body["due"] for row in invoices),
            "evidence": bank.evidence([row.id for row in invoices], "로그인 기업 · 선택 청구서 미수금" if identifiers else "로그인 기업 · 전체 미수금")}


def report(bank, identifier):
    row = bank.s.get(Settlement, identifier)
    require(row and row.owner == bank.owner, "이 기업의 정산 기록을 찾을 수 없습니다.", 404)
    return {"id": row.id, "total": row.total, **row.body}
