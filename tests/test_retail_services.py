from base64 import b64encode
from datetime import date, timedelta
from uuid import uuid4

from backend.domain import Banking, DomainError
from test_api import bank, login, ok, post


def confirm(client, token, operation, data):
    preview = ok(client, token, operation + "-preview", data)
    return ok(client, token, operation + "-confirm", {"id": preview["id"]})


def test_internal_transfer_uses_both_owned_ledgers_and_one_confirmation(bank):
    first = login(bank)
    second = login(bank, username="personal-2")
    other = confirm(bank, second, "checking-open", {"name": "입금 통장"})
    intent = {"accountNumber": other["number"], "amount": 1234, "memo": "보내는 고객의 메모"}
    ready = ok(bank, first, "internal-transfer-preview", intent)
    assert ready["recipient"].endswith("＊")
    assert "targetOwner" not in ready
    assert ok(bank, second, "checking-detail", {"id": other["id"]})["account"]["balance"] == 0
    assert post(bank, second, "internal-transfer-confirm", {"id": ready["id"]}).status_code == 409
    sent = ok(bank, first, "internal-transfer-confirm", {"id": ready["id"]})
    assert ok(bank, first, "internal-transfer-confirm", {"id": ready["id"]}) == sent
    assert ok(bank, first, "state")["balance"] == 3850000 - 1234
    assert sent["destinationNumber"] == other["number"]
    assert sent["memo"] == intent["memo"]
    ticket = ok(bank, first, "ticket", {"subject": "합성 이체 확인 문의", "transferId": sent["id"]})
    staff = login(bank, "staff")
    shared = next(t["transfer"] for t in ok(bank, staff, "state")["tickets"] if t["id"] == ticket["id"])
    assert shared["id"] == sent["id"] and "memo" not in shared
    ledger = ok(bank, second, "ledger-search", {"accountId": other["id"], "kind": "internal-transfer"})
    assert ledger["creditTotal"] == 1234 and len(ledger["transactions"]) == 1
    assert "memo" not in ledger["transactions"][0]
    receipt = ok(bank, second, "chat", {"text": "최근 내부 이체 입금 확인증 보여줘"})
    assert receipt["incomingReceiptId"] == ledger["transactions"][0]["id"]
    detail = ok(bank, second, "transaction-details", {"id": receipt["incomingReceiptId"]})
    assert detail["groupId"] == sent["id"] and detail["accountId"] == other["id"]
    assert post(bank, first, "transaction-details", {"id": receipt["incomingReceiptId"]}).status_code == 404
    assert not ok(bank, first, "chat", {"text": "최근 내부 이체 입금 확인증 보여줘"}).get("incomingReceiptId")
    assert post(bank, second, "receipt", {"id": sent["id"]}).status_code == 404
    assert post(bank, first, "internal-transfer-preview", {**intent, "accountNumber": "OG-DEMO-0000000000"}).status_code == 404
    stale = ok(bank, first, "internal-transfer-preview", intent)
    confirm(bank, first, "internal-transfer", intent)
    assert post(bank, first, "internal-transfer-confirm", {"id": stale["id"]}).status_code == 409


def test_internal_transfer_rolls_back_both_sides_if_receipt_side_fails(bank, monkeypatch):
    first = login(bank)
    second = login(bank, username="personal-2")
    receiver = ok(bank, second, "account-overview")
    pending = ok(bank, first, "internal-transfer-preview", {"accountNumber": receiver["demoAccountNumber"], "amount": 100})
    original = Banking.notify

    def notify(actor, owner, text):
        if owner != actor.owner:
            raise DomainError("합성 입금 처리 실패", 409)
        return original(actor, owner, text)

    with monkeypatch.context() as patch:
        patch.setattr(Banking, "notify", notify)
        assert post(bank, first, "internal-transfer-confirm", {"id": pending["id"]}).status_code == 409
    assert ok(bank, first, "state")["balance"] == 3850000
    assert ok(bank, second, "state")["balance"] == receiver["balance"]
    assert ok(bank, second, "ledger-search", {"kind": "internal-transfer"})["total"] == 0
    ok(bank, first, "internal-transfer-confirm", {"id": pending["id"]})
    assert ok(bank, second, "state")["balance"] == receiver["balance"] + 100


