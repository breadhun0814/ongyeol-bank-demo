"""Owned synthetic receivables and deposits; recording and matching require approval."""
from datetime import date, datetime
import base64
from email import policy
from email.errors import MessageError
from email.parser import BytesParser
import re

from pydantic import ValidationError

from .domain import SEOUL, require, stamp, uid, won
from .models import Deposit, Invoice, Settlement
from .schemas import BatchMatchInput


BATCH_CHAT_HELP = "예: 일괄 정산 D-101 INV-204=100000 INV-205=50000 / 계약서 두 건 대조"
ADVICE_CHAT = re.compile(r"송금 안내 정산\s+(D-[A-Z0-9]{1,32})", re.I | re.ASCII)
ADVICE_INVOICE = r"(?P<invoice>INV-[A-Z0-9][A-Z0-9-]{0,35})"
ADVICE_AMOUNT = r"(?P<amount>[1-9][0-9]{0,8}|[1-9][0-9]{0,2}(?:,[0-9]{3}){1,2})"
ADVICE_LINE = re.compile(rf"(?:청구서[ \t]+)?{ADVICE_INVOICE}[ \t]*[=:][ \t]*{ADVICE_AMOUNT}[ \t]*원?", re.ASCII)
ADVICE_CLAUSE = re.compile(rf"(?:청구서[ \t]+)?{ADVICE_INVOICE}에[ \t]+{ADVICE_AMOUNT}[ \t]*원", re.ASCII)
ADVICE_SENTENCE_END = re.compile(r"(?<=원)(?:을)?[ \t]+배분(?:해[ \t]*주세요|[ \t]*부탁드립니다)[.]?$")
ADVICE_REFERENCE = re.compile(rf"(?<![A-Za-z0-9-]){ADVICE_INVOICE}(?![A-Za-z0-9-])", re.ASCII)
ADVICE_WON = re.compile(rf"(?<![0-9,.+\-]){ADVICE_AMOUNT}[ \t]*원", re.ASCII)


def batch_chat_request(text):
    """Keep malformed batch commands out of single-invoice execution."""
    if not re.search(r"일괄\s*정산", text) or re.search(r"약관|규정|절차|방법|어떻게", text.partition("/")[0]):
        return False, None
    command, _, reason = text.partition("/")
    match = re.fullmatch(r"일괄\s*정산\s+(D-[A-Z0-9]+)((?:\s+INV-[A-Z0-9-]+=[1-9][0-9]{0,8}){2,10})\s*", command, re.I)
    if not match or len(reason.strip()) > 240:
        return True, None
    targets = [{"invoiceId": item.upper(), "amount": int(amount)}
               for item, amount in re.findall(r"(INV-[A-Z0-9-]+)=([0-9]+)", match[2], re.I)]
    try:
        data = BatchMatchInput(depositId=match[1].upper(), targets=targets, overrideReason=reason.strip())
    except ValidationError:
        return True, None
    return True, data.model_dump()


def checked_date(value):
    try:
        return date.fromisoformat(value)
    except ValueError:
        require(False, "올바른 날짜를 입력해 주세요.")


def parse_remittance_advice(text, deposit_amount):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if lines and lines[0] in {"송금 안내", "송금 안내:", "청구서별 배분", "청구서별 배분:"}:
        lines = lines[1:]
    sentence = ADVICE_SENTENCE_END.search(lines[0]) if len(lines) == 1 else None
    if sentence:
        lines = re.split(r"(?<=원)(?:과[ \t]+|,[ \t]*|[ \t]+및[ \t]+)", lines[0][:sentence.start()])
    require(2 <= len(lines) <= 10, "송금 안내에 청구서 번호와 배분액을 2~10건 입력해 주세요.")
    targets = []
    for line in lines:
        item = (ADVICE_CLAUSE if sentence else ADVICE_LINE).fullmatch(line)
        require(item, "청구서 번호와 원화 금액을 확인해 주세요. 예: INV-205: 100,000원")
        targets.append({"invoiceId": item["invoice"], "amount": int(item["amount"].replace(",", ""))})
    require(len({item["invoiceId"] for item in targets}) == len(targets), "송금 안내의 청구서 번호를 한 번씩 입력해 주세요.")
    require(sum(item["amount"] for item in targets) <= deposit_amount, "송금 안내의 배분 합계가 입금액을 초과합니다.")
    return targets


def advice_candidates(text):
    """Keep the existing response shape while sharing explicit-source validation."""
    from .advice_analysis import analyze
    result = analyze(text)
    return [{"invoiceId": row["invoiceId"], "amount": row["amount"]} for row in result["suggestions"]] if result["canApply"] else []


