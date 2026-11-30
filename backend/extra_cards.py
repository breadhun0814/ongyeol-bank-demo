"""Additional debit cards and card-scoped controls."""
import re

from .checking import owned, touch, view
from .domain import require, stamp, uid, won
from .models import CardPayment
from .recurring import clock_date


def listing(bank):
    from .cards import profile
    return profile(bank).body.get("extraCards", [])


def active(card):
    # Cards issued before closure support have no status field.
    return card.get("status", "사용 중") == "사용 중"


def selected(bank, identifier):
    card = next((card for card in listing(bank) if card["id"] == identifier), None)
    require(card, "내 체크카드에서 대상을 찾을 수 없습니다.", 404)
    require(active(card), "해지된 추가 카드입니다. 기존 결제와 환급 이력만 확인할 수 있습니다.", 409)
    return card


def preview(bank, operation, data):
    from .cards import profile
    card = selected(bank, data["id"]) if "id" in data else None
    account_id = card["accountId"] if operation in {"extra-card-pay-preview", "extra-card-close-preview"} else data["accountId"]
    account = owned(bank, account_id)
    if operation == "extra-card-pay-preview":
        require(not card["locked"] and data["amount"] <= card["limit"] and account.balance >= data["amount"],
                "카드 잠금, 한도 또는 계좌 잔액을 확인해 주세요.", 409)
    elif operation != "extra-card-close-preview":
        require(not any(item["name"] == data["name"] and item != card for item in listing(bank)),
                "같은 이름의 체크카드가 있습니다.", 409)
        require(card or sum(active(item) for item in listing(bank)) < 4, "사용 중인 추가 카드는 4장까지 발급합니다.", 409)
    return bank.preview(operation, {"fields": data, "card": card, "revision": profile(bank).revision,
                                    "accountVersion": account.version, "sourceAccount": view(bank, account_id)})


def confirm(bank, operation, data):
    from .cards import profile, audit, info
    profile_row = profile(bank)
    require(profile_row.revision == data["revision"], "카드 목록이 바뀌었습니다. 다시 확인해 주세요.", 409)
    fields = data["fields"]
    source = data["sourceAccount"]["id"]
    account = owned(bank, source)
    require(account.version == data["accountVersion"], "출금 계좌 상태가 바뀌었습니다.", 409)
    if operation == "extra-card-pay-confirm":
        card = selected(bank, fields["id"])
        require(not card["locked"] and fields["amount"] <= card["limit"] and account.balance >= fields["amount"],
                "카드 잠금, 한도 또는 계좌 잔액을 확인해 주세요.", 409)
        amount = fields["amount"]
        account.balance -= amount
        touch(bank, account)
        body = {"merchant": fields["merchant"], "category": "other", "day": bank.day(),
                "mockDate": clock_date(bank).isoformat(), "status": "승인 완료", "at": stamp(),
                "cardNumberSuffix": card["number"][-4:], "extraCardId": card["id"], "sourceAccountId": source,
                "sourceAccount": data["sourceAccount"], "netAmount": amount}
        payment = CardPayment(id=uid(), owner=bank.owner, amount=amount, body=body)
        bank.s.add(payment)
        from .alerts import evaluate
        evaluate(bank, bank.owner, "card", amount, account.balance+amount, account.balance, "card:"+payment.id, account_id=source)
        return {"id": payment.id, "amount": amount, **body}
    existing = listing(bank)
    before = info(bank) if operation == "extra-card-close-confirm" else None
    if operation == "extra-card-open-confirm":
        identifier = uid()
        card = {**fields, "id": identifier, "number": "OG-CARD-"+identifier[:18].upper(), "locked": False, "status": "사용 중"}
        updated = [*existing, card]
    elif operation == "extra-card-close-confirm":
        card = {**selected(bank, fields["id"]), "status": "해지 완료", "closedAt": stamp(),
                "closedMockDate": clock_date(bank).isoformat(), "closeReason": fields["reason"]}
        updated = [card if item["id"] == card["id"] else item for item in existing]
    else:
        card = {**selected(bank, fields["id"]), **fields}
        updated = [card if item["id"] == card["id"] else item for item in existing]
    profile_row.body = {**profile_row.body, "extraCards": updated}
    profile_row.revision += 1
    if operation == "extra-card-close-confirm":
        audit(bank, bank.owner, "추가 체크카드 해지", before, extraCardId=card["id"], reason=fields["reason"])
        bank.notify(bank.owner, card["name"]+" 추가 카드 해지 · 기존 결제 취소·환급 이력은 보존합니다.")
    return card


def chat(bank, text):
    if re.fullmatch(r"(?:내\s*)?(?:체크)?카드\s*목록\s*(?:보여\s*줘|조회|확인)", text):
        descriptions = [card["name"]+" · 끝자리 "+card["number"][-4:]+" · "+("해지 완료" if not active(card) else "잠금" if card["locked"] else "이용 가능")
                        +" · 1회 한도 "+won(card["limit"])+" · "+view(bank, card["accountId"], allow_closed=True)["name"]
                        for card in listing(bank)]
        return {"text": "기존 체크카드\n"+"\n".join(descriptions), "everydayPage": "카드"}
    close = re.fullmatch(r'(?:["“]([^"”]{1,40})["”]|([^"”\s]{1,38}카드))(?:만|을|를)?\s*해지해\s*줘', text)
    if close:
        cards = [card for card in listing(bank) if card["name"] == (close[1] or close[2])]
        if len(cards) != 1:
            return {"text": "내 추가 카드 이름을 따옴표 안에 정확히 지정해 주세요.", "everydayPage": "카드"}
        if not active(cards[0]):
            return {"text": "이미 해지된 추가 카드입니다. 기존 결제와 환급 이력은 보존합니다.", "everydayPage": "카드"}
        from .everyday_chat import request
        return request("extra-card-close-preview", {"id": cards[0]["id"], "reason": "상담에서 명시 요청 · "+text},
                       "추가 카드 해지를 별도로 승인해 주세요. 기존 결제는 취소되지 않으며 환급은 원 결제 계좌를 유지합니다.", "카드")
    match = re.fullmatch(r'(?:["“]([^"”]{1,40})["”]|([^"”\s]{1,38}카드))(?:만|을|를)?\s*(잠가|잠금 해제해)\s*줘', text)
    if match:
        cards = [card for card in listing(bank) if card["name"] == (match[1] or match[2])]
        if len(cards) != 1:
            return {"text": "잠금 대상을 따옴표 안에 정확히 지정해 주세요.", "everydayPage": "카드"}
        card = cards[0]
        if not active(card):
            return {"text": "해지된 추가 카드는 잠금 상태를 변경할 수 없습니다. 기존 이력만 확인할 수 있습니다.", "everydayPage": "카드"}
        from .everyday_chat import request
        return request("extra-card-update-preview", {key: card[key] for key in ("id", "name", "accountId", "limit")}
                       | {"locked": match[3] == "잠가"}, "선택한 카드 상태를 확인해 주세요.", "카드")
    return None
