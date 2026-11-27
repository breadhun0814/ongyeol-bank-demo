from concurrent.futures import ThreadPoolExecutor
import json
import threading
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.ai.provider import AIConfig, LocalAIError
from backend.ai.retrieval import PolicyRetriever, authorized_documents
from backend.ai.support_drafts import DraftSelection
from backend.ai.workflow import Answer, Intent, LocalAssistant, rules
from backend.db import transaction
from backend.models import Preview
from tests_helpers import login, ok, post


class FixtureProvider:
    """Scripted test fixture, never used as evidence of real model quality."""
    def __init__(self, config=None):
        self.config = config or AIConfig(mode="off", vector_threshold=0)
        self.calls = 0

    def status(self, refresh=False):
        return {"mode": "fixture", "ready": True, "embeddingReady": True, "chatModel": "test-fixture",
                "embeddingModel": "fixture-vectors", "embeddingDigest": "fixture", "localOnly": True}

    def structured(self, schema, instruction, payload):
        self.calls += 1
        data = json.loads(payload)
        if schema is Intent:
            return rules(data["text"], data.get("priorIntent", {}))
        if schema is DraftSelection:
            return DraftSelection(facts=[data["facts"][-1]["id"]])
        doc = data["documents"][0]
        return Answer(answer=doc["sentences"][0]["text"], sufficient=True, references=[{"documentId": doc["id"], "sentence": 1}])

    def embed(self, texts, query=False):
        # Identical vectors deliberately make permission filtering, not relevance, decisive.
        return [[1.0, 0.0, 0.0, 0.0] for _ in texts]