def test_chat_incoming_history_uses_mock_month_and_own_credits(bank):
    sender = login(bank)
    receiver = login(bank, username="personal-2")
    admin = login(bank, "admin")
    number = ok(bank, receiver, "account-overview")["demoAccountNumber"]
    sent = confirm(bank, sender, "internal-transfer", {"accountNumber": number, "amount": 1234})
    query = {"text": "이번 달 내부 이체 입금 내역 보여줘"}
    assert not ok(bank, sender, "chat", query)["incomingReceipts"]
    first = ok(bank, receiver, "chat", query)
    assert "1건 · 합계 1,234원" in first["text"]
    row = first["incomingReceipts"][0]
    assert ok(bank, receiver, "transaction-details", {"id": row["id"]})["groupId"] == sent["id"]
    today = date.fromisoformat(ok(bank, receiver, "state")["clockDate"])
    next_month = (today.replace(day=28) + timedelta(days=4)).replace(day=1)
    ok(bank, admin, "clock", {"days": (next_month - today).days})
    assert not ok(bank, receiver, "chat", query)["incomingReceipts"]
    last = ok(bank, receiver, "ai-chat", {"text": "지난달 내부 이체 입금 합계 알려줘", "requestId": str(uuid4())})
    assert last["incomingReceipts"] == [row]
    followup = ok(bank, receiver, "chat", {"text": "이번 달은?"})
    assert followup["incomingMonth"] != last["incomingMonth"]
    assert not followup["incomingReceipts"]


def test_chat_incoming_history_counts_credits_beyond_receipt_links(bank):
    sender = login(bank)
    receiver = login(bank, username="personal-2")
    number = ok(bank, receiver, "account-overview")["demoAccountNumber"]
    for amount in range(1, 7):
        confirm(bank, sender, "internal-transfer", {"accountNumber": number, "amount": amount})
    result = ok(bank, receiver, "chat", {"text": "이번 달 내부 이체 입금 합계 확인"})
    assert "6건 · 합계 21원" in result["text"]
    assert "최근 5건" in result["text"]
    assert len(result["incomingReceipts"]) == 5


def test_chat_outgoing_internal_history_excludes_simulated_external_transfers(bank):
    sender, receiver = login(bank), login(bank, username="personal-2")
    account = ok(bank, receiver, "account-overview")["demoAccountNumber"]
    sent = confirm(bank, sender, "internal-transfer", {"accountNumber": account, "amount": 321})
    confirm(bank, sender, "transfer", {"recipient": "합성 외부 고객", "amount": 100})
    query = {"text": "이번 달 내부 이체 출금 내역 보여줘"}
    result = ok(bank, sender, "chat", query)
    assert "1건 · 합계 321원" in result["text"]
    assert result["internalOutgoingReceipts"][0]["id"] == sent["id"]
    assert not ok(bank, receiver, "chat", query)["internalOutgoingReceipts"]
    local = ok(bank, sender, "ai-chat", {**query, "requestId": str(uuid4())})
    assert local["internalOutgoingReceipts"] == result["internalOutgoingReceipts"]
    today = date.fromisoformat(ok(bank, sender, "state")["clockDate"])
    next_month = (today.replace(day=28) + timedelta(days=4)).replace(day=1)
    ok(bank, login(bank, "admin"), "clock", {"days": (next_month - today).days})
    current = ok(bank, sender, "ai-chat", {**query, "requestId": str(uuid4())})
    assert not current["internalOutgoingReceipts"]
    last = ok(bank, sender, "ai-chat", {"text": "지난달은?", "requestId": str(uuid4())})
    assert last["internalOutgoingMonth"] == result["internalOutgoingMonth"]
    assert last["internalOutgoingReceipts"] == result["internalOutgoingReceipts"]
    again = ok(bank, sender, "chat", {"text": "이번 달은?"})
    assert again["internalOutgoingMonth"] == current["internalOutgoingMonth"]


