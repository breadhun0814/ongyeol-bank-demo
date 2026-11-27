"""Owner-scoped virtual banking operations sharing the existing confirmation ledger."""
import re
from datetime import timedelta

from sqlalchemy import select

from .account_services import check_transfer, number
from .checking import PRIMARY, default_id, owned, touch, view
from .domain import require, stamp, uid, won
from .models import Account, CardPayment, CashEntry, CheckingAccount, Payee, Ticket, User
from .recurring import clock_date

INTERNAL_NUMBER = re.compile(r"OG-DEMO-[A-Z0-9-]{4,30}")


def favorite_revision(bank, data):
    if not data.get("payeeId"):
        return None
    payee = bank.s.get(Payee, data["payeeId"])
    require(payee and payee.owner == bank.owner, "현재 계정의 즐겨찾기를 찾을 수 없습니다.", 404)
    require(payee.body.get("accountNumber", "").upper() == data["accountNumber"],
            "저장한 계좌번호가 바뀌었습니다. 다시 선택해 주세요.", 409)
    return payee.body.get("revision", 1)


def recipient(bank, account_number):
    targets = [(row.owner, PRIMARY) for row in bank.s.scalars(select(Account))
               if number(row.owner) == account_number]
    targets.extend((row.owner, row.id) for row in bank.s.scalars(select(CheckingAccount))
                   if row.body["status"] == "사용 중" and view(bank, row.id, owner=row.owner)["number"] == account_number)
    require(len(targets) == 1, "입금 가능한 시연 계좌를 찾을 수 없습니다.", 404)
    owner, identifier = targets[0]
    require(owner != bank.owner, "내 계좌 사이 이동 메뉴를 사용해 주세요.", 409)
    name = bank.s.scalar(select(User.name).where(User.owner == owner, User.role == "personal"))
    require(name, "입금 가능한 시연 계좌를 찾을 수 없습니다.", 404)
    return owner, identifier, name[0] + "＊" * (len(name) - 1)


def controls(card):
    return {"online": True, "overseas": True, "perPayment": 10000000, **card.body.get("controls", {})}


def check_card_payment(card, channel, amount):
    settings = controls(card)
    require(channel == "store" or settings[channel], "카드 설정에서 차단한 결제 유형입니다.", 409)
    require(amount <= settings["perPayment"], "카드 1회 결제 한도를 초과했습니다.", 409)


def dispute_payment(bank, identifier):
    payment = bank.s.get(CardPayment, identifier)
    require(payment and payment.owner == bank.owner, "이 고객의 카드 결제를 찾을 수 없습니다.", 404)
    require(payment.body["status"] == "승인 완료", "승인된 결제만 이의제기를 접수할 수 있습니다.", 409)
    existing = any(ticket.body.get("cardDispute", {}).get("paymentId") == identifier for ticket in bank.rows(Ticket))
    require(not existing, "이미 이의제기한 결제입니다. 문의 화면에서 진행 상태를 확인해 주세요.", 409)
    return payment


def preview(bank, operation, data):
    from .cards import profile
    if operation == "internal-transfer-preview":
        from .next_banking import require_trust
        require_trust(bank, data)
        revision = favorite_revision(bank, data)
        owner, identifier, name = recipient(bank, data["accountNumber"])
        source = owned(bank, data["sourceAccountId"])
        target = owned(bank, identifier, owner=owner)
        check_transfer(bank, data["amount"])
        require(source.balance >= data["amount"], "출금 계좌의 가상 잔액이 부족합니다.", 409)
        return bank.preview(operation, {**data, "recipient": name, "sourceRevision": source.version,
                                       "targetRevision": target.version, "payeeRevision": revision,
                                       "sourceName": view(bank, data["sourceAccountId"])["name"]})
    if operation == "card-controls-preview":
        card = profile(bank)
        require(data != controls(card), "현재 카드 사용 설정과 같습니다.", 409)
        return bank.preview(operation, {"before": controls(card), "after": data, "revision": card.revision})
    payment = dispute_payment(bank, data["id"])
    return bank.preview(operation, {"paymentId": payment.id, "reason": data["reason"],
                                    "merchant": payment.body["merchant"], "amount": payment.amount})


