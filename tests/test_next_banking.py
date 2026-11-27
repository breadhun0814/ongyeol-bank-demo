from datetime import date, timedelta
from uuid import uuid4

from test_api import bank, login, ok, post
from test_retail_services import confirm


def chat(client, token, text):
    return ok(client, token, "ai-chat", {"text": text, "requestId": str(uuid4())})


def approve(client, token, result):
    return ok(client, token, "ai-resume", {"workflowId": result["id"], "approved": True})


def test_extra_cards_keep_independent_controls_and_funding(bank):
    token, other = login(bank), login(bank, username="personal-2")
    account = confirm(bank, token, "checking-open", {"name": "교통비"})
    confirm(bank, token, "own-move", {"fromAccountId": "DEMO-CHECKING", "toAccountId": account["id"], "amount": 3000})
    first = confirm(bank, token, "extra-card-open", {"name": "교통카드", "accountId": account["id"], "limit": 1000})
    second = confirm(bank, token, "extra-card-open", {"name": "생활카드", "accountId": "DEMO-CHECKING", "limit": 500})
    assert first["number"] != second["number"]
    assert len(ok(bank, token, "state")["card"]["extraCards"]) == 2
    assert "extra-cards" in {group["code"] for group in ok(bank, token, "checking-detail", {"id":account["id"]})["connections"]["groups"]}
    pending = chat(bank, token, "교통카드만 잠가줘")
    assert pending["operation"] == "extra-card-update-confirm"
    approve(bank, token, pending)
    payment = {"merchant": "합성 매장", "amount": 400}
    assert post(bank, token, "extra-card-pay-preview", {**payment, "id": first["id"]}).status_code == 409
    assert post(bank, other, "extra-card-pay-preview", {**payment, "id": second["id"]}).status_code == 404
    entry = confirm(bank, token, "extra-card-pay", {**payment, "id": second["id"]})
    assert entry["extraCardId"] == second["id"]
    assert "교통카드" in chat(bank, token, "내 카드 목록 보여줘")["text"]


def test_internal_schedule_chat_registers_and_credits_only_when_due(bank):
    sender, receiver = login(bank), login(bank, username="personal-2")
    admin = login(bank, "admin")
    account = ok(bank, receiver, "account-overview")
    today = date.fromisoformat(ok(bank, sender, "state")["clockDate"])
    first = today + timedelta(days=1)
    p = chat(bank, sender, f'{account["demoAccountNumber"]}로 500원 {first}부터 매달 2회 예약해줘')
    assert p["operation"] == "internal-schedule-confirm"
    approve(bank, sender, p)
    assert ok(bank, receiver, "state")["balance"] == account["balance"]
    ok(bank, admin, "clock", {"days": 1})
    assert ok(bank, receiver, "state")["balance"] == account["balance"] + 500
    assert sum(item["status"] == "예약 중" for item in ok(bank, sender, "state")["schedules"]) == 1
    ok(bank, admin, "clock", {"days": 32})
    assert ok(bank, receiver, "state")["balance"] == account["balance"] + 1000


def test_favorite_schedule_fails_cleanly_if_receiver_account_closes(bank):
    sender, receiver = login(bank), login(bank, username="personal-2")
    admin = login(bank, "admin")
    account = confirm(bank, receiver, "checking-open", {"name":"가상 회비"})
    ok(bank, sender, "payee-create", {"name":"합성 받는 분","alias":"회비","bankName":"온결은행","accountNumber":account["number"]})
    pending = chat(bank, sender, "매달 31일에 즐겨찾기 “회비”로 500원 보내줘")
    assert pending["operation"] == "internal-schedule-confirm"
    dates = list(map(date.fromisoformat, pending["proposal"]["dates"]))
    assert len(dates) == 12 and all(day.day in {28, 29, 30, 31} for day in dates)
    approve(bank, sender, pending)
    confirm(bank, receiver, "checking-close", {"id": account["id"]})
    today = date.fromisoformat(ok(bank, sender, "state")["clockDate"])
    ok(bank, admin, "clock", {"days": (dates[0] - today).days})
    state = ok(bank, sender, "state")
    assert state["balance"] == 3850000
    assert any(row["status"].startswith("실패") for row in state["schedules"])


def test_assigned_refund_reverses_actual_debit_once_and_chat_reads_result(bank):
    sender, staff = login(bank), login(bank, "staff")
    other_staff = login(bank, "staff", "staff-2")
    payment = confirm(bank, sender, "card-payment", {"merchant": "합성 매장", "amount": 250, "category": "other"})
    dispute = confirm(bank, sender, "card-dispute", {"id": payment["id"], "reason": "확인 요청"})
    ok(bank, staff, "reply", {"id": dispute["id"], "reply": "확인 완료", "disputeOutcome": "결제 이상 의심"})
    assert post(bank, other_staff, "dispute-refund-preview", dispute).status_code == 404
    assert post(bank, sender, "dispute-refund-preview", dispute).status_code == 403
    p = ok(bank, staff, "dispute-refund-preview", dispute)
    for _ in range(2):
        assert ok(bank, staff, "dispute-refund-confirm", {"id": p["id"]})["amount"] == 250
    assert ok(bank, sender, "state")["balance"] == 3850000
    assert "250원" in chat(bank, sender, "이의제기 환급됐어")["text"]


def test_recipient_protection_requires_separate_verification(bank):
    sender, receiver = login(bank), login(bank, username="personal-2")
    number = ok(bank, receiver, "account-overview")["demoAccountNumber"]
    approve(bank, sender, chat(bank, sender, "수취인 보호 켜줘"))
    fields = {"accountNumber": number, "amount": 500}
    assert post(bank, sender, "internal-transfer-preview", fields).status_code == 409
    approve(bank, sender, chat(bank, sender, number+" 수취인 확인"))
    assert ok(bank, sender, "state")["balance"] == 3850000
    confirm(bank, sender, "internal-transfer", fields)
    assert ok(bank, receiver, "state")["balance"] == 3850500
    contact = {"name":"합성 받는 분","alias":"회비","bankName":"온결은행","accountNumber":number}
    favorite = ok(bank, sender, "payee-create", contact)
    fields["payeeId"] = favorite["id"]
    assert post(bank, sender, "internal-transfer-preview", fields).status_code == 409
    approve(bank, sender, chat(bank, sender, "즐겨찾기 “회비” 수취인 확인"))
    ok(bank, sender, "internal-transfer-preview", fields)
    ok(bank, sender, "payee-update", {**contact, "id":favorite["id"], "revision":favorite["revision"], "alias":"새 회비"})
    assert post(bank, sender, "internal-transfer-preview", fields).status_code == 409