def check_mail_structure(message):
    """Do not choose text from incomplete or ambiguously declared MIME bodies."""
    error = "메일의 본문 구조나 형식이 모호합니다. 적용할 원문을 직접 복사해 주세요."
    for name in ("Content-Type", "Content-Transfer-Encoding", "Content-Disposition"):
        headers = message.get_all(name, [])
        require(len(headers) <= 1 and all(not getattr(value, "defects", ()) for value in headers), error)
    require(message.get_content_disposition() in {None, "inline", "attachment"}, error)
    if message.is_attachment():
        return
    require(not message.defects, error)
    encoding = message.get("Content-Transfer-Encoding")
    require(encoding is None or str(encoding).strip().lower() in
            {"7bit", "8bit", "binary", "base64", "quoted-printable"}, error)
    if message.get_content_maintype() == "multipart":
        for child in message.iter_parts():
            check_mail_structure(child)


def plain_mail_parts(message):
    if message.is_attachment():
        return
    if message.get_content_maintype() == "multipart" and message.get_content_subtype() != "related":
        for child in message.iter_parts():
            yield from plain_mail_parts(child)
        return
    part = message.get_body(preferencelist=("plain",))
    if part is not None and part.get_content_type() == "text/plain":
        yield part


def advice_mail_body(encoded):
    try:
        payload = base64.b64decode(encoded, validate=True)
        require(0 < len(payload) <= 24576 and b"\0" not in payload, "24KB 이하의 EML 파일을 선택해 주세요.")
        message = BytesParser(policy=policy.default).parsebytes(payload)
        require(message.keys() and not message.defects, "정상적인 EML 파일을 선택해 주세요.")
        check_mail_structure(message)
        parts = list(plain_mail_parts(message))
        require(parts, "일반 텍스트 본문이 있는 EML 파일을 선택해 주세요.")
        require(len(parts) == 1, "일반 텍스트 본문이 여러 개입니다. 적용할 원문을 직접 복사해 주세요.")
        part = parts[0]
        body = part.get_content().strip()
        require(not part.defects, "정상적인 EML 파일을 선택해 주세요.")
    except (ValueError, LookupError, MessageError, RecursionError):
        require(False, "메일 본문 인코딩을 읽을 수 없습니다.")
    require(0 < len(body) <= 1200 and "\ufffd" not in body and "\0" not in body,
            "메일의 일반 텍스트 본문을 1,200자 이하로 준비해 주세요.")
    return {"text": body}


def advice_basis(bank, deposit):
    from .reconciliation import name_key
    text = deposit.body.get("remittanceAdvice")
    require(text and not deposit.body.get("allocations"), "송금 안내가 있고 아직 배분하지 않은 입금을 선택해 주세요.", 409)
    reviewed_lines = deposit.body.get("reviewedAdviceLines")
    targets = parse_remittance_advice(reviewed_lines or text, deposit.amount)
    reference = deposit.body.get("invoice")
    require(not reference or any(target["invoiceId"] == reference for target in targets),
            "입금에 기록된 청구서 번호가 송금 안내와 다릅니다. 수동 대조로 확인해 주세요.", 409)
    payer = name_key(deposit.body.get("payer"))
    for target in targets:
        invoice = bank.s.get(Invoice, (bank.owner, target["invoiceId"]))
        require(invoice and payer and name_key(invoice.body.get("customer")) == payer,
                "송금 안내의 청구서 또는 거래처와 입금자명이 일치하지 않습니다. 수동 대조로 확인해 주세요.", 409)
    basis = {"depositId": deposit.id, "text": text, "targets": targets, "payer": deposit.body["payer"]}
    if reviewed_lines:
        basis["reviewedAdviceLines"] = reviewed_lines
    if deposit.body.get("adviceReview"):
        basis["adviceReview"] = deposit.body["adviceReview"]
    return basis


def advice_preview(bank, deposit_id):
    deposit, = selected(bank, [deposit_id])
    basis = advice_basis(bank, deposit)
    return batch_preview(bank, {"depositId": deposit_id, "targets": basis["targets"], "overrideReason": ""}, advice=basis)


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


def available(deposit):
    if "allocations" not in deposit.body:
        return 0 if deposit.body.get("matched") else deposit.amount
    return deposit.amount - sum(item["amount"] for item in deposit.body["allocations"])


def with_allocations(deposit, allocations):
    body = {k: v for k, v in deposit.body.items() if k not in {"matched", "settlementId"}}
    body["allocations"] = allocations
    if allocations and sum(item["amount"] for item in allocations) == deposit.amount:
        body.update(matched=allocations[-1]["invoiceId"], settlementId=allocations[-1]["settlementId"])
    return body