def test_chat_incoming_history_keeps_account_scope_on_month_followup(bank):
    sender, receiver = login(bank), login(bank, username="personal-2")
    account = confirm(bank, receiver, "checking-open", {"name": "생활비 통장"})
    primary = ok(bank, receiver, "account-overview")["demoAccountNumber"]
    confirm(bank, sender, "internal-transfer", {"accountNumber": primary, "amount": 200})
    confirm(bank, sender, "internal-transfer", {"accountNumber": account["number"], "amount": 300})
    text = "이번 달 “생활비 통장” 계좌로 받은 내부 이체 입금 내역 보여줘"
    result = ok(bank, receiver, "chat", {"text": text})
    assert result["incomingAccountId"] == account["id"]
    assert "1건 · 합계 300원" in result["text"]
    variant = ok(bank, receiver, "ai-chat", {"text": "이번 달 “생활비 통장”으로 받은 내부 이체 입금 내역 보여줘", "requestId": str(uuid4())})
    assert variant["incomingReceipts"] == result["incomingReceipts"]
    whole = ok(bank, receiver, "chat", {"text": "전체 계좌는?"})
    assert not whole["incomingAccountId"] and "2건 · 합계 500원" in whole["text"]
    scoped = ok(bank, receiver, "chat", {"text": "“생활비 통장” 계좌는?"})
    assert scoped["incomingAccountId"] == account["id"] and scoped["incomingMonth"] == whole["incomingMonth"]
    history = ok(bank, receiver, "ai-chat", {"text": "지난달은?", "requestId": str(uuid4())})
    assert history["incomingAccountId"] == account["id"] and not history["incomingReceipts"]
    denied = ok(bank, sender, "chat", {"text": text})
    assert "사용 중인 내 계좌" in denied["text"] and not denied.get("incomingReceipts")


def test_saved_internal_recipient_is_owned_and_edits_make_preview_stale(bank):
    first = login(bank)
    second = login(bank, username="personal-2")
    number = ok(bank, second, "account-overview")["demoAccountNumber"]
    contact = {"name": "합성 고객", "alias": "회비", "bankName": "온결은행", "accountNumber": number, "memo": "개인 회비"}
    payee = ok(bank, first, "payee-create", contact)
    query = {"text": "즐겨찾기 “회비”에게 5천 원 보내줘"}
    reply = ok(bank, first, "chat", query)
    assert reply["proposalOperation"] == "internal-transfer-confirm"
    assert reply["proposal"]["memo"] == "개인 회비"
    assert not ok(bank, second, "chat", query).get("proposal")
    assert post(bank, first, "transfer-preview", {"recipient": contact["name"], "amount": 5000, "payeeId": payee["id"]}).status_code == 409
    ok(bank, first, "payee-update", {**contact, "alias": "새 회비", "id": payee["id"], "revision": payee["revision"]})
    assert post(bank, first, "internal-transfer-confirm", {"id": reply["proposal"]["id"]}).status_code == 409
    assert ok(bank, second, "state")["balance"] == 3850000
    next_reply = ok(bank, first, "ai-chat", {"text": "즐겨찾기 “새 회비”에게 5천 원 보내줘", "requestId": str(uuid4())})
    assert next_reply["operation"] == "internal-transfer-confirm"
    ok(bank, first, "ai-resume", {"workflowId": next_reply["id"], "approved": True})
    assert ok(bank, second, "state")["balance"] == 3855000


def test_internal_incoming_alert_tracks_only_matching_committed_credits(bank):
    sender = login(bank)
    receiver = login(bank, username="personal-2")
    account = confirm(bank, receiver, "checking-open", {"name": "입금 전용"})
    ok(bank, receiver, "alert-create", {"name": "입금 확인", "kind": "internal-incoming",
       "threshold": 1000, "accountId": account["id"]})
    confirm(bank, receiver, "own-move", {"fromAccountId": "DEMO-CHECKING", "toAccountId": account["id"], "amount": 2000})
    confirm(bank, sender, "internal-transfer", {"accountNumber": account["number"], "amount": 999})
    assert not ok(bank, receiver, "alert-list")["events"]
    preview = ok(bank, sender, "internal-transfer-preview", {"accountNumber": account["number"], "amount": 1000})
    assert not ok(bank, receiver, "alert-list")["events"]
    for _ in range(2):
        ok(bank, sender, "internal-transfer-confirm", {"id": preview["id"]})
    events = ok(bank, receiver, "alert-list")["events"]
    assert len(events) == 1 and events[0]["accountId"] == account["id"]
    assert events[0]["amount"] == 1000 and events[0]["kind"] == "internal-incoming"
    assert "입금 확인" in ok(bank, receiver, "chat", {"text": "내부 이체 입금 알림 보여줘"})["text"]
    assert "없습니다" in ok(bank, sender, "chat", {"text": "내부 이체 입금 알림 보여줘"})["text"]


