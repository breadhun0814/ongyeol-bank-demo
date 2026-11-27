"""Virtual card demo ledger; no network payment or real card information."""
from hashlib import sha256
import re

from sqlalchemy import select

from .domain import require, stamp, uid, won
from .models import CardEvent, CardPayment, CardProfile
from .recurring import clock_date


def profile(bank, owner=None):
    return bank.s.get(CardProfile, owner or bank.owner)


def demo_number(card):
    issue = card.body.get("reissues", 0)
    code = sha256(f"ongyeol-card:{card.owner}:{issue}".encode()).hexdigest()[:16].upper()
    return "OG-CARD-" + "-".join(code[i:i+4] for i in range(0, len(code), 4))


def payments(bank, owner=None):
    return sorted(bank.rows(CardPayment, owner), key=lambda row: row.body["at"], reverse=True)


def spent(bank, owner=None):
    return sum(row.amount for row in payments(bank, owner) if row.body["day"] == bank.day() and row.body["status"] == "승인 완료" and not row.body.get("extraCardId"))


def info(bank, owner=None):
    from .card_products import summary
    from .funding_accounts import source_id
    from .checking import view as account_view
    from .retail_services import controls
    card = profile(bank, owner)
    used = spent(bank, owner)
    return {"dailyLimit": card.daily_limit, "revision": card.revision, **card.body, "todaySpent": used,
            "todayRemaining": max(0, card.daily_limit-used), "clockDate": clock_date(bank).isoformat(), "locked": bank.account(owner).locked,
            "benefits": summary(bank,owner),'sourceAccount':account_view(bank,source_id(bank,'card',owner),owner=owner),
            "controls": controls(card)}


def state(bank):
    from .extra_cards import listing
    rows = payments(bank)
    events = list(bank.s.scalars(select(CardEvent).where(CardEvent.owner == bank.owner).order_by(CardEvent.sequence.desc()).limit(51)))
    return {**info(bank), "demoCardNumber": demo_number(profile(bank)), "extraCards": listing(bank),
            "payments": [{"id": row.id, "amount": row.amount, **row.body} for row in rows[:100]],
            "olderPaymentsOmitted": len(rows) > 100, "history": [e.body for e in events[:50]], "olderHistoryOmitted": len(events) > 50}


def service_chat(bank, text):
    status_request = re.fullmatch(
        r"(?:내\s+)?카드(?:의)?\s*(상태|번호|한도|출금\s*계좌|결제\s*내역)(?:를|을|가|은)?\s*(?:알려\s*줘|보여\s*줘|확인|조회|뭐야|얼마야)?", text
    )
    if status_request:
        card = info(bank)
        topic = status_request[1].replace(" ", "")
        if topic == "번호":
            answer = "시연 카드번호 끝자리 " + demo_number(profile(bank))[-4:] + " · 카드 화면에서 전체 시연 번호를 확인할 수 있습니다."
        elif topic == "한도":
            answer = "하루 한도 " + won(card["dailyLimit"]) + " · 오늘 남은 한도 " + won(card["todayRemaining"])
        elif topic == "출금계좌":
            account = card["sourceAccount"]
            answer = "카드 출금 계좌 " + account["name"] + " · 시연 계좌번호 " + account["number"]
        elif topic == "결제내역":
            lines = [f'{row.body["merchant"]} · {won(row.amount)} · {row.body["status"]}' for row in payments(bank)[:5]]
            answer = "최근 가상 카드 결제 5건까지\n" + ("\n".join(lines) or "가상 카드 결제가 없습니다.")
        else:
            answer = "카드 상태 · " + ("분실 신고" if card["lost"] else "잠금" if card["locked"] else "이용 가능")
        return {"text": answer, "everydayPage": "카드"}

    issue = re.fullmatch(r"(.+?)\s*(?:카드로\s*)?발급(?:해\s*줘|\s*신청|\s*미리보기)", text)
    if issue:
        from .card_products import current
        from .product_revisions import catalogue
        choice = re.sub(r"(?<=체크)\s*카드$", "", issue[1].strip())
        products = [p for p in catalogue(bank, "card") if choice in {p["id"], p["name"]} and p.get("availableForNew", True)]
        if len(products) == 1:
            active = current(bank)
            if (active["id"], active["version"]) == (products[0]["id"], products[0]["version"]):
                return {"text": "이미 이용 중인 가상 체크카드 상품입니다.", "everydayPage": "카드"}
            if profile(bank).body["lost"]:
                return {"text": "분실 신고 중인 카드는 카드 화면에서 재발급을 신청해 주세요.", "everydayPage": "카드"}
            return {"text": "새 가상 체크카드 발급 내용을 확인해 주세요.", "everydayPage": "카드 상품",
                    "_everydayRequest": {"operation": "card-issue-preview", "data": {"productId": products[0]["id"]}}}
    if "발급" in text and re.search(r"카드|체크", text) and "재발급" not in text:
        return {"text": "발급할 카드 상품 하나를 정확히 지정해 주세요. 예: 온결 데일리 체크 발급해줘.", "everydayPage": "카드 상품"}
    return None