def match_details(bank, data, *, advice=None):
    deposits = selected(bank, data["ids"])
    invoice = invoice_for(bank, data, deposits)
    exceptions = [d.id for d in deposits if d.body.get("invoice") != invoice.id]
    reason = data.get("overrideReason", "").strip()
    require(not exceptions or advice or (data.get("invoiceId") and reason), "청구서 번호가 누락되거나 다릅니다. 대상 청구서와 수동 대조 사유를 입력해 주세요.")
    amounts = data.get("amounts", {})
    require(set(amounts).issubset(data["ids"]), "선택한 입금의 배분 금액만 입력할 수 있습니다.")
    allocations = [{"id": d.id, "amount": amounts.get(d.id, available(d)), "available": available(d)} for d in deposits]
    require(all(0 < item["amount"] <= item["available"] for item in allocations), "배분 금액은 입금의 미배분 잔액 이하여야 합니다.")
    total = sum(item["amount"] for item in allocations)
    require(0 < total <= invoice.amount - invoice.paid, "선택한 입금 합계가 미수금을 초과합니다. 배분 금액을 지정해 주세요.")
    return {"ids": [d.id for d in deposits], "invoiceId": invoice.id,
        "customer": invoice.body["customer"], "total": total, "paid": invoice.paid,
        "remaining": invoice.amount-invoice.paid-total, "due": invoice.body["due"], "version": bank.org().version,
        "overrideReason": reason, "exceptionIds": exceptions, "allocations": allocations,
        "referenceEvidence": [{"id": d.id, "invoice": d.body.get("invoice", ""), "payer": d.body.get("payer", "")} for d in deposits]}


def match_preview(bank, data, rule_basis=None):
    details = match_details(bank, data)
    if rule_basis:
        details["ruleBasis"] = rule_basis
    return bank.preview("match-preview", details)


def batch_preview(bank, data, *, advice=None):
    deposit_id = data["depositId"]
    targets = data["targets"]
    require(len({item["invoiceId"] for item in targets}) == len(targets), "청구서는 한 번씩 선택해 주세요.")
    deposit, = selected(bank, [deposit_id])
    opening = remaining = available(deposit)
    matches = []
    for target in targets:
        require(target["amount"] <= remaining, "배분 합계가 입금의 미배분 잔액을 초과합니다.")
        match = match_details(bank, {"ids": [deposit_id], "amounts": {deposit_id: target["amount"]},
                                     "invoiceId": target["invoiceId"], "overrideReason": data["overrideReason"]}, advice=advice)
        match["allocations"][0]["available"] = remaining
        match["version"] += len(matches)
        matches.append(match)
        remaining -= target["amount"]
    return bank.preview("batch-match-preview", {
        "depositId": deposit_id, "matches": matches, "total": opening - remaining, "carryover": remaining,
        **({"adviceBasis": advice} if advice else {}),
    })


def batch_confirm(bank, data):
    batch = {"batchId": uid(), "batchCarryover": data["carryover"]}
    if "adviceBasis" in data:
        deposit, = selected(bank, [data["depositId"]])
        require(advice_basis(bank, deposit) == data["adviceBasis"], "송금 안내가 바뀌었습니다. 다시 미리보기를 생성해 주세요.", 409)
        batch["adviceBasis"] = data["adviceBasis"]
    confirmed = [match_confirm(bank, match, batch) for match in data["matches"]]
    if data.get("fromChat"):
        bank.message("가상 일괄 정산을 확정했습니다. 최종 이월액 " + won(data["carryover"]) + "입니다.")
    return {"batchId": batch["batchId"], "settlements": confirmed, "total": data["total"], "carryover": data["carryover"]}


