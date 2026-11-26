"""Additional checking balances; the original account remains the linked account."""
import hashlib

from .domain import require, stamp, uid
from .models import AccountPreference, BillInvoice, CashEntry, CheckingAccount
from .preferences import view as preferences
from .recurring import clock_date

PRIMARY = "DEMO-CHECKING"
LINK_NOTICE = "예약·반복 이체와 예적금은 승인한 계좌를 유지합니다. 출금 계좌 연결에서 카드의 다음 결제와 새로 등록할 업무의 계좌를 선택할 수 있습니다. 기본 계좌 변경은 이미 등록한 업무의 계좌를 바꾸지 않습니다."


def default_id(bank):
    return preferences(bank).get("defaultCheckingId", PRIMARY)


def owned(bank, identifier=PRIMARY, allow_closed=False, owner=None):
    owner = owner or bank.owner
    if identifier == PRIMARY:
        row = bank.account(owner)
    else:
        row = bank.s.get(CheckingAccount, identifier)
        require(row and row.owner == owner, "이 고객의 입출금계좌를 찾을 수 없습니다.", 404)
        require(allow_closed or row.body["status"] == "사용 중", "해지한 계좌입니다. 다른 계좌를 선택해 주세요.", 409)
    require(row, "입출금계좌를 찾을 수 없습니다.", 404)
    return row


def view(bank, identifier=PRIMARY, allow_closed=False, owner=None):
    owner = owner or bank.owner
    row = owned(bank, identifier, allow_closed, owner)
    from .account_services import number
    primary = identifier == PRIMARY
    return {"id": identifier, "name": preferences(bank,owner)["accountAlias"] if primary else row.body["name"],
            "balance": row.balance, "revision": row.version, "status": "사용 중" if primary else row.body["status"],
            "number": number(owner) if primary else "OG-DEMO-"+hashlib.sha256((owner+identifier).encode()).hexdigest()[:10].upper(),
            "isLinked": primary, "isDefault": identifier == preferences(bank,owner).get('defaultCheckingId',PRIMARY),
            "openedAt": None if primary else row.body["openedAt"]}


def listing(bank):
    rows = [view(bank)] + [view(bank, row.id, True) for row in sorted(bank.rows(CheckingAccount), key=lambda r: (r.body["openedAt"], r.id))]
    return {"accounts": rows, "defaultAccountId": default_id(bank), "linkedAccountId": PRIMARY,
            "totalBalance": sum(row["balance"] for row in rows), "notice": LINK_NOTICE}


def touch(bank, *rows, owner=None):
    seen = set()
    for row in (bank.account(owner), *rows):
        if id(row) not in seen:
            row.version += 1
            seen.add(id(row))


def cash_entry(bank, account_id, amount, direction, kind, name, group_id, **extra):
    row = CashEntry(id=uid(), owner=bank.owner, amount=amount,
                    body={"accountId": account_id, "direction": direction, "kind": kind, "name": name,
                          "groupId": group_id, "at": stamp(), "mockDate": clock_date(bank).isoformat(),
                          "status": "처리 완료", **extra})
    bank.s.add(row)
    if direction=='debit':
        from .alerts import evaluate
        account=owned(bank,account_id)
        evaluate(bank,bank.owner,kind,amount,account.balance+amount,account.balance,'cash:'+row.id,account_id=account_id)
    return row


def same_state(bank, data):
    require(bank.account().version == data["accountVersion"], "계좌 상태가 변경됐습니다. 다시 미리보기해 주세요.", 409)


def validate_name(bank, name, excluding=None):
    require(not any(row["name"] == name and row["id"] != excluding and row["status"] == "사용 중" for row in listing(bank)["accounts"]), "이미 사용 중인 계좌 이름입니다.", 409)


def closable(bank, identifier):
    require(identifier != PRIMARY, "기존 연결 계좌는 해지할 수 없습니다.", 409)
    row = owned(bank, identifier)
    require(default_id(bank) != identifier, "기본 계좌를 다른 계좌로 바꾼 뒤 해지해 주세요.", 409)
    require(row.balance == 0, "잔액을 다른 계좌로 옮긴 뒤 해지해 주세요.", 409)
    require(identifier not in preferences(bank).get('paymentAccounts',{}).values(),'출금 계좌 연결을 다른 계좌로 바꾼 뒤 해지해 주세요.',409)
    from .bill_connections import registry as bill_registry
    require(not any(c['status']=='연결 중' and c['accountId']==identifier for c in bill_registry(bank)['items']),'납부 기관의 연결 계좌를 변경하거나 기관 연결을 해지한 뒤 계좌를 해지해 주세요.',409)
    from .models import TermDeposit,CardPayment
    require(not any(r.body.get('status')=='운용 중' and r.body.get('sourceAccountId',PRIMARY)==identifier for r in bank.rows(TermDeposit)), '이 계좌에 연결된 예적금의 해지/만기 지급을 마친 뒤 계좌를 해지해 주세요.',409)
    require(not any(r.body.get('status')=='승인 완료' and r.body.get('sourceAccountId',PRIMARY)==identifier for r in bank.rows(CardPayment)), '이 계좌로 출금한 카드 결제의 취소 가능 기록이 남아 있어 해지할 수 없습니다.',409)
    require(not any(b.body.get("status") == "예약 중" and b.body.get("accountId") == identifier for b in bank.rows(BillInvoice)), "이 계좌의 예약 납부를 취소한 뒤 해지해 주세요.", 409)
    from .models import Schedule, RecurringPlan
    require(not any(r.body.get('status')=='예약 중' and r.body.get('sourceAccountId',PRIMARY)==identifier for r in bank.rows(Schedule)), '이 계좌의 예약 이체를 취소한 뒤 해지해 주세요.',409)
    require(not any(r.body.get('status')=='진행 중' and r.body.get('sourceAccountId',PRIMARY)==identifier for r in bank.rows(RecurringPlan)), '이 계좌의 반복 이체를 변경하거나 해지한 뒤 계좌를 해지해 주세요.',409)
    return row