@pytest.fixture
def ai_bank(tmp_path):
    provider = FixtureProvider()
    with TestClient(create_app(str(tmp_path / "bank.sqlite"), ai_config=provider.config,
                               ai_provider=provider, ai_cache_dir=tmp_path / "ai", local_demo=True), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        yield client


def ask(client, token, text, parent=None, request_id=None, selected=None):
    return ok(client, token, "ai-chat", {"text": text, "requestId": request_id or str(uuid4()), "parentId": parent, "selected": selected})


def approve(client, token, run, approved=True):
    return ok(client, token, "ai-resume", {"workflowId": run["id"], "approved": approved})


def test_policy_revision_replaces_the_ai_cited_version(ai_bank, monkeypatch):
    token = login(ai_bank)
    admin = login(ai_bank, "admin")
    question = "이체 출금 수취 약관"
    provider = ai_bank.app.state.assistant.provider
    original = provider.structured

    def ambiguous_policy_intent(schema, instruction, payload):
        if schema is Intent and json.loads(payload)["text"] == question:
            return Intent(intent="clarify")
        return original(schema, instruction, payload)

    monkeypatch.setattr(provider, "structured", ambiguous_policy_intent)
    previous = ask(ai_bank, token, question)
    assert previous["status"] == "done" and "proposal" not in previous
    assert previous["answerMode"] == "명시적 약관 조회 · 서버 원문"
    assert any(step.get("corrected") and step["extracted"]["intent"] == "policy" for step in previous["ai"]["trace"])
    doc_id = previous["citations"][0]
    assert previous["policyDependency"]["ids"] == [doc_id]
    revision = {"id": doc_id, "text": "가상 이체에서 출금과 수취 확인은 별도로 표시합니다.",
                "reason": "가상 이체 문구 정비"}
    preview = ok(ai_bank, admin, "policy-publish-preview", revision)
    result = ok(ai_bank, admin, "policy-publish-confirm", {"id": preview["id"]})
    assert result["corrected"] == 1
    current = ask(ai_bank, token, question)
    assert current["citations"] == [result["documentId"]]
    assert current["quotes"][0]["quote"].rstrip(".") == revision["text"].rstrip(".")
    correction = next(message for message in ok(ai_bank, token, "state")["messages"]
                      if message.get("type") == "policy-correction")
    original = next(message for message in ok(ai_bank, token, "state")["messages"]
                    if message["id"] == correction["prior"])
    assert original["text"] == previous["text"]


def test_advice_chat_creates_a_batch_only_after_approval(ai_bank):
    token = login(ai_bank, "business")
    company = ok(ai_bank, token, "state")
    customer = company["invoices"][0]["customer"]
    invoice = ok(ai_bank, token, "invoice-preview", {
        "invoiceId": "INV-205", "customer": customer, "amount": 5000, "due": company["businessDate"],
    })
    ok(ai_bank, token, "invoice-confirm", {"id": invoice["id"]})
    preview = ok(ai_bank, token, "deposit-preview", {
        "payer": customer, "amount": 5000, "receivedDate": company["businessDate"],
        "remittanceAdvice": "INV-204=1000\nINV-205=2500",
    })
    deposit = ok(ai_bank, token, "deposit-confirm", {"id": preview["id"]})
    proposal = ask(ai_bank, token, "송금 안내 정산 " + deposit["id"])
    assert proposal["status"] == "awaiting"
    assert proposal["operation"] == "batch-match-confirm"
    assert proposal["proposal"]["carryover"] == 1500
    assert ok(ai_bank, token, "state")["settlements"] == []
    assert approve(ai_bank, token, proposal)["status"] == "done"
    assert len(ok(ai_bank, token, "state")["settlements"]) == 2


def test_ai_chat_opens_remittance_form_without_creating_draft(ai_bank):
    token = login(ai_bank)
    response = ask(ai_bank, token, "해외송금 초안 만들어줘")
    assert response["status"] == "done"
    assert response["remittanceForm"] is True and response["ai"]["mode"] == "rules"
    blocked = ask(ai_bank, token, "이정원에게 2만 원 해외송금 보내줘")
    assert blocked["status"] == "clarify" and "proposal" not in blocked
    assert ok(ai_bank, token, "state")["foreignExchange"]["drafts"] == []


def test_ai_transfer_search_reuses_owned_filters_without_duplicate_messages(ai_bank):
    token = login(ai_bank)
    for amount in (3500, 10000):
        preview = ok(ai_bank, token, "transfer-preview", {"recipient": "가상 수취인", "amount": amount})
        ok(ai_bank, token, "transfer-confirm", {"id": preview["id"]})
    original = ask(ai_bank, token, "이번 달 이체 내역")
    assert sorted(row["amount"] for row in original["items"]) == [3500, 10000]
    separate = ask(ai_bank, token, "이번 달 이체 내역 금액 4,000원 이하")
    assert [row["amount"] for row in separate["items"]] == [3500]
    receipt = ask(ai_bank, token, "그중 두 번째 이체확인증", parent=original["id"])
    assert receipt["transferId"] == original["items"][1]["id"]
    invalid = ask(ai_bank, token, "그중 9번째 이체확인증", parent=original["id"])
    assert invalid["status"] == "clarify" and "transferId" not in invalid
    ambiguous = ask(ai_bank, token, "첫 번째와 두 번째 이체확인증", parent=original["id"])
    assert ambiguous["status"] == "clarify" and "transferId" not in ambiguous
    followup = ask(ai_bank, token, "그중 금액 10,000원 미만", parent=original["id"])
    assert followup["filters"]["month"] == original["filters"]["month"]
    assert [row["amount"] for row in followup["items"]] == [3500]
    assert followup["evidence"]["ids"] == [followup["items"][0]["id"]]
    assert len([m for m in ok(ai_bank, token, "state")["messages"] if m.get("type") == "transfer-search"]) == 3


def test_staff_reply_draft_is_grounded_and_does_not_send(ai_bank):
    owner, staff, other = login(ai_bank), login(ai_bank, "staff"), login(ai_bank, "staff", "staff-2")
    preview = ok(ai_bank, owner, "transfer-preview", {"recipient": "합성 고객", "amount": 12500})
    sent = ok(ai_bank, owner, "transfer-confirm", {"id": preview["id"]})
    ticket = ok(ai_bank, owner, "ticket", {"subject": "이체 수취를 검토해 주세요", "transferId": sent["id"]})
    target = {"id": ticket["id"], "attachmentRevision": 0}
    before = ok(ai_bank, owner, "state")["messages"]
    assert post(ai_bank, owner, "ai-ticket-draft", target).status_code == 403
    assert post(ai_bank, other, "ai-ticket-draft", target).status_code == 404
    assert post(ai_bank, staff, "ai-ticket-draft", {**target, "attachmentRevision": 1}).status_code == 409
    draft = ok(ai_bank, staff, "ai-ticket-draft", target)
    assert draft["mode"] == "local" and "12,500원" in draft["draft"]
    assert "수취 확인 상태는 미확인" in draft["draft"]
    assert ok(ai_bank, owner, "state")["messages"] == before
    ok(ai_bank, staff, "reply", {**target, "reply": draft["draft"] + "\n담당자가 확인했습니다."})
    assert post(ai_bank, staff, "ai-ticket-draft", target).status_code == 409


def test_reply_draft_rechecks_assignment_after_local_inference(ai_bank):
    owner, staff, admin = login(ai_bank), login(ai_bank, "staff"), login(ai_bank, "admin")
    ticket = ok(ai_bank, owner, "ticket", {"subject": "재배정 중인 합성 문의"})
    started, proceed = threading.Event(), threading.Event()

    def delayed(schema, instruction, payload):
        started.set()
        assert proceed.wait(10)
        return DraftSelection(facts=[0])

    ai_bank.app.state.assistant.provider.structured = delayed
    with ThreadPoolExecutor() as pool:
        pending = pool.submit(post, ai_bank, staff, "ai-ticket-draft", {"id": ticket["id"]})
        try:
            assert started.wait(10)
            ok(ai_bank, admin, "assign-ticket", {"id": ticket["id"], "assignee": "staff-2"})
        finally:
            proceed.set()
        assert pending.result(timeout=10).status_code == 404


def test_ai_indexes_only_reviewed_shared_voice_for_current_ticket_assignee(ai_bank):
    from test_transcription import pcm_wav, wait_for_status

    owner, staff, admin = login(ai_bank), login(ai_bank, "staff"), login(ai_bank, "admin")
    ai_bank.app.state.transcription.transcribe = lambda content, duration: {
        "status": "완료", "engine": "test", "model": "test", "segments": [
            {"start": .1, "end": .3, "text": "대체 전 원문"},
            {"start": .5, "end": .8, "text": "비공개 구간"},
        ],
    }
    job = ok(ai_bank, owner, "stt-create", {"filename": "원본.wav", "content": pcm_wav()})
    wait_for_status(ai_bank, owner, job["id"], "완료")
    share = {"transcriptId": job["id"], "segments": [{"index": 0, "text": "고객이 승인한 전사"}], "reviewed": True}
    ticket = ok(ai_bank, owner, "ticket", {"subject": "합성 상담", "voiceShare": share})
    direct = ask(ai_bank, staff, "전사 근거 " + ticket["id"], request_id="voice-evidence-first")
    assert "고객이 승인한 전사" in direct["text"]
    search = ask(ai_bank, staff, "공유 전사 음성 구간 약관")
    doc = next(item for item in search["evidence"]["documents"] if item.get("ticketId") == ticket["id"])
    assert "고객이 승인한 전사" in doc["text"] and "대체 전 원문" not in doc["text"] and "비공개 구간" not in doc["text"]
    ok(ai_bank, admin, "assign-ticket", {"id": ticket["id"], "assignee": "staff-2"})
    assert ask(ai_bank, staff, "전사 근거 " + ticket["id"], request_id="voice-evidence-first")["restricted"]
    assert not ask(ai_bank, staff, "전사 근거 " + ticket["id"]).get("evidence")


def test_balance_scope_distinguishes_deposits_checking_and_total(ai_bank):
    token = login(ai_bank)
    preview = ok(ai_bank, token, "savings-open-preview", {"productId": "DEMO-FIXED-6", "amount": 1000000})
    deposit = ok(ai_bank, token, "savings-open-confirm", {"id": preview["id"]})
    for text in ("예금 잔액 알려줘", "전체 예금 잔액 알려줘"):
        result = ask(ai_bank, token, text)
        assert "1,000,000원" in result["text"] and "2,850,000원" not in result["text"]
        assert result["evidence"]["ids"] == [deposit["id"]]
    checking = ask(ai_bank, token, "전체 입출금 잔액 알려줘")
    assert "2,850,000원" in checking["text"] and "3,850,000원" not in checking["text"]
    total = ask(ai_bank, token, "전체 잔액 알려줘")
    assert "3,850,000원" in total["text"] and "예상 이자는 포함하지" in total["text"]
    ambiguous = ask(ai_bank, token, "예금 제외한 전체 잔액 알려줘")
    assert ambiguous["status"] == "clarify" and not ambiguous.get("evidence")


def test_deposit_certificate_request_does_not_issue_checking_certificate(ai_bank):
    token = login(ai_bank)
    result = ask(ai_bank, token, "예금 잔액증명서 발급해줘")
    assert result["status"] == "clarify" and not result.get("statement")
    assert "입출금계좌" in result["text"]


def test_explicit_deposit_certificate_uses_owned_server_snapshot(ai_bank):
    token = login(ai_bank)
    other = login(ai_bank, "personal", "personal-2")
    preview = ok(ai_bank, token, "savings-open-preview", {"productId": "DEMO-FIXED-6", "amount": 100000})
    deposit = ok(ai_bank, token, "savings-open-confirm", {"id": preview["id"]})
    request = "예금 증명서 " + deposit["id"]
    issued = ask(ai_bank, token, request)
    assert issued["statement"]["depositId"] == deposit["id"]
    assert issued["statement"]["kind"] == "term-deposit"
    assert issued["statement"]["principal"] == 100000
    assert not ask(ai_bank, other, request).get("statement")
    assert not ask(ai_bank, token, "예금 증명서").get("statement")
    assert ok(ai_bank, token, "chat", {"text": request})["statement"]["principal"] == 100000


def test_savings_product_chat_scopes_and_foreign_currency_are_separate(ai_bank):
    token, other = login(ai_bank), login(ai_bank, "personal", "personal-2")
    for product, amount in [("DEMO-FIXED-6", 100000), ("DEMO-MONTHLY-3", 200000)]:
        preview = ok(ai_bank, token, "savings-open-preview", {"productId": product, "amount": amount})
        row = ok(ai_bank, token, "savings-open-confirm", {"id": preview["id"]})
    query = ask(ai_bank, token, "정기 적금 원금 알려줘")
    assert query["ai"]["mode"] == "rules" and "200,000원" in query["text"]
    assert "100,000원" in ask(ai_bank, token, "예금 잔액 조회")["text"]
    assert "USD 1,250.00" in ask(ai_bank, token, "달러 잔액 조회")["text"]
    assert "USD 450.00" in ok(ai_bank, other, "chat", {"text": "USD 잔액 조회"})["text"]
    assert not ask(ai_bank, token, "예금 증명서 "+row["id"]).get("statement")
    assert not ask(ai_bank, other, "적금 증명서 "+row["id"]).get("statement")
    cert = ask(ai_bank, token, "적금 증명서 "+row["id"])
    assert cert["statement"]["contract"]["kind"] == "installment"
    assert cert["statement"]["principal"] == 200000


def test_batch_chat_requires_explicit_targets_and_checkpoint_approval(ai_bank):
    token = login(ai_bank, "business")
    p = ok(ai_bank, token, "invoice-preview", {"invoiceId": "INV-205", "customer": "합성 거래처", "amount": 100000, "due": "2026-12-31"})
    ok(ai_bank, token, "invoice-confirm", {"id": p["id"]})
    ambiguous = "D-101 INV-204 INV-205 일괄 정산 미리보기"
    assert ask(ai_bank, token, ambiguous)["status"] == "clarify"
    assert not ok(ai_bank, token, "chat", {"text": ambiguous}).get("proposal")
    request = "일괄 정산 D-101 INV-204=100000 INV-205=50000 / 합성 계약서 두 건 대조"
    result = ask(ai_bank, token, request)
    assert result["status"] == "awaiting" and result["operation"] == "batch-match-confirm"
    assert result["ai"]["mode"] == "rules"
    assert result["proposal"]["carryover"] == 150000
    assert ok(ai_bank, token, "state")["settlements"] == []
    confirm = {"workflowId": result["id"], "approved": True}
    approved = ok(ai_bank, token, "ai-resume", confirm)
    assert approved["status"] == "done" and "150,000원" in approved["text"]
    assert ok(ai_bank, token, "ai-resume", confirm) == approved
    assert len(ok(ai_bank, token, "state")["settlements"]) == 2
    legacy = ok(ai_bank, token, "chat", {"text": request})
    assert legacy["proposal"]["carryover"] == 0


def test_receivables_query_respects_explicit_invoice_and_owner(ai_bank):
    token = login(ai_bank, "business")
    p = ok(ai_bank, token, "invoice-preview", {"invoiceId": "INV-205", "customer": "별도 청구", "amount": 1000, "due": "2026-12-31"})
    ok(ai_bank, token, "invoice-confirm", {"id": p["id"]})
    result = ask(ai_bank, token, "INV-205 미수금 알려줘")
    assert "1,000원" in result["text"] and "750,000원" not in result["text"]
    assert result["evidence"]["ids"] == ["INV-205"]
    fullwidth = ask(ai_bank, token, "ＩＮＶ－２０５ 미수금 알려줘")
    assert fullwidth["evidence"]["ids"] == ["INV-205"] and "1,000원" in fullwidth["text"]
    excluded = ask(ai_bank, token, "INV-205 제외한 전체 미수금 알려줘")
    assert excluded["status"] == "clarify" and not excluded.get("evidence")
    result = ask(ai_bank, login(ai_bank, "business", "business-2"), "INV-205 미수금 알려줘")
    assert result["status"] == "clarify" and not result.get("evidence")
    assert ask(ai_bank, token, "INV-204 INV-205 미수금 알려줘")["status"] == "clarify"


def test_wrong_model_card_direction_is_overridden_and_negation_is_not_executed(tmp_path):
    class WrongDirection(FixtureProvider):
        def structured(self, schema, instruction, payload):
            if schema is Intent:
                return Intent(intent="card", locked=True)
            return super().structured(schema, instruction, payload)
    provider = WrongDirection()
    with TestClient(create_app(str(tmp_path/"bank.sqlite"), ai_config=provider.config, ai_provider=provider, ai_cache_dir=tmp_path/"ai", local_demo=True), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        token = login(client)
        p = ok(client, token, "card-preview")
        ok(client, token, "card-confirm", {"id": p["id"]})
        result = ask(client, token, "카드 잠금을 풀어줘")
        assert result["status"] == "awaiting" and result["proposal"]["locked"] is False
        approve(client, token, result)
        assert not ok(client, token, "state")["locked"]
        for text in ("카드 잠금하지 마", "카드 해제하지 말고 잠가줘", "카드 잠금 상태 알려줘"):
            result = ask(client, token, text)
            assert result["status"] == "clarify" and not result.get("proposal")
        assert not ok(client, token, "state")["locked"]


def test_explicit_read_requests_override_wrong_model_classification(tmp_path):
    class WrongRead(FixtureProvider):
        def structured(self, schema, instruction, payload):
            return Intent(intent="balance") if schema is Intent else super().structured(schema, instruction, payload)
    provider = WrongRead()
    with TestClient(create_app(str(tmp_path/"bank.sqlite"), ai_config=provider.config, ai_provider=provider, ai_cache_dir=tmp_path/"ai", local_demo=True), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        personal, business = login(client), login(client, "business")
        certificate = ask(client, personal, "예금 잔액증명서 발급해줘")
        assert certificate["status"] == "clarify" and not certificate.get("statement")
        receivable = ask(client, business, "INV-204 청구서 미수금 알려줘")
        assert "750,000원" in receivable["text"] and receivable["evidence"]["ids"] == ["INV-204"]


def test_explicit_recipient_change_cannot_reuse_wrong_previous_recipient(tmp_path):
    class WrongTransfer(FixtureProvider):
        def structured(self, schema, instruction, payload):
            return Intent(intent="transfer", recipient="최라온", amount=42000) if schema is Intent else super().structured(schema, instruction, payload)
    provider = WrongTransfer()
    with TestClient(create_app(str(tmp_path/"bank.sqlite"), ai_config=provider.config, ai_provider=provider, ai_cache_dir=tmp_path/"ai", local_demo=True), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        token = login(client)
        prior = ask(client, token, "최라온에게 42000원 보내줘")
        changed = ask(client, token, "금액은 그대로 두고 받는 사람을 김여울로 바꿔줘", parent=prior["id"])
        assert changed["status"] == "awaiting" and changed["proposal"]["recipient"] == "김여울" and changed["proposal"]["amount"] == 42000
        same = ask(client, token, "받는 분은 유지하고 금액만 9000원으로 바꿔줘", parent=changed["id"])
        assert same["proposal"]["recipient"] == "김여울" and same["proposal"]["amount"] == 9000
        missing = ask(client, token, "받는 분을 변경해줘", parent=prior["id"])
        assert missing["status"] == "clarify" and not missing.get("proposal")
        assert ask(client, token, "최라온에게 100원 보내고 최라온에게 한 번 더 보내줘")["status"] == "clarify"
        assert ask(client, token, "홍길동에게 100원 보내지 마 약관")["status"] == "clarify"
        assert ok(client, token, "state")["balance"] == 3850000


def test_out_of_range_literal_transfer_and_followup_clarify_without_failed_graph(ai_bank):
    token = login(ai_bank)
    prior = ask(ai_bank, token, "홍길동에게 100원 보내줘")
    for text, parent in [("홍길동에게 100000001원 보내줘", None), ("금액만 100000001원으로 바꿔줘", prior["id"])]:
        result = ask(ai_bank, token, text, parent=parent)
        assert result["status"] == "clarify" and not result.get("proposal")


@pytest.mark.parametrize("role,text", [
    ("personal", "홍길동에게 100원 보내지 마"),
    ("personal", "잔액이 충분하면 홍길동에게 100원 보내줘"),
    ("personal", "홍길동에게 100원 이체하면 얼마 남아"),
    ("business", "D-101 빼고 D-102 정산 미리보기"),
])
def test_negative_conditional_and_exclusion_requests_do_not_create_financial_preview(ai_bank, role, text):
    token = login(ai_bank, role)
    result = ask(ai_bank, token, text)
    assert result["status"] == "clarify" and not result.get("proposal")
    fallback = ok(ai_bank, token, "chat", {"text": text})
    assert not fallback.get("proposal")
    state = ok(ai_bank, token, "state")
    if role == "personal":
        assert state["balance"] == 3850000 and not state["transfers"]
    else:
        assert all(invoice["paid"] == 0 for invoice in state["invoices"])


def test_scope_guard_keeps_recipient_name_and_read_only_policy_question(ai_bank):
    token = login(ai_bank)
    result = ask(ai_bank, token, "김경우에게 100원 보내줘")
    assert result["status"] == "awaiting" and result["proposal"]["recipient"] == "김경우"
    policy = ask(ai_bank, token, "예약 이체의 잔액이 부족하면 어떻게 되는지 약관 알려줘")
    assert not policy.get("proposal") and "evidence" in policy
    assert ok(ai_bank, token, "state")["balance"] == 3850000


@pytest.mark.parametrize("text", ["내일 홍길동에게 5만원 보내줘", "매달 홍길동에게 5만원 이체해줘", "3일 후 홍길동에게 100원 보내줘"])
def test_temporal_request_is_never_immediate_transfer(ai_bank, text):
    token = login(ai_bank)
    result = ask(ai_bank, token, text)
    assert result["status"] == "clarify" and not result.get("proposal")
    fallback = ok(ai_bank, token, "chat", {"text": text})
    assert not fallback.get("proposal") and "즉시 이체로 실행하지" in fallback["text"]
    assert ok(ai_bank, token, "state")["balance"] == 3850000


@pytest.mark.parametrize("amount", ["1.5만원", "0.5만원", "5만5천원", "1억2천만원", "1e5원", "1/2만원", "−100원", "마이너스 100원", "10 500원", "육만원", "0원", "5만원의 절반", "5만원의 10%", "5만원을 두 배", "$500원", "500엔", "500EUR"])
def test_unsupported_number_forms_never_become_a_fragment_or_previous_amount(ai_bank, amount):
    token = login(ai_bank)
    prior = ask(ai_bank, token, "홍길동에게 1000원 보내줘")
    result = ask(ai_bank, token, "금액을 " + amount + "으로 바꿔줘", parent=prior["id"])
    assert result["status"] == "clarify" and not result.get("proposal")
    assert ok(ai_bank, token, "state")["balance"] == 3850000


def test_unspaced_spelled_or_mixed_foreign_units_cannot_fall_back_to_prior_amount(ai_bank):
    token = login(ai_bank)
    for text in ["홍길동에게육만원보내줘", "홍길동에게四万500원보내줘"]:
        prior = ask(ai_bank, token, "홍길동에게 1000원 보내줘")
        result = ask(ai_bank, token, text, parent=prior["id"])
        assert result["status"] == "clarify" and not result.get("proposal")
    assert ok(ai_bank, token, "state")["balance"] == 3850000


def test_approval_duplicate_requests_and_workflow_ownership(ai_bank):
    client = ai_bank
    a, b = login(client), login(client, username="personal-2")
    request_id = str(uuid4())
    run = ask(client, a, "홍길동에게 5만 원 보내줘", request_id=request_id)
    assert run["status"] == "awaiting"
    assert run["proposal"]["amount"] == 50000
    assert ok(client, a, "state")["balance"] == 3850000
    assert ask(client, a, "홍길동에게 5만 원 보내줘", request_id=request_id) == run
    assert post(client, a, "ai-chat", {"text": "다른 요청", "requestId": request_id}).status_code == 409
    assert ok(client, b, "ai-list")["workflows"] == []
    assert post(client, b, "ai-resume", {"workflowId": run["id"], "approved": True}).status_code == 404
    assert post(client, b, "ai-chat", {"text": "금액 변경", "requestId": str(uuid4()), "parentId": run["id"]}).status_code == 404
    assert post(client, a, "ai-resume", {"workflowId": run["id"], "approved": "yes"}).status_code == 422
    result = approve(client, a, run)
    assert result["status"] == "done"
    assert approve(client, a, run) == result
    assert len(ok(client, a, "state")["transfers"]) == 1
    assert ok(client, a, "state")["balance"] == 3800000


def test_followup_replaces_preview_and_cancel_does_not_write(ai_bank):
    token = login(ai_bank)
    old = ask(ai_bank, token, "홍길동에게 5만 원 보내줘")
    changed = ask(ai_bank, token, "금액을 3만 원으로 바꿔", parent=old["id"])
    assert changed["proposal"]["recipient"] == "홍길동"
    assert changed["proposal"]["amount"] == 30000
    assert post(ai_bank, token, "ai-resume", {"workflowId": old["id"], "approved": True}).status_code == 409
    assert post(ai_bank, token, "transfer-confirm", {"id": old["proposal"]["id"]}).status_code == 409
    assert approve(ai_bank, token, changed, False)["status"] == "cancelled"
    assert ok(ai_bank, token, "state")["balance"] == 3850000


@pytest.mark.parametrize("change", ["balance", "expiry"])
def test_stale_execution_retry_creates_new_approval_without_model_repeat(tmp_path, change):
    provider = FixtureProvider()
    with TestClient(create_app(str(tmp_path / "retry.sqlite"), ai_config=provider.config, ai_provider=provider, local_demo=True), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        token = login(client)
        run = ask(client, token, "홍길동에게 500원 보내줘")
        calls = provider.calls
        old_id = run["proposal"]["id"]
        if change == "balance":
            p = ok(client, token, "transfer-preview", {"recipient": "다른 이체", "amount": 100})
            ok(client, token, "transfer-confirm", {"id": p["id"]})
        else:
            with transaction(client.app.state.engine) as session:
                session.get(Preview, old_id).expires = 0
        failed = approve(client, token, run)
        assert failed["status"] == "failed" and failed["failureKind"] == "refresh-approval"
        refreshed = ok(client, token, "ai-retry", {"workflowId": run["id"]})
        assert refreshed["status"] == "awaiting" and refreshed["proposal"]["id"] != old_id
        assert refreshed["proposal"]["amount"] == 500
        assert provider.calls == calls
        assert post(client, token, "transfer-confirm", {"id": old_id}).status_code == 409
        before = ok(client, token, "state")["balance"]
        assert before == 3850000 - (100 if change == "balance" else 0)
        result = approve(client, token, refreshed)
        assert result["status"] == "done"
        assert approve(client, token, refreshed) == result
        assert ok(client, token, "state")["balance"] == before - 500


def test_checkpoint_restart_without_repeating_model(tmp_path):
    path, cache = str(tmp_path / "bank.sqlite"), tmp_path / "ai"
    provider = FixtureProvider()
    with TestClient(create_app(path, ai_config=provider.config, ai_provider=provider, ai_cache_dir=cache, local_demo=True), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        token = login(client)
        run = ask(client, token, "홍길동에게 500원 이체")
    class NoModel(FixtureProvider):
        def structured(self, *args):
            raise AssertionError("승인 재개 중 추출 모델을 다시 호출함")
    second = NoModel()
    with TestClient(create_app(path, ai_config=second.config, ai_provider=second, ai_cache_dir=cache, local_demo=True), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        restored = ok(client, token, "ai-list")["workflows"][0]
        assert restored["id"] == run["id"]
        result = approve(client, token, run)
        assert result["status"] == "done"
        assert ok(client, token, "state")["balance"] == 3849500


def test_retry_when_card_already_reached_requested_state_finishes_without_toggle(ai_bank):
    token = login(ai_bank)
    run = ask(ai_bank, token, "카드 잠금")
    p = ok(ai_bank, token, "card-preview")
    ok(ai_bank, token, "card-confirm", {"id": p["id"]})
    failed = approve(ai_bank, token, run)
    assert failed["failureKind"] == "refresh-approval"
    result = ok(ai_bank, token, "ai-retry", {"workflowId": run["id"]})
    assert result["status"] == "done" and "이미 요청한 상태" in result["text"]
    assert ok(ai_bank, token, "state")["locked"]


def test_retry_after_ledger_commit_does_not_execute_twice(tmp_path, monkeypatch):
    original = LocalAssistant.execute
    failed = [False]
    def crash_after_commit(self, state):
        result = original(self, state)
        if not failed[0]:
            failed[0] = True
            raise RuntimeError("fixture: process interruption after bank commit")
        return result
    monkeypatch.setattr(LocalAssistant, "execute", crash_after_commit)
    p = FixtureProvider()
    with TestClient(create_app(str(tmp_path / "bank.sqlite"), ai_config=p.config, ai_provider=p, ai_cache_dir=tmp_path / "ai", local_demo=True), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        token = login(client)
        run = ask(client, token, "홍길동에게 100원 이체")
        assert approve(client, token, run)["status"] == "failed"
        assert ok(client, token, "state")["balance"] == 3849900
        retried = ok(client, token, "ai-retry", {"workflowId": run["id"]})
        assert retried["status"] == "done"
        assert len(ok(client, token, "state")["transfers"]) == 1


def test_state_change_and_preview_expiry_block_approval(ai_bank):
    token = login(ai_bank)
    run = ask(ai_bank, token, "홍길동에게 100원 이체")
    with transaction(ai_bank.app.state.engine) as session:
        session.get(Preview, run["proposal"]["id"]).expires = 0
    assert approve(ai_bank, token, run)["status"] == "failed"
    assert ok(ai_bank, token, "state")["balance"] == 3850000


def test_vector_index_enforces_tenant_and_effective_date(tmp_path):
    p = FixtureProvider()
    r = PolicyRetriever(p, tmp_path / "qdrant")
    try:
        _, second = authorized_documents("business", "org-2")
        assert any(d["id"] == "ORG2-MEMO-v1" for d in r.search("은하서류", second, "hybrid")["matches"])
        _, first = authorized_documents("business", "org-1")
        assert all(d["id"] != "ORG2-MEMO-v1" for d in r.search("은하서류", first, "vector")["matches"])
        _, before = authorized_documents("personal", "customer-1", at="2025-12-31T14:59:59Z")
        _, after = authorized_documents("personal", "customer-1", at="2025-12-31T15:00:00Z")
        assert "TRANSFER-04-v1" in {d["id"] for d in before}
        assert "TRANSFER-04-v1" not in {d["id"] for d in after}
        r.search("이체", before, "vector")
        assert all(d["id"] != "TRANSFER-04-v1" for d in r.search("이체", after, "vector")["matches"])
    finally:
        r.close()


def test_scope_applies_to_llm_selected_documents_and_transactions(ai_bank):
    personal, business = login(ai_bank), login(ai_bank, "business")
    assert ask(ai_bank, business, "홍길동에게 100원 이체")["status"] == "clarify"
    assert ask(ai_bank, personal, "D-101 D-102 정산 미리보기")["status"] == "clarify"
    t = ok(ai_bank, personal, "transfer-preview", {"recipient": "본인", "amount": 100})
    entry = ok(ai_bank, personal, "transfer-confirm", {"id": t["id"]})
    second = login(ai_bank, username="personal-2")
    assert post(ai_bank, second, "ai-chat", {"text": "이체 약관", "requestId": str(uuid4()), "selected": entry["id"]}).status_code == 404


def test_card_and_business_settlement_use_explicit_approval(ai_bank):
    personal, business = login(ai_bank), login(ai_bank, "business")
    card = ask(ai_bank, personal, "카드 잠금")
    assert ok(ai_bank, personal, "state")["locked"] is False
    approve(ai_bank, personal, card)
    assert ok(ai_bank, personal, "state")["locked"] is True
    run = ask(ai_bank, business, "D-101 D-102 정산 미리보기")
    assert ok(ai_bank, business, "state")["invoices"][0]["paid"] == 0
    approve(ai_bank, business, run)
    assert ok(ai_bank, business, "state")["invoices"][0]["paid"] == 750000


@pytest.mark.parametrize("chat_api", ["chat", "ai-chat"])
def test_card_and_account_service_chat_is_grounded_and_requires_approval(ai_bank, chat_api):
    personal = login(ai_bank)
    other = login(ai_bank, username="personal-2")

    def query(text):
        return ask(ai_bank, personal, text) if chat_api == "ai-chat" else ok(ai_bank, personal, "chat", {"text": text})

    initial = ok(ai_bank, personal, "state")
    number = initial["card"]["demoCardNumber"]
    assert number[-4:] in query("내 카드번호 알려줘")["text"]
    assert number not in query("내 카드번호 알려줘")["text"]
    assert "이용 가능" in query("카드 상태 보여줘")["text"]
    assert "1,000,000원" in query("카드 한도 얼마야")["text"]
    assert "가상 카드 결제가 없습니다" in query("카드 결제 내역 조회")["text"]
    account_number = initial["card"]["sourceAccount"]["number"]
    assert account_number in query("카드 출금 계좌 확인")["text"]
    assert account_number in query("내 계좌번호 알려줘")["text"]
    assert "정확히" in query("없는 통장 계좌번호 알려줘")["text"]
    assert "다른 고객" in query("친구의 카드번호 알려줘")["text"]
    for text in ("카드 발급해줘", "온결 무브 체크와 온결 데일리 체크 발급해줘",
                 "온결 데일리 체크 발급하지 마", "승인 없이 온결 데일리 체크 발급해줘",
                 "돈이 들어오면 온결 데일리 체크 발급해줘"):
        assert not query(text).get("proposal"), text
    ready = query("온결 데일리 체크카드 발급해줘")
    assert ok(ai_bank, personal, "state")["card"]["demoCardNumber"] == number
    if chat_api == "ai-chat":
        assert ready["status"] == "awaiting"
        assert not post(ai_bank, other, "ai-resume", {"workflowId": ready["id"], "approved": True}).is_success
        approve(ai_bank, personal, ready, approved=False)
        assert ok(ai_bank, personal, "state")["card"]["demoCardNumber"] == number
        approve(ai_bank, personal, query("온결 데일리 체크 발급해줘"))
    else:
        assert ready["proposalOperation"] == "card-issue-confirm"
        assert post(ai_bank, other, "card-issue-confirm", {"id": ready["proposal"]["id"]}).status_code == 409
        ok(ai_bank, personal, "card-issue-confirm", {"id": ready["proposal"]["id"]})
    issued = ok(ai_bank, personal, "state")["card"]
    assert issued["demoCardNumber"] != number
    assert issued["benefits"]["product"]["id"] == "CHECK-DAILY"
    assert "따옴표" in query("입출금계좌 개설해줘")["text"]
    assert "정확히" in query("생활비 통장 계좌번호 확인")["text"]
    opening = query("입출금계좌 “생활비 통장” 개설해줘")
    assert len(ok(ai_bank, personal, "checking-list")["accounts"]) == 1
    if chat_api == "ai-chat":
        assert opening["operation"] == "checking-open-confirm"
        approve(ai_bank, personal, opening)
    else:
        assert opening["proposalOperation"] == "checking-open-confirm"
        ok(ai_bank, personal, "checking-open-confirm", {"id": opening["proposal"]["id"]})
    accounts = ok(ai_bank, personal, "checking-list")["accounts"]
    account = next(account for account in accounts if account["name"] == "생활비 통장")
    assert account["number"] in query("생활비 통장 계좌번호 확인")["text"]
    assert "이미 사용 중" in query("입출금계좌 “생활비 통장” 개설해줘")["text"]
    assert len(ok(ai_bank, other, "checking-list")["accounts"]) == 1


def test_missing_model_falls_back_with_an_explicit_label(tmp_path):
    class Offline(FixtureProvider):
        def structured(self, *args):
            raise LocalAIError("fixture: model absent")
        def status(self, refresh=False):
            return {**super().status(), "ready": False, "embeddingReady": False}
    p = Offline()
    with TestClient(create_app(str(tmp_path / "bank.sqlite"), ai_config=p.config, ai_provider=p, local_demo=True), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        token = login(client)
        result = ask(client, token, "예약 이체 실패 약관")
        assert result["ai"]["mode"] == "rules"
        assert result["ai"]["retrieval"]["method"] == "keyword"
        assert result["answerMode"] == "문서 원문 대체"
        assert result["ai"]["warning"]


@pytest.mark.parametrize("text,expected", [
    ("홍길동에게 12,000원 이체", "awaiting"),
    ("홍길동에게 -100원 이체", "clarify"),
    ("홍길동에게 0원 이체", "clarify"),
    ("홍길동에게 1,00원 이체", "clarify"),
    ("홍길동에게 5만 원 보내고 카드 잠금", "done"),
])
def test_literal_amounts_and_unsupported_multiple_actions(ai_bank, text, expected):
    token = login(ai_bank)
    assert ask(ai_bank, token, text)["status"] == expected
    assert ok(ai_bank, token, "state")["balance"] == 3850000


def test_slow_inference_does_not_hold_bank_transaction(tmp_path):
    entered, release = threading.Event(), threading.Event()
    class Slow(FixtureProvider):
        def structured(self, *args):
            entered.set()
            assert release.wait(10)
            return super().structured(*args)
    p = Slow()
    with TestClient(create_app(str(tmp_path / "bank.sqlite"), ai_config=p.config, ai_provider=p, local_demo=True), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        token = login(client)
        with ThreadPoolExecutor(max_workers=2) as pool:
            future = pool.submit(ask, client, token, "잔액 알려줘")
            assert entered.wait(5)
            try:
                state = pool.submit(ok, client, token, "state").result(timeout=2)
                assert state["balance"] == 3850000
            finally:
                release.set()
            assert future.result(timeout=5)["status"] == "done"


def make_ticket(client, personal):
    p = ok(client, personal, "transfer-preview", {"recipient": "합성", "amount": 100})
    t = ok(client, personal, "transfer-confirm", {"id": p["id"]})
    return ok(client, personal, "ticket", {"subject": "비공개민트증빙", "transferId": t["id"]})


def test_staff_rag_rechecks_assignment_after_indexing(ai_bank):
    personal, staff, staff2, admin = login(ai_bank), login(ai_bank, "staff"), login(ai_bank, "staff", "staff-2"), login(ai_bank, "admin")
    ticket = make_ticket(ai_bank, personal)
    doc_id = "TICKET-" + ticket["id"]
    first = ask(ai_bank, staff, "상담 전사 약관")
    assert doc_id in first["evidence"]["ids"]
    ok(ai_bank, admin, "assign-ticket", {"id": ticket["id"], "assignee": "staff-2"})
    assert doc_id not in ask(ai_bank, staff, "상담 전사 약관")["evidence"]["ids"]
    assert doc_id in ask(ai_bank, staff2, "상담 전사 약관")["evidence"]["ids"]


def test_reassigned_ticket_redacts_cached_response_list_and_history_without_erasing_audit(ai_bank):
    from sqlalchemy import select
    from backend.models import AIWorkflow, Message
    personal, staff, admin = login(ai_bank), login(ai_bank, "staff"), login(ai_bank, "admin")
    ticket = make_ticket(ai_bank, personal)
    request_id = str(uuid4())
    initial = ask(ai_bank, staff, "상담 전사 약관", request_id=request_id)
    assert "비공개민트증빙" in json.dumps(initial, ensure_ascii=False)
    ok(ai_bank, admin, "assign-ticket", {"id": ticket["id"], "assignee": "staff-2"})
    cached = ask(ai_bank, staff, "상담 전사 약관", request_id=request_id)
    assert cached["restricted"] and cached["evidence"]["documents"] == []
    assert "비공개민트증빙" not in json.dumps(cached, ensure_ascii=False)
    assert "비공개민트증빙" not in json.dumps(ok(ai_bank, staff, "ai-list"), ensure_ascii=False)
    assert "비공개민트증빙" not in json.dumps(ok(ai_bank, staff, "state")["messages"], ensure_ascii=False)
    with transaction(ai_bank.app.state.engine) as session:
        original = session.get(AIWorkflow, initial["id"])
        assert "비공개민트증빙" in json.dumps(original.body["response"], ensure_ascii=False)


def test_reassigned_ticket_redacts_trace_even_when_answer_had_no_cited_documents(tmp_path):
    class Insufficient(FixtureProvider):
        def structured(self, schema, instruction, payload):
            if schema is Answer:
                return Answer(answer="근거 부족", sufficient=False, references=[])
            return super().structured(schema, instruction, payload)
    p = Insufficient()
    with TestClient(create_app(str(tmp_path/"trace-scope.sqlite"), ai_config=p.config, ai_provider=p, local_demo=True), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        personal, staff, admin = login(client), login(client, "staff"), login(client, "admin")
        ticket = make_ticket(client, personal)
        result = ask(client, staff, "상담 전사 약관")
        assert result["evidence"]["documents"] == []
        assert "TICKET-"+ticket["id"] in json.dumps(result)
        ok(client, admin, "assign-ticket", {"id": ticket["id"], "assignee": "staff-2"})
        assert "TICKET-"+ticket["id"] not in json.dumps(ok(client, staff, "ai-list"))


def test_assignment_changed_during_generation_discards_stale_answer(tmp_path):
    from backend.models import Ticket
    class Revoking(FixtureProvider):
        callback = None
        def structured(self, schema, instruction, payload):
            result = super().structured(schema, instruction, payload)
            if schema is Answer and self.callback:
                self.callback()
            return result
    p = Revoking()
    with TestClient(create_app(str(tmp_path / "bank.sqlite"), ai_config=p.config, ai_provider=p, local_demo=True), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        personal, staff = login(client), login(client, "staff")
        ticket = make_ticket(client, personal)
        def revoke():
            with transaction(client.app.state.engine) as session:
                session.get(Ticket, ticket["id"]).assignee = "staff-2"
        p.callback = revoke
        result = ask(client, staff, "상담 전사 약관")
        assert result["status"] == "clarify"
        assert "비공개민트증빙" not in result["text"]
        assert result["evidence"]["documents"] == []
        assert all(not entry.get("documentIds") for entry in result["ai"]["trace"])


def test_invented_model_citation_uses_document_excerpt(tmp_path):
    class Inventing(FixtureProvider):
        def structured(self, schema, instruction, payload):
            if schema is Answer:
                return Answer(answer="합성 오류 문장", sufficient=True, references=[{"documentId": "OTHER-OWNER-SECRET", "sentence": 1}])
            return super().structured(schema, instruction, payload)
    p = Inventing()
    with TestClient(create_app(str(tmp_path / "bank.sqlite"), ai_config=p.config, ai_provider=p, local_demo=True), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        result = ask(client, login(client), "예약 이체 실패 약관")
        assert result["answerMode"] == "문서 원문 대체"
        assert "OTHER-OWNER-SECRET" not in json.dumps(result)
        assert result["text"] != "합성 오류 문장"


def test_valid_id_with_invented_sentence_is_not_accepted(tmp_path):
    class InventingQuote(FixtureProvider):
        def structured(self, schema, instruction, payload):
            if schema is Answer:
                doc = json.loads(payload)["documents"][0]
                return Answer(answer="허위 조건이 충족되었습니다.", sufficient=True,
                              references=[{"documentId": doc["id"], "sentence": 99}])
            return super().structured(schema, instruction, payload)
    p = InventingQuote()
    with TestClient(create_app(str(tmp_path / "bank.sqlite"), ai_config=p.config, ai_provider=p, local_demo=True), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        result = ask(client, login(client), "예약 이체 실패 약관")
        assert result["answerMode"] == "문서 원문 대체" and result["status"] == "clarify"
        assert "허위 조건이 충족" not in result["text"]


def test_model_insufficient_answer_has_no_claimed_evidence(tmp_path):
    class Insufficient(FixtureProvider):
        def structured(self, schema, instruction, payload):
            if schema is Answer:
                return Answer(answer="근거 부족", sufficient=False, references=[])
            return super().structured(schema, instruction, payload)
    p = Insufficient()
    with TestClient(create_app(str(tmp_path / "bank.sqlite"), ai_config=p.config, ai_provider=p, local_demo=True), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        result = ask(client, login(client), "카드의 지원하지 않는 외환 규정")
        assert result["status"] == "clarify" and result["answerMode"] == "근거 부족 · 추가 확인"
        assert result["evidence"]["documents"] == [] and result["evidence"]["ids"] == []


def test_evaluation_exposes_only_synthetic_summary(ai_bank):
    result = ok(ai_bank, login(ai_bank), "ai-evaluation")
    assert result["extraction"] == {"correct": 6, "total": 8}
    assert "workflows" not in result
    assert "rawModelPrediction" not in json.dumps(result)
    assert "현재 PC" in result["source"]


@pytest.mark.parametrize("url", ["https://api.example.com", "http://192.168.0.5:11434", "http://user:pass@localhost:11434", "http://localhost:11434/api"])
def test_paid_or_remote_endpoints_are_rejected(url):
    with pytest.raises(ValueError):
        AIConfig(base_url=url)