def audit(bank, owner, action, before=None, **details):
    bank.s.add(CardEvent(owner=owner, body={"action": action, "at": stamp(), "by": bank.user.id,
                   "before": before, "after": info(bank, owner), **details}))


def note(bank, owner, text):
    bank.notify(owner, text)


def payment(bank, identifier):
    row = bank.s.get(CardPayment, identifier)
    require(row and row.owner == bank.owner, "카드 결제를 찾을 수 없습니다.", 404)
    require(row.body["status"] == "승인 완료", "이미 취소한 결제입니다.", 409)
    return row


def route(bank, path, data):
    owner = data["customerId"] if path == "card-reissue-preview" else bank.owner
    card, account = profile(bank, owner), bank.account(owner)
    snapshot = {"owner": owner, "cardRevision": card.revision, "accountVersion": account.version}
    if path == "card-payment-preview":
        from .card_products import quote
        from .retail_services import check_card_payment
        check_card_payment(card, data.get("channel", "store"), data["amount"])
        from .funding_accounts import source_id
        from .checking import owned as account_owned,view as account_view
        source=source_id(bank,'card')
        funding=account_owned(bank,source)
        benefit = quote(bank,data['amount'],data['category'])
        require(not account.locked and not card.body["lost"], "잠금 또는 분실 상태에서는 가상 결제를 승인할 수 없습니다.", 409)
        require(benefit['netAmount'] <= funding.balance, "카드에 연결한 계좌의 가상 잔액이 부족합니다.", 409)
        require(spent(bank) + data["amount"] <= card.daily_limit, "모의 날짜의 남은 카드 한도가 부족합니다.", 409)
        return bank.preview(path, {**data, **snapshot, **benefit, "day": bank.day(), "balance": funding.balance,'sourceAccountId':source,'sourceAccount':account_view(bank,source),
                                 "remainingLimit": card.daily_limit-spent(bank)-data["amount"]})
    if path == "card-cancel-preview":
        row = payment(bank, data["id"])
        from .checking import owned as account_owned,view as account_view,PRIMARY
        source=row.body.get('sourceAccountId') or PRIMARY
        funding=account_owned(bank,source)
        return bank.preview(path, {**snapshot, "paymentId": row.id, "merchant": row.body["merchant"], "amount": row.amount,
                                  "netAmount":row.body.get('netAmount',row.amount),"discountAmount":row.body.get('discountAmount',0), "balance": funding.balance,'sourceAccountId':source,'sourceAccount':account_view(bank,source)})
    if path == "card-limit-preview":
        require(data["dailyLimit"] >= spent(bank), "오늘 사용한 금액보다 낮게 설정할 수 없습니다.", 409)
        require(data["dailyLimit"] != card.daily_limit, "현재 한도와 같습니다.")
        return bank.preview(path, {**snapshot, "previousLimit": card.daily_limit, "dailyLimit": data["dailyLimit"], "day": bank.day()})
    if path == "card-lost-preview":
        require(not card.body["lost"], "이미 분실 신고한 카드입니다.", 409)
    elif path == "card-replacement-preview":
        require(card.body["lost"] and card.body["replacement"] != "신청 중", "분실 신고 후 중복되지 않게 재발급을 신청해 주세요.", 409)
    else:
        require(card.body["lost"] and card.body["replacement"] == "신청 중", "재발급 신청 중인 고객을 선택해 주세요.", 409)
    return bank.preview(path, snapshot)