def confirm(bank, operation, data):
    from .cards import audit, info, profile
    if operation == "internal-transfer-confirm":
        from .next_banking import require_trust
        require_trust(bank, data)
        require(favorite_revision(bank, data) == data.get("payeeRevision"), "저장한 받는 분이 바뀌었습니다. 다시 확인해 주세요.", 409)
        owner, identifier, name = recipient(bank, data["accountNumber"])
        source = owned(bank, data["sourceAccountId"])
        target = owned(bank, identifier, owner=owner)
        require(source.version == data["sourceRevision"] and target.version == data["targetRevision"] and name == data["recipient"],
                "출금 또는 입금 계좌 상태가 바뀌었습니다. 다시 확인해 주세요.", 409)
        check_transfer(bank, data["amount"])
        return execute_internal(bank, data, owner, identifier)
    if operation == "card-controls-confirm":
        card = profile(bank)
        require(card.revision == data["revision"], "카드 상태가 바뀌었습니다. 다시 확인해 주세요.", 409)
        before = info(bank)
        card.body = {**card.body, "controls": data["after"]}
        card.revision += 1
        audit(bank, bank.owner, "카드 사용 설정 변경", before)
        return data["after"]
    payment = dispute_payment(bank, data["paymentId"])
    ticket = Ticket(id=uid(), owner=bank.owner, transfer_id=None, assignee="staff-1",
                    body={"subject": "카드 결제 이의제기 · " + payment.body["merchant"], "status": "접수",
                          "at": stamp(), "reviews": [], "cardDispute": data})
    bank.s.add(ticket)
    bank.notify(bank.owner, "카드 결제 이의제기가 접수되었습니다.")
    return {"id": ticket.id}


def execute_internal(bank, data, owner, identifier):
    target = owned(bank, identifier, owner=owner)
    sent = bank.execute_transfer({**data, "destinationNumber": data["accountNumber"], "recipientStatus": "온결은행 입금 완료"})
    target.balance += data["amount"]
    touch(bank, target, owner=owner)
    bank.s.add(CashEntry(id=uid(), owner=owner, amount=data["amount"], body={
        "accountId": identifier, "direction": "credit", "kind": "internal-transfer",
        "name": "온결은행 내부 이체 입금", "groupId": sent["id"], "at": stamp(),
        "mockDate": data.get("mockDate") or clock_date(bank).isoformat(), "status": "처리 완료",
    }))
    from .alerts import evaluate
    evaluate(bank, owner, "internal-transfer", data["amount"], target.balance-data["amount"], target.balance,
             "internal-transfer:"+sent["id"], account_id=identifier)
    bank.notify(owner, "온결은행 내부 이체 입금 · " + won(data["amount"]))
    return sent