def match_confirm(bank, data, batch=None):
    deposits = selected(bank, data["ids"])
    # 0.4 previews had no invoiceId and always targeted the initial INV-204.
    invoice = invoice_for(bank, {**data, "invoiceId": data.get("invoiceId") or "INV-204"}, deposits)
    allocations = data.get("allocations") or [{"id": d.id, "amount": d.amount, "available": d.amount} for d in deposits]
    require(bank.org().version == data["version"] and invoice.paid == data["paid"] and
            all(item["id"] == d.id and 0 < item["amount"] <= available(d) == item["available"] for d, item in zip(deposits, allocations, strict=True)) and
            sum(item["amount"] for item in allocations) == data["total"] and data["total"] <= invoice.amount-invoice.paid,
            "정산 상태가 바뀌었습니다. 다시 미리보기를 생성해 주세요.", 409)
    exceptions = [d.id for d in deposits if d.body.get("invoice") != invoice.id]
    advice = (batch or {}).get("adviceBasis")
    require(not exceptions or (set(exceptions) == set(data.get("exceptionIds", [])) and (advice or data.get("overrideReason"))), "수동 대조 내용을 다시 확인해 주세요.", 409)
    if "referenceEvidence" in data:
        current = [{"id": d.id, "invoice": d.body.get("invoice", ""), "payer": d.body.get("payer", "")} for d in deposits]
        require(current == data["referenceEvidence"], "입금 근거가 바뀌었습니다. 다시 확인해 주세요.", 409)
    if "ruleBasis" in data:
        from .reconciliation import payer_guide
        basis = data["ruleBasis"]
        if basis["mode"] == "payer-carryover":
            require(payer_guide(bank) == basis["document"], "정산 근거 문서가 바뀌었습니다. 다시 미리보기를 생성해 주세요.", 409)
            require(invoice.body["customer"] == data["customer"], "청구서 거래처가 바뀌었습니다. 다시 미리보기를 생성해 주세요.", 409)
    included = [{"id": item["id"], "amount": item["amount"]} for item in allocations]
    carryover = [{"id": item["id"], "amount": item["available"]-item["amount"]} for item in allocations if item["amount"] < item["available"]]
    excluded = [{"id": d.id, "amount": d.amount, "reason": "이미 확정된 입금" if d.body.get("matched") else "이번 정산에서 선택되지 않음"} for d in bank.rows(Deposit) if d.id not in data["ids"]]
    identifier = uid()
    invoice.paid += data["total"]
    for deposit, item in zip(deposits, allocations, strict=True):
        allocation = {"invoiceId": invoice.id, "settlementId": identifier, "amount": item["amount"]}
        deposit.body = with_allocations(deposit, [*deposit.body.get("allocations", []), allocation])
    bank.org().version += 1
    bank.s.add(Settlement(id=identifier, owner=bank.owner, total=data["total"], body={
        "at": stamp(), "invoiceId": invoice.id, "customer": invoice.body["customer"], "invoiceAmount": invoice.amount,
        "previousDue": invoice.amount-data["paid"], "remaining": invoice.amount-invoice.paid,
        "due": invoice.body["due"], "included": included, "excluded": excluded, "carryover": carryover,
        "overrideReason": data.get("overrideReason", ""), "referenceEvidence": data.get("referenceEvidence", []), "by": bank.user.id,
        **({"ruleBasis": data["ruleBasis"]} if "ruleBasis" in data else {}), **(batch or {})}))
    if data.get("fromChat"):
        bank.message("정산을 확정했습니다. 확정 기록에서 보고서를 열 수 있습니다.")
    return {**data, "settlementId": identifier}


def route(bank, path, data):
    if path == "invoice-preview":
        checked_date(data["due"])
        require(not bank.s.get(Invoice, (bank.owner, data["invoiceId"])), "이미 등록한 청구서 번호입니다.", 409)
    else:
        require(checked_date(data["receivedDate"]) <= datetime.now(SEOUL).date(), "입금일은 오늘까지 입력할 수 있습니다.")
        source = data.get("remittanceAdvice", "").strip()
        reviewed_lines = data.get("reviewedAdviceLines", "").strip()
        require(not reviewed_lines or source, "검토한 배분 항목과 함께 송금 안내 원문을 입력해 주세요.")
        if source:
            data = {**data, "adviceTargets": parse_remittance_advice(reviewed_lines or source, data["amount"])}
        if reviewed_lines:
            data = {**data, "reviewedAdviceLines": reviewed_lines}
        if data.get("adviceSourceSHA256"):
            from .advice_analysis import bind_review
            require(source and reviewed_lines, "원문과 검토한 배분 항목을 함께 입력해 주세요.")
            try:
                data = {**data, "adviceReview": bind_review(source, data["adviceTargets"], data["adviceSourceSHA256"])}
            except ValueError as error:
                require(False, str(error))
    return bank.preview(path, {**data, "orgVersion": bank.org().version})


def confirm(bank, path, data):
    require(bank.org().version == data["orgVersion"], "기업 기록이 바뀌었습니다. 다시 미리보기를 생성해 주세요.", 409)
    if path == "invoice-confirm":
        require(not bank.s.get(Invoice, (bank.owner, data["invoiceId"])), "이미 등록한 청구서 번호입니다.", 409)
        row = Invoice(owner=bank.owner, id=data["invoiceId"], amount=data["amount"], paid=0,
                      body={"customer": data["customer"], "due": data["due"], "createdAt": stamp(), "by": bank.user.id})
    else:
        row = Deposit(owner=bank.owner, id="D-"+uid().replace("-", "")[:12].upper(), amount=data["amount"],
                      body={"payer": data["payer"], "invoice": data["invoice"], "receivedDate": data["receivedDate"], "createdAt": stamp(), "by": bank.user.id,
                            **{field: data[field] for field in ("remittanceAdvice", "reviewedAdviceLines")
                               if data.get(field) and data[field].strip()}})
        if data.get("adviceReview"):
            row.body = {**row.body, "adviceReview": data["adviceReview"]}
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
