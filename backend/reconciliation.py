"""Rule recommendations never confirm deposits; corrections preserve the original report."""
import re

from sqlalchemy import select

from .domain import require, stamp, uid, won
from .models import Deposit, Invoice, ReconciliationRule, RuleChange, Settlement, SettlementCorrection


def rule_view(bank):
    stored = bank.s.get(ReconciliationRule, bank.owner)
    return {"revision": stored.revision if stored else 0, "enabled": bank.org().rule,
            "amountMode": stored.body["amountMode"] if stored else "exact", "requireInvoice": True}


def acceptable(mode, amount, outstanding):
    return 0 < amount <= outstanding and (mode == "partial" or amount == outstanding)


def recommendations(bank, definition=None):
    definition = definition or rule_view(bank)
    result = []
    for invoice in bank.rows(Invoice):
        deposits = [d for d in bank.rows(Deposit) if not d.body.get("matched") and d.body.get("invoice") == invoice.id]
        total = sum(d.amount for d in deposits)
        accepted = definition["enabled"] and acceptable(definition["amountMode"], total, invoice.amount - invoice.paid)
        if accepted:
            result.extend({"id": d.id, "invoiceId": invoice.id, "reason": "청구서 번호 일치 · 후보 합계 " + won(total) + " / 미수금 " + won(invoice.amount-invoice.paid)} for d in deposits)
    return result


def state(bank):
    history = list(bank.s.scalars(select(RuleChange).where(RuleChange.owner == bank.owner).order_by(RuleChange.sequence.desc()).limit(51)))
    return {"ruleDetails": rule_view(bank), "ruleRecommendations": recommendations(bank),
            "ruleHistory": [r.body for r in history[:50]], "olderRuleHistoryOmitted": len(history) > 50,
            "corrections": [{"id": c.id, "settlementId": c.settlement_id, "amount": c.amount, **c.body} for c in bank.rows(SettlementCorrection)]}


def test_cases(mode):
    # These are named synthetic fixtures, not alleged historical customer data.
    cases = [
        {"id": "SYN-EXACT", "label": "번호·합계 일치", "invoiceMatches": True, "amount": 750000, "outstanding": 750000, "alreadyMatched": False},
        {"id": "SYN-PARTIAL", "label": "부분 입금", "invoiceMatches": True, "amount": 300000, "outstanding": 750000, "alreadyMatched": False},
        {"id": "D-088", "label": "메일 번호 누락 · 기존 담당자는 계약서 대조 후 확정", "invoiceMatches": False, "amount": 750000, "outstanding": 750000, "alreadyMatched": False, "historicallyConfirmed": True},
        {"id": "SYN-OVER", "label": "미수금 초과", "invoiceMatches": True, "amount": 800000, "outstanding": 750000, "alreadyMatched": False},
        {"id": "SYN-DUP", "label": "이미 확정한 입금", "invoiceMatches": True, "amount": 750000, "outstanding": 750000, "alreadyMatched": True},
    ]
    return [{**c, "candidate": c["invoiceMatches"] and not c["alreadyMatched"] and acceptable(mode, c["amount"], c["outstanding"])} for c in cases]


def settlement(bank, identifier):
    row = bank.s.get(Settlement, identifier)
    require(row and row.owner == bank.owner, "정산 기록을 찾을 수 없습니다.", 404)
    require(not row.body.get("reversedBy"), "이미 정정한 정산입니다.", 409)
    return row