def route(bank, path, data):
    if path == "checking-list":
        return listing(bank)
    if path == "checking-detail":
        account = view(bank, data["id"], True)
        from .ledger import search
        return {"account": account, "ledger": search(bank, {"accountId": data["id"]}), "notice": LINK_NOTICE}
    if path == "checking-rename":
        require(data["id"] != PRIMARY, "연결 계좌의 이름은 계좌 상세에서 변경해 주세요.")
        row = owned(bank, data["id"])
        require(row.version == data["revision"], "계좌 이름이 변경됐습니다. 다시 확인해 주세요.", 409)
        validate_name(bank, data["name"], row.id)
        row.body = {**row.body, "name": data["name"]}
        touch(bank, row)
        return view(bank, row.id)
    if path == "own-move-preview":
        require(data["fromAccountId"] != data["toAccountId"], "서로 다른 출금·입금 계좌를 선택해 주세요.")
        source, destination = (owned(bank, data[k]) for k in ("fromAccountId", "toAccountId"))
        require(source.balance >= data["amount"], "출금 계좌의 가상 잔액이 부족합니다.", 409)
        payload = {**data, "fromAccount": view(bank, data["fromAccountId"]), "toAccount": view(bank, data["toAccountId"]),
                   "fromBalanceAfter": source.balance-data["amount"], "toBalanceAfter": destination.balance+data["amount"]}
    elif path == "checking-open-preview":
        require(sum(a["status"] == "사용 중" for a in listing(bank)["accounts"]) < 5, "사용 중인 입출금계좌는 연결 계좌 포함 5개까지입니다.", 409)
        validate_name(bank, data["name"])
        payload = {**data, "initialBalance": 0}
    elif path == "checking-default-preview":
        payload = {"account": view(bank, data["id"]), "previousId": default_id(bank)}
        require(data["id"] != default_id(bank), "이미 기본 계좌입니다.", 409)
    else:
        closable(bank, data["id"])
        from .alerts import pending_for_close,view as alert_view
        payload = {"account": view(bank, data["id"]),'alertRules':[alert_view(r) for r in pending_for_close(bank,data['id'])]}
    return bank.preview(path, {**payload, "accountVersion": bank.account().version, "notice": LINK_NOTICE})


def confirm(bank, path, data):
    same_state(bank, data)
    if path == "checking-open-confirm":
        require(sum(a["status"] == "사용 중" for a in listing(bank)["accounts"]) < 5, "계좌 수를 다시 확인해 주세요.", 409)
        validate_name(bank, data["name"])
        row = CheckingAccount(id=uid(), owner=bank.owner, balance=0, version=1,
                              body={"name": data["name"], "status": "사용 중", "openedAt": stamp()})
        bank.s.add(row)
        touch(bank)
        bank.s.flush()
        return view(bank, row.id)
    if path == "checking-default-confirm":
        identifier = data["account"]["id"]
        owned(bank, identifier)
        pref = bank.s.get(AccountPreference, bank.owner)
        body = {**preferences(bank), "defaultCheckingId": identifier}
        if pref: pref.body = body
        else: bank.s.add(AccountPreference(owner=bank.owner, body=body))
        touch(bank)
        return {"defaultAccountId": identifier}
    if path == "checking-close-confirm":
        row = closable(bank, data["account"]["id"])
        from .alerts import disable_for_closed
        disabled=disable_for_closed(bank,row.id)
        row.body = {**row.body, "status": "해지 완료", "closedAt": stamp()}
        touch(bank, row)
        return {**view(bank, row.id, True),'disabledAlertIds':disabled}
    source, destination = (owned(bank, data[k]) for k in ("fromAccountId", "toAccountId"))
    require(source.version == data["fromAccount"]["revision"] and destination.version == data["toAccount"]["revision"], "계좌 잔액이 바뀌었습니다. 다시 확인해 주세요.", 409)
    require(source.balance >= data["amount"], "출금 계좌의 가상 잔액이 부족합니다.", 409)
    source.balance -= data["amount"]
    destination.balance += data["amount"]
    touch(bank, source, destination)
    group = uid()
    for identifier, direction, other in [(data["fromAccountId"], "debit", data["toAccount"]), (data["toAccountId"], "credit", data["fromAccount"])]:
        cash_entry(bank, identifier, data["amount"], direction, "own", "내 계좌 이동 · "+other["name"], group,
                   memo=data["memo"], counterpartyId=other["id"], counterpartyName=other["name"],
                   fromAccount=data["fromAccount"], toAccount=data["toAccount"])
    bank.notify(bank.owner, "내 계좌 이동 완료 · "+data["fromAccount"]["name"]+" → "+data["toAccount"]["name"])
    return {"id": group, "amount": data["amount"], "fromAccount": view(bank, data["fromAccountId"]), "toAccount": view(bank, data["toAccountId"])}
