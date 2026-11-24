from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import event

from backend.db import transaction
from backend.models import Deposit
from test_api import bank, login, ok, post


def test_rule(client, token, mode="exact"):
    return ok(client, token, "rule-test", {"text": "청구서 번호와 입금 합계가 맞을 때만 후보로 올려줘", "amountMode": mode})


test_rule.__test__ = False


def settle(client, token, ids):
    preview = ok(client, token, "match-preview", {"ids": ids})
    ok(client, token, "match-confirm", {"id": preview["id"]})
    return ok(client, token, "state")["settlements"][0]


def test_rule_conditions_counterexamples_version_history_and_real_candidates(bank):
    token = login(bank, "business")
    initial = test_rule(bank, token)
    assert initial["counterexamples"] == ["D-088"]
    assert not next(c for c in initial["testCases"] if c["id"] == "SYN-PARTIAL")["candidate"]
    ok(bank, token, "rule-approve", {"id": initial["id"]})
    state = ok(bank, token, "state")
    assert state["ruleDetails"]["revision"] == 1 and state["rule"]
    assert {d["id"] for d in state["ruleRecommendations"]} == {"D-101", "D-102"}
    with transaction(bank.app.state.engine) as s:
        d = s.get(Deposit, ("org-1", "D-102"))
        d.body = {**d.body, "invoice": "OTHER"}
    assert ok(bank, token, "state")["ruleRecommendations"] == []
    partial = test_rule(bank, token, "partial")
    case = next(c for c in partial["testCases"] if c["id"] == "SYN-PARTIAL")
    assert case["candidate"] and case["changed"]
    ok(bank, token, "rule-approve", {"id": partial["id"]})
    state = ok(bank, token, "state")
    assert [d["id"] for d in state["ruleRecommendations"]] == ["D-101"]
    assert [h["after"]["revision"] for h in state["ruleHistory"]] == [2, 1]
    disable = ok(bank, token, "rule-disable-preview")
    ok(bank, token, "rule-disable-confirm", {"id": disable["id"]})
    assert not ok(bank, token, "state")["rule"]


def test_rule_approval_invalidates_other_previews_and_is_owned(bank):
    a, b = login(bank, "business"), login(bank, "business", "business-2")
    first, second = test_rule(bank, a), test_rule(bank, a, "partial")
    match = ok(bank, a, "match-preview", {"ids": ["D-101"]})
    assert post(bank, b, "rule-approve", {"id": first["id"]}).status_code == 409
    ok(bank, a, "rule-approve", {"id": first["id"]})
    assert post(bank, a, "rule-approve", {"id": second["id"]}).status_code == 409
    assert post(bank, a, "match-confirm", {"id": match["id"]}).status_code == 409
    assert ok(bank, b, "state")["ruleHistory"] == []


def test_settlement_correction_preserves_original_and_other_settlement(bank):
    token = login(bank, "business")
    first = settle(bank, token, ["D-101"])
    second = settle(bank, token, ["D-102"])
    preview = ok(bank, token, "settlement-correction-preview", {"settlementId": first["id"], "reason": "합성 대조 오선택 정정"})
    assert preview["beforeDue"] == 0 and preview["afterDue"] == 300000
    correction = ok(bank, token, "settlement-correction-confirm", {"id": preview["id"]})
    assert ok(bank, token, "settlement-correction-confirm", {"id": preview["id"]}) == correction
    state = ok(bank, token, "state")
    assert state["invoices"][0]["paid"] == 450000
    old = next(r for r in state["settlements"] if r["id"] == first["id"])
    assert old["remaining"] == first["remaining"] and old["reversedBy"] == correction["id"]
    assert next(r for r in state["settlements"] if r["id"] == second["id"])["remaining"] == 0
    assert not next(d for d in state["deposits"] if d["id"] == "D-101").get("matched")
    assert next(d for d in state["deposits"] if d["id"] == "D-102")["matched"]
    assert post(bank, token, "settlement-correction-preview", {"settlementId": first["id"], "reason": "중복"}).status_code == 409
    assert settle(bank, token, ["D-101"])["remaining"] == 0


def test_correction_ownership_stale_preview_and_concurrent_confirmation(bank):
    a, b = login(bank, "business"), login(bank, "business", "business-2")
    original = settle(bank, a, ["D-101"])
    assert post(bank, b, "settlement-correction-preview", {"settlementId": original["id"], "reason": "타기업"}).status_code == 404
    preview = ok(bank, a, "settlement-correction-preview", {"settlementId": original["id"], "reason": "정정"})
    rule = test_rule(bank, a)
    ok(bank, a, "rule-approve", {"id": rule["id"]})
    assert post(bank, a, "settlement-correction-confirm", {"id": preview["id"]}).status_code == 409
    preview = ok(bank, a, "settlement-correction-preview", {"settlementId": original["id"], "reason": "다시 확인"})
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: ok(bank, a, "settlement-correction-confirm", {"id": preview["id"]}), range(2)))
    assert results[0] == results[1]
    assert len(ok(bank, a, "state")["corrections"]) == 1
    assert ok(bank, b, "state")["corrections"] == []


def test_correction_ledger_and_idempotency_rollback_together(bank):
    token = login(bank, "business")
    original = settle(bank, token, ["D-101", "D-102"])
    preview = ok(bank, token, "settlement-correction-preview", {"settlementId": original["id"], "reason": "원장 롤백 검사"})
    engine = bank.app.state.engine
    def fail(connection, cursor, statement, parameters, context, many):
        if statement.startswith("INSERT INTO idempotency"):
            raise RuntimeError("합성 정정 저장 실패")
    event.listen(engine, "before_cursor_execute", fail)
    try:
        with pytest.raises(RuntimeError, match="합성 정정 저장 실패"):
            post(bank, token, "settlement-correction-confirm", {"id": preview["id"]})
    finally:
        event.remove(engine, "before_cursor_execute", fail)
    state = ok(bank, token, "state")
    assert state["invoices"][0]["paid"] == 750000 and state["corrections"] == []
    assert not state["settlements"][0].get("reversedBy")
