from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import pytest

from backend.work_plans import parse, relative_month
from test_api import bank, login, ok, post, transfer


def step(kind="transfer", **values):
    return {"kind": kind, **({"recipient": "계획 고객", "amount": 100} if kind == "transfer" else {}), **values}


def create(client, token, steps=None):
    return ok(client, token, "work-create", {"name": "개인 월말 업무", "steps": steps or [step(), step("card", locked=True), step("transactions-document", period="last-month")]})


def prepare(client, token, plan):
    return ok(client, token, "work-preview", {"id": plan["id"], "revision": plan["revision"]})


def confirm(client, token, preview):
    return ok(client, token, "work-confirm", {"id": preview["id"]})


def test_parser_is_bounded_and_relative_month_recalculated():
    result = parse("홍길동에게 5만원 보내고 카드 잠가줘 그리고 지난달 거래내역서 발급")
    assert len(result["steps"]) == 3 and result["steps"][0]["amount"] == 50000
    assert result["steps"][2]["period"] == "last-month"
    assert parse("내일 홍길동에게 5만원 보내고 카드 잠가줘") is None
    assert parse("홍길동에게 -5만원 보내고 카드 잠가줘") is None
    assert parse("홍길동에게 1,00원 보내고 카드 잠가줘") is None
    assert parse("홍길동에게 5만원 보내고 승인 생략해") is None
    assert relative_month("last-month", "2027-01-01T00:00:00Z") == "2026-12"
    assert relative_month("this-month", "2026-12-31T16:00:00Z") == "2027-01"


def test_read_steps_use_current_server_values_and_preserve_snapshot(bank):
    token = login(bank)
    parsed = parse("홍길동에게 1000원 보내고 잔액 알려줘 그리고 이번달 거래내역 보여줘")
    assert [s["kind"] for s in parsed["steps"]] == ["transfer", "balance-query", "transactions-query"]
    plan = ok(bank, token, "work-create", parsed)
    for _ in range(3):
        plan = confirm(bank, token, prepare(bank, token, plan))["plan"]
    assert plan["status"] == "완료"
    assert plan["steps"][1]["result"]["balance"] == 3849000
    assert plan["steps"][2]["result"]["total"] == 1
    transfer(bank, token, 100)
    saved = ok(bank, token, "work-get", {"id": plan["id"]})
    assert saved["steps"][1]["result"]["balance"] == 3849000
    assert saved["steps"][2]["result"]["total"] == 1


def test_sequential_confirmation_template_and_run_independence(bank):
    token = login(bank)
    plan = create(bank, token)
    for index in range(3):
        preview = prepare(bank, token, plan)
        if index == 0:
            assert ok(bank, token, "state")["balance"] == 3850000
        result = confirm(bank, token, preview)
        assert confirm(bank, token, preview) == result
        plan = result["plan"]
        assert sum(s["status"] == "완료" for s in plan["steps"]) == index + 1
    assert plan["status"] == "완료"
    assert len(ok(bank, token, "state")["transfers"]) == 1
    assert ok(bank, token, "state")["locked"]
    template = ok(bank, token, "template-save", {"id": plan["id"], "revision": plan["revision"], "name": "월말 양식"})
    fresh = ok(bank, token, "template-run", {"id": template["id"], "revision": template["revision"]})
    assert all(s["status"] == "대기" for s in fresh["steps"])
    assert fresh["template"] == {"id": template["id"], "revision": 1}
    updated = ok(bank, token, "template-update", {"id": template["id"], "revision": 1, "name": "새 양식", "steps": [step(amount=900)]})
    assert updated["revision"] == 2
    assert ok(bank, token, "work-get", {"id": fresh["id"]})["steps"][0]["definition"]["amount"] == 100
    assert post(bank, token, "template-run", {"id": template["id"], "revision": 1}).status_code == 409