def test_card_controls_and_dispute_use_owner_and_payment_state(bank):
    first = login(bank)
    second = login(bank, username="personal-2")
    staff = login(bank, "staff")
    other_staff = login(bank, "staff", username="staff-2")
    payment = {"merchant": "합성 상점", "amount": 1000, "channel": "overseas", "category": "other"}
    pending = ok(bank, first, "card-payment-preview", payment)
    confirm(bank, first, "card-controls", {"online": False, "overseas": False, "perPayment": 2000})
    assert post(bank, first, "card-payment-confirm", {"id": pending["id"]}).status_code == 409
    for channel in ("online", "overseas"):
        assert post(bank, first, "card-payment-preview", {**payment, "channel": channel}).status_code == 409
    assert post(bank, first, "card-payment-preview", {**payment, "channel": "store", "amount": 2001}).status_code == 409
    issued = confirm(bank, first, "card-payment", {**payment, "channel": "store"})
    form = {"id": issued["id"], "reason": "내가 결제하지 않았습니다."}
    assert post(bank, second, "card-dispute-preview", form).status_code == 404
    ticket = confirm(bank, first, "card-dispute", form)
    assert post(bank, first, "card-dispute-preview", form).status_code == 409
    assert ok(bank, first, "state")["balance"] == 3849000
    assert not any(t["id"] == ticket["id"] for t in ok(bank, other_staff, "state")["tickets"])
    assert any(t["id"] == ticket["id"] and t["cardDispute"]["reason"] == form["reason"] for t in ok(bank, staff, "state")["tickets"])
    evidence = ok(bank, staff, "ticket-evidence-request", {"id": ticket["id"], "request": "영수증을 첨부해 주세요."})
    attached = ok(bank, first, "ticket-evidence-submit", {"id": ticket["id"], "requestId": evidence["id"],
       "attachment": {"filename": "receipt.txt", "mediaType": "text/plain", "content": b64encode(b"demo receipt").decode()}})
    reply = {"id": ticket["id"], "reply": "확인했습니다.", "disputeOutcome": "추가 확인 안내"}
    assert post(bank, staff, "reply", reply).status_code == 409
    ok(bank, staff, "reply", {**reply, "attachmentRevision": attached["attachmentRevision"]})
    assert any(t["id"] == ticket["id"] and t["status"] == "답변 완료" for t in ok(bank, first, "state")["tickets"])
    assert "추가 확인 안내" in ok(bank, first, "chat", {"text": "이의제기 진행 상태 알려줘"})["text"]


def test_security_center_revokes_current_and_other_sessions(bank):
    current, old = login(bank), login(bank)
    other = login(bank, username="personal-2")
    rows = ok(bank, current, "security-sessions")["sessions"]
    assert len(rows) == 2 and sum(row["current"] for row in rows) == 1
    assert all(set(row) == {"id", "current", "expiresAtMs"} for row in rows)
    target = next(row["id"] for row in rows if not row["current"])
    assert post(bank, other, "security-revoke-session", {"id": target}).status_code == 404
    assert ok(bank, current, "security-revoke-session", {"id": target}) == {"current": False}
    assert post(bank, old, "ai-status").status_code == 401
    old = login(bank)
    assert "시연 로그인 성공" in ok(bank, current, "chat", {"text": "내 로그인 내역 보여줘"})["text"]
    assert ok(bank, current, "security-revoke-all") == {"revoked": 2}
    assert post(bank, current, "state").status_code == 401
    assert post(bank, old, "ai-status").status_code == 401
    assert post(bank, other, "state").status_code == 200


def test_chat_prepares_internal_transfer_and_card_control_without_execution(bank):
    first = login(bank)
    second = login(bank, username="personal-2")
    number = ok(bank, second, "account-overview")["demoAccountNumber"]
    message = ok(bank, first, "chat", {"text": number + "로 5천 원 보내줘"})
    assert message["proposalOperation"] == "internal-transfer-confirm"
    assert ok(bank, first, "state")["balance"] == 3850000
    pending = ok(bank, first, "ai-chat", {"text": "해외 결제 차단해줘", "requestId": str(uuid4())})
    assert pending["operation"] == "card-controls-confirm"
    ok(bank, first, "ai-resume", {"workflowId": pending["id"], "approved": False})
    assert ok(bank, first, "state")["card"]["controls"]["overseas"]
    assert not ok(bank, first, "chat", {"text": "이 결제는 내가 한 게 아니야"}).get("proposal")
    limit = ok(bank, first, "chat", {"text": "카드 1회 결제 한도를 3만 원으로 바꿔줘"})
    assert limit["proposal"]["after"]["perPayment"] == 30000
    assert not ok(bank, first, "chat", {"text": "해외 결제 차단하지 마"}).get("proposal")
    assert not ok(bank, first, "chat", {"text": "5만원 보내줘"}).get("proposal")