def route(bank, path, data):
    if path == "rule-test":
        text = data["text"]
        require("청구서 번호" in text and ("합계" in text or "부분 입금" in text) and not re.search("제외|빼고|또는|상관없이", text),
                "청구서 번호 일치를 유지하며 합계 일치 또는 부분 입금 허용 조건을 선택해 주세요.")
        mode = data.get("amountMode") or ("partial" if "부분 입금" in text else "exact")
        definition = {"amountMode": mode, "enabled": True, "requireInvoice": True}
        candidates = recommendations(bank, definition)
        previous = rule_view(bank)
        cases = test_cases(mode)
        old_cases = {c["id"]: c for c in test_cases(previous["amountMode"])}
        return bank.preview(path, {"definition": definition, "previous": previous, "orgVersion": bank.org().version, "text": text,
             "condition": "메일 청구서 번호와 입금 합계 일치" if mode == "exact" else "청구서 번호 일치 · 미수금 이하 부분 입금 허용",
             "candidate": " / ".join(f'{c["id"]} → {c["invoiceId"]}' for c in candidates) if candidates else "현재 조건에 맞는 미처리 입금 없음",
             "counterexample": "과거 합성 거래 D-088 · 메일 청구서 번호 누락 · 기존 담당자는 계약서와 대조하여 확정",
             "testCases": [{**c, "changed": c["candidate"] != old_cases[c["id"]]["candidate"]} for c in cases],
             "currentCandidates": candidates, "counterexamples": [c["id"] for c in cases if c.get("historicallyConfirmed") and not c["candidate"]]})
    if path == "rule-disable-preview":
        previous = rule_view(bank)
        require(previous["enabled"], "사용 중인 규칙이 없습니다.", 409)
        return bank.preview(path, {"previous": previous, "orgVersion": bank.org().version})
    row = settlement(bank, data["settlementId"])
    invoice = bank.s.get(Invoice, (bank.owner, row.body["invoiceId"]))
    require(invoice and invoice.paid >= row.total, "정산과 미수금 상태를 확인해 주세요.", 409)
    return bank.preview(path, {"settlementId": row.id, "amount": row.total, "invoiceId": invoice.id,
         "paid": invoice.paid, "beforeDue": invoice.amount-invoice.paid, "afterDue": invoice.amount-invoice.paid+row.total,
         "reason": data["reason"], "included": row.body["included"], "orgVersion": bank.org().version})


def confirm(bank, path, data):
    require(bank.org().version == data["orgVersion"], "기업 업무 상태가 바뀌었습니다. 시험·미리보기를 다시 생성해 주세요.", 409)
    if path in {"rule-approve", "rule-disable-confirm"}:
        previous = rule_view(bank)
        require(previous == data["previous"], "규칙이 변경되었습니다. 다시 시험해 주세요.", 409)
        stored = bank.s.get(ReconciliationRule, bank.owner)
        definition = data["definition"] if path == "rule-approve" else {**previous, "enabled": False}
        if not stored:
            stored = ReconciliationRule(owner=bank.owner, revision=0, body={})
            bank.s.add(stored)
        stored.revision += 1
        stored.body = {"amountMode": definition["amountMode"]}
        bank.org().rule = definition["enabled"]
        bank.org().version += 1
        after = rule_view(bank)
        bank.s.add(RuleChange(owner=bank.owner, body={"action": "규칙 승인" if path == "rule-approve" else "사용 중지",
                   "before": previous, "after": after, "at": stamp(), "by": bank.user.id,
                   "text": data.get("text"), "testCases": data.get("testCases", [])}))
        return {"approved": definition["enabled"], "rule": after}
    row = settlement(bank, data["settlementId"])
    invoice = bank.s.get(Invoice, (bank.owner, row.body["invoiceId"]))
    deposits = [bank.s.get(Deposit, (bank.owner, item["id"])) for item in data["included"]]
    require(invoice.paid == data["paid"] and invoice.paid >= row.total and all(d and d.body.get("matched") == invoice.id and d.body.get("settlementId", row.id) == row.id for d in deposits),
            "정산 입금이나 미수금이 바뀌었습니다. 다시 확인해 주세요.", 409)
    require(sum(d.amount for d in deposits) == row.total, "원본 정산 합계와 일치하지 않습니다.", 409)
    identifier = uid()
    invoice.paid -= row.total
    for deposit in deposits:
        deposit.body = {k: v for k, v in deposit.body.items() if k not in {"matched", "settlementId"}}
    row.body = {**row.body, "reversedBy": identifier}
    body = {"at": stamp(), "by": bank.user.id, "reason": data["reason"], "invoiceId": invoice.id,
            "previousDue": data["beforeDue"], "remaining": data["afterDue"], "included": data["included"]}
    bank.s.add(SettlementCorrection(id=identifier, owner=bank.owner, settlement_id=row.id, amount=row.total, body=body))
    bank.org().version += 1
    bank.message("정산 확정을 정정했습니다. 원본 보고서는 보존하며 현재 미수금은 " + won(data["afterDue"]) + "입니다.", correctionId=identifier)
    return {"id": identifier, "settlementId": row.id, "amount": row.total, **body}