def confirm(bank, path, data, *, performed_by=None):
    from .checking import owned as account_owned,view as account_view,touch,PRIMARY
    owner = data["owner"]
    # Only the admin endpoint can act on another demo customer's replacement.
    require(owner == bank.owner or path == "card-reissue-confirm" and bank.role == "admin", "이 고객의 카드를 변경할 수 없습니다.", 403)
    card, account = profile(bank, owner), bank.account(owner)
    require(card.revision == data["cardRevision"] and account.version == data["accountVersion"], "카드나 계좌 상태가 바뀌었습니다. 다시 미리보기해 주세요.", 409)
    before = info(bank, owner)
    funding=account
    if path == "card-payment-confirm":
        from .card_products import quote
        from .retail_services import check_card_payment
        check_card_payment(card, data.get("channel", "store"), data["amount"])
        from .funding_accounts import source_id
        source=data.get('sourceAccountId') or PRIMARY
        require(source==source_id(bank,'card'),'카드 출금 계좌가 바뀌었습니다. 다시 확인해 주세요.',409)
        funding=account_owned(bank,source,owner=owner)
        benefit = quote(bank,data['amount'],data['category'])
        if 'netAmount' not in data:
            require(benefit['benefitContract']['id']=='CHECK-BASIC','상품이 바뀌었습니다. 결제를 다시 확인해 주세요.',409)
            data = {**data,**benefit}
        require(all(benefit[k]==data[k] for k in benefit),'할인 조건이 바뀌었습니다. 다시 미리보기해 주세요.',409)
        require(data["day"] == bank.day() and not account.locked and not card.body["lost"], "카드 상태나 모의 날짜가 변경되었습니다.", 409)
        require(funding.balance >= data["netAmount"] and spent(bank) + data["amount"] <= card.daily_limit, "잔액이나 카드 한도가 부족합니다.", 409)
        funding.balance -= data["netAmount"]
        identifier = uid()
        body = {"merchant": data["merchant"], "category": data["category"], "day": bank.day(),
                "mockDate": clock_date(bank).isoformat(), "status": "승인 완료", "at": stamp(),
                "cardNumberSuffix": demo_number(card)[-4:], "channel": data.get("channel", "store"),
                **benefit,'sourceAccountId':source,'sourceAccount':data.get('sourceAccount') or account_view(bank,source,owner=owner)}
        bank.s.add(CardPayment(id=identifier, owner=owner, amount=data["amount"], body=body))
        action = "가상 결제 승인"
        result = {"id": identifier, "amount": data["amount"], **body}
        note(bank, owner, data["merchant"] + " · 가상 카드 " + won(data["amount"]) + " 결제 승인 · 할인 "+won(data['discountAmount'])+' · 실제 출금 '+won(data['netAmount']))
    elif path == "card-cancel-confirm":
        row = payment(bank, data["paymentId"])
        source=row.body.get('sourceAccountId') or PRIMARY
        require(source==(data.get('sourceAccountId') or PRIMARY),'원 결제의 출금 계좌를 다시 확인해 주세요.',409)
        funding=account_owned(bank,source,owner=owner)
        funding.balance += row.body.get('netAmount',row.amount)
        row.body = {**row.body, "status": "취소 완료", "cancelledAt": stamp(), "cancelledDay": bank.day(), "cancelledMockDate": clock_date(bank).isoformat()}
        action = "가상 결제 취소"
        result = {"id": row.id, "amount": row.amount, **row.body}
        note(bank, owner, row.body["merchant"] + " · 가상 카드 " + won(row.amount) + " 취소 · 실제 출금액 "+won(row.body.get('netAmount',row.amount))+' 복구')
    elif path == "card-limit-confirm":
        require(data["day"] == bank.day() and data["dailyLimit"] >= spent(bank), "모의 날짜나 이용 금액이 바뀌었습니다.", 409)
        card.daily_limit = data["dailyLimit"]
        action, result = "일 한도 변경", {"dailyLimit": card.daily_limit}
    elif path == "card-lost-confirm":
        require(not card.body["lost"], "이미 분실 신고한 카드입니다.", 409)
        card.body = {**card.body, "lost": True}
        account.locked = True
        action, result = "분실 신고", {"lost": True, "locked": True}
        note(bank, owner, "가상 체크카드 분실 신고 · 결제 차단")
    elif path == "card-replacement-confirm":
        require(card.body["lost"] and card.body["replacement"] != "신청 중", "재발급 신청 상태를 확인해 주세요.", 409)
        card.body = {**card.body, "replacement": "신청 중"}
        action, result = "재발급 신청", {"replacement": "신청 중"}
    else:
        require(card.body["lost"] and card.body["replacement"] == "신청 중", "재발급 신청 상태를 확인해 주세요.", 409)
        card.body = {**card.body, "lost": False, "replacement": "발급 완료", "reissues": card.body["reissues"] + 1}
        account.locked = True
        action, result = "가상 재발급 처리", {"replacement": "발급 완료", "locked": True}
        note(bank, owner, "가상 체크카드 재발급 완료 · 사용하려면 카드 잠금 해제 필요")
    if path == "card-payment-confirm":
        from .alerts import evaluate
        evaluate(bank, owner, "card", data["netAmount"], funding.balance+data["netAmount"], funding.balance, "card:"+result["id"],account_id=source)
    card.revision += 1
    touch(bank,funding,owner=owner)
    bank.s.flush()
    audit(bank, owner, action, before, paymentId=result.get("id"), by=performed_by or bank.user.id)
    return result