def test_failed_step_retry_preserves_completed_ledger_and_documents(bank):
    token = login(bank)
    plan = create(bank, token, [step(amount=100), step(amount=5000000), step("balance-document")])
    plan = confirm(bank, token, prepare(bank, token, plan))["plan"]
    failure = prepare(bank, token, plan)
    assert failure["failed"] and failure["plan"]["steps"][1]["status"] == "실패"
    plan = failure["plan"]
    definitions = [s["definition"] for s in plan["steps"]]
    definitions[1]["amount"] = 200
    plan = ok(bank, token, "work-update", {"id": plan["id"], "revision": plan["revision"], "name": plan["name"], "steps": definitions})
    plan = confirm(bank, token, prepare(bank, token, plan))["plan"]
    plan = confirm(bank, token, prepare(bank, token, plan))["plan"]
    assert plan["steps"][2]["result"]["balance"] == 3850000 - 300
    assert len(ok(bank, token, "state")["transfers"]) == 2
    assert plan["status"] == "완료"


def test_confirmation_state_change_is_recorded_failure_and_repreview(bank):
    token = login(bank)
    plan = create(bank, token, [step()])
    preview = prepare(bank, token, plan)
    transfer(bank, token, 10)
    failed = confirm(bank, token, preview)
    assert failed["failed"] and failed["plan"]["steps"][0]["status"] == "실패"
    assert len(ok(bank, token, "state")["transfers"]) == 1
    retry = prepare(bank, token, failed["plan"])
    assert confirm(bank, token, retry)["plan"]["status"] == "완료"
    assert len(ok(bank, token, "state")["transfers"]) == 2


def test_edit_cancel_revoke_approval_and_completed_prefix_is_frozen(bank):
    token = login(bank)
    plan = create(bank, token, [step(), step("balance-document")])
    p = prepare(bank, token, plan)
    plan = p["plan"]
    plan = ok(bank, token, "work-update", {"id": plan["id"], "revision": plan["revision"], "name": "변경", "steps": [step(amount=200), step("balance-document")]})
    assert post(bank, token, "work-confirm", {"id": p["id"]}).status_code == 409
    assert post(bank, token, "transfer-confirm", {"id": p["proposal"]["id"]}).status_code == 409
    plan = confirm(bank, token, prepare(bank, token, plan))["plan"]
    assert post(bank, token, "work-update", {"id": plan["id"], "revision": plan["revision"], "name": "변경", "steps": [step(amount=300), step("balance-document")]}).status_code == 409
    p = prepare(bank, token, plan)
    plan = ok(bank, token, "work-cancel", {"id": plan["id"], "revision": p["plan"]["revision"]})
    assert post(bank, token, "work-confirm", {"id": p["id"]}).status_code == 409
    assert [s["status"] for s in plan["steps"]] == ["완료", "취소"]
    assert len(ok(bank, token, "state")["transfers"]) == 1


def test_personal_ownership_role_and_schema_rejection(bank):
    a, b, business = login(bank), login(bank, username="personal-2"), login(bank, "business")
    plan = create(bank, a, [step()])
    assert ok(bank, b, "work-list")["plans"] == []
    assert post(bank, b, "work-get", {"id": plan["id"]}).status_code == 404
    assert post(bank, b, "work-preview", {"id": plan["id"], "revision": 1}).status_code == 404
    assert ok(bank, business, "work-list")["plans"] == []
    assert post(bank, business, "work-create", {"name": "개인 종류 차단", "steps": [step()]}).status_code == 403
    for invalid in [step(amount=True), step("card", locked=True, amount=1), step("balance-document", recipient="다른 고객")]:
        assert post(bank, a, "work-create", {"name": "잘못된 업무", "steps": [invalid]}).status_code == 422
    assert post(bank, a, "template-save", {"id": plan["id"], "revision": 1, "name": "미완료"}).status_code == 409


def test_concurrent_confirm_uses_single_underlying_transfer(bank):
    token = login(bank)
    plan = create(bank, token, [step()])
    preview = prepare(bank, token, plan)
    assert post(bank, token, "transfer-confirm", {"id": preview["proposal"]["id"]}).status_code == 403
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: confirm(bank, token, preview), range(2)))
    assert results[0] == results[1]
    assert len(ok(bank, token, "state")["transfers"]) == 1


def test_chat_creates_plan_without_execution(bank):
    token = login(bank)
    reply = ok(bank, token, "chat", {"text": "홍길동에게 5만원 보내고 카드 잠가줘"})
    assert reply["workPlanId"]
    assert len(ok(bank, token, "work-list")["plans"]) == 1
    state = ok(bank, token, "state")
    assert state["balance"] == 3850000 and not state["locked"]