def chat(bank, text):
    from .cards import profile
    from .everyday_chat import account_id, amount, request
    history = re.fullmatch(
        r'(?:(?P<period>이번\s*달|지난\s*달)\s*)?(?:["“](?P<name>[^"”]{1,40})["”]\s*(?:계좌\s*)?(?:에|으로|로)\s*(?:받은\s*)?)?'
        r'(?:온결은행\s*)?내부\s*이체\s*입금\s*(?:내역|합계)\s*(?:보여\s*줘|알려\s*줘|조회|확인)?', text
    )
    period = history["period"] if history else None
    target = None
    if history and history["name"]:
        target = account_id(bank, history["name"])
        if not target:
            return {"text": "사용 중인 내 계좌 이름을 따옴표 안에 정확히 지정해 주세요.", "everydayPage": "입출금계좌 관리"}
    followup = re.fullmatch(r"(이번\s*달|지난\s*달)은", text)
    scope_followup = re.fullmatch(r'전체\s*계좌는|["“]([^"”]{1,40})["”]\s*계좌는', text)
    saved_month = None
    previous = {}
    if followup or scope_followup:
        previous = next((message for message in reversed(bank.history()) if not message.get("user")), {})
        if previous.get("incomingMonth"):
            if followup:
                period = followup[1]
                target = previous.get("incomingAccountId")
            else:
                saved_month = previous["incomingMonth"]
                if scope_followup[1]:
                    target = account_id(bank, scope_followup[1])
                    if not target:
                        return {"text": "사용 중인 내 계좌 이름을 따옴표 안에 정확히 지정해 주세요.", "everydayPage": "입출금계좌 관리"}
    if history or period or saved_month:
        from .ledger import entries
        day = clock_date(bank)
        if period and period.startswith("지난"):
            day = day.replace(day=1) - timedelta(days=1)
        month = saved_month or day.isoformat()[:7]
        account = view(bank, target, allow_closed=True) if target else None
        credits = [entry for entry in entries(bank) if entry["kind"] == "internal-transfer"
                   and (not target or entry["accountId"] == target)
                   and entry["direction"] == "credit" and entry.get("mockDate", "")[:7] == month]
        scope = account["name"] + " · " if account else ""
        summary = f"{scope}{month} 내부 이체 입금 {len(credits)}건 · 합계 {won(sum(row['amount'] for row in credits))}"
        return {"text": summary + (" · 최근 5건의 확인증 표시" if len(credits) > 5 else ""),
                "incomingMonth": month,
                "incomingAccountId": target,
                "incomingReceipts": [{"id": row["id"], "amount": row["amount"], "day": row["mockDate"]} for row in credits[:5]],
                "everydayPage": "계좌"}
    if re.fullmatch(r"(?:최근\s*)?내부\s*이체\s*입금\s*알림\s*(?:보여\s*줘|조회|확인)", text):
        from .alerts import state
        events = [item["text"] for item in state(bank)["events"] if item["kind"] == "internal-incoming"]
        return {"text": "\n".join(events[:5]) or "발생한 내부 이체 맞춤 입금 알림이 없습니다.",
                "everydayPage": "맞춤 알림"}
    outgoing = re.fullmatch(r"(?:(이번\s*달|지난\s*달)\s*)?(?:온결은행\s*)?내부\s*이체\s*(?:출금|송금)\s*(?:내역|합계)\s*(?:보여\s*줘|알려\s*줘|조회|확인)?", text)
    if outgoing or (followup and previous.get("internalOutgoingMonth")):
        period = outgoing[1] if outgoing else followup[1]
        day = clock_date(bank)
        if period and period.startswith("지난"):
            day = day.replace(day=1) - timedelta(days=1)
        month = day.isoformat()[:7]
        transfers = [row for row in bank.transfers() if row.get("destinationNumber") and row.get("mockDate", "")[:7] == month]
        summary = f"{month} 내부 이체 출금 {len(transfers)}건 · 합계 {won(sum(row['amount'] for row in transfers))}"
        return {"text": summary + (" · 최근 5건의 확인증 표시" if len(transfers) > 5 else ""),
                "internalOutgoingMonth": month,
                "internalOutgoingReceipts": [{"id": row["id"], "amount": row["amount"], "day": row["mockDate"]}
                                             for row in transfers[:5]], "everydayPage": "이체"}
    if re.fullmatch(r"(?:최근\s*)?(?:온결은행\s*)?내부\s*이체\s*입금\s*확인증\s*(?:보여\s*줘|열어\s*줘|조회|발급)?", text):
        from .ledger import entries
        credit = next((entry for entry in entries(bank) if entry["kind"] == "internal-transfer" and entry["direction"] == "credit"), None)
        if not credit:
            return {"text": "내 계좌로 받은 온결은행 내부 이체가 없습니다.", "everydayPage": "입출금계좌 관리"}
        return {"text": "최근 온결은행 내부 이체 입금 · " + won(credit["amount"]) + " · 확인증을 열어 보세요.",
                "incomingReceiptId": credit["id"]}
    if re.fullmatch(r"(?:내\s*)?로그인\s*내역\s*(?:보여\s*줘|조회|확인)", text):
        events = bank.dispatch("login-history", {})["logins"]
        return {"text": "\n".join(event["at"] + " · " + event["result"] for event in events[:5]) or "로그인 기록이 없습니다.",
                "everydayPage": "설정"}
    if re.fullmatch(r"(?:카드\s*결제\s*)?이의제기\s*(?:진행\s*)?상태\s*(?:알려\s*줘|보여\s*줘|조회|확인)?", text):
        tickets = sorted(bank.visible_tickets(), key=lambda t: t.body["at"], reverse=True)
        lines = [t.body["subject"] + " · " + t.body["status"] + (
            " · " + t.body["cardDispute"]["outcome"] if t.body["cardDispute"].get("outcome") else "")
            for t in tickets if t.body.get("cardDispute")]
        return {"text": "\n".join(lines[:5]) or "접수한 카드 결제 이의제기가 없습니다.", "everydayPage": "고객 문의"}
    dispute = re.fullmatch(r"카드\s*결제\s+([a-fA-F0-9-]{32,36})\s+이의제기\s+사유[:：]\s*(.{1,300})", text)
    if dispute:
        return request("card-dispute-preview", {"id": dispute[1], "reason": dispute[2]},
                       "결제와 접수 사유를 확인해 주세요.", "카드")
    if re.fullmatch(r"이\s*결제(?:는|를)?\s*(?:내가\s*한\s*게\s*아니야|이의제기해\s*줘)|카드\s*결제\s*이의제기", text):
        return {"text": "카드 화면에서 해당 결제의 이의제기 미리보기를 열고 사유를 입력해 주세요. 접수 후 문의 화면에서 진행 상태를 확인할 수 있습니다.",
                "everydayPage": "카드"}
    favorite = re.fullmatch(r'즐겨찾기\s+["“]([^"”]{1,40})["”](?:에게|로)\s+(.+?)\s*(?:보내\s*줘|이체해\s*줘)', text)
    if favorite:
        from .ledger import payees
        matches = [payee for payee in payees(bank) if favorite[1] in {payee["name"], payee.get("alias")}]
        value = amount(favorite[2])
        if len(matches) != 1 or not value:
            return {"text": "현재 계정의 즐겨찾기 이름 하나와 원화 금액 하나를 정확히 지정해 주세요.", "everydayPage": "이체"}
        account_number = matches[0].get("accountNumber", "").upper()
        if not INTERNAL_NUMBER.fullmatch(account_number):
            return {"text": "온결은행 시연 계좌번호가 등록된 즐겨찾기를 선택해 주세요.", "everydayPage": "이체"}
        return request("internal-transfer-preview", {"accountNumber": account_number, "amount": value, "payeeId": matches[0]["id"],
                       "sourceAccountId": default_id(bank), "memo": matches[0].get("memo", "")},
                       "저장한 계좌번호와 수취인, 금액을 확인해 주세요.", "이체")
    match = re.fullmatch(r"(OG-DEMO-[A-Z0-9-]{4,30})\s*(?:으로|로)\s+(.+?)\s*(?:보내\s*줘|이체해\s*줘)", text)
    if match:
        value = amount(match[2])
        if value:
            return request("internal-transfer-preview", {"accountNumber": match[1], "amount": value, "sourceAccountId": default_id(bank)},
                           "내부 이체의 수취인과 금액을 확인해 주세요.", "이체")
        return {"text": "시연 계좌번호와 한 개의 정수 원화 금액을 지정해 주세요.", "everydayPage": "이체"}
    match = re.fullmatch(r"(온라인|해외)\s*결제\s*(차단|허용)해\s*줘", text)
    if match:
        settings = controls(profile(bank))
        channel = "online" if match[1] == "온라인" else "overseas"
        enabled = match[2] == "허용"
        if settings[channel] == enabled:
            return {"text": "요청하신 카드 결제 설정이 이미 적용되어 있습니다.", "everydayPage": "카드"}
        return request("card-controls-preview", {**settings, channel: enabled}, "카드 사용 설정 변경 내용을 확인해 주세요.", "카드")
    limit = re.fullmatch(r"카드\s*1회\s*(?:결제\s*)?한도(?:를)?\s*(.+?)(?:으로|로)\s*(?:바꿔\s*줘|변경해\s*줘)", text)
    if limit:
        value = amount(limit[1])
        if not value or value > 10000000:
            return {"text": "1원부터 1,000만 원 사이의 한도 하나를 지정해 주세요.", "everydayPage": "카드"}
        settings = controls(profile(bank))
        if settings["perPayment"] == value:
            return {"text": "요청하신 카드 1회 결제 한도가 이미 적용되어 있습니다.", "everydayPage": "카드"}
        return request("card-controls-preview", {**settings, "perPayment": value}, "카드 1회 결제 한도 변경을 확인해 주세요.", "카드")
    return None
