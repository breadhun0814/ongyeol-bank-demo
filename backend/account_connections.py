"""Read-only explanation of the same dependencies enforced before account closure."""
from .checking import PRIMARY, default_id, owned
from .savings_link import account_id as savings_account_id
from .models import BillInvoice, CardPayment, GoalAutoPlan, RecurringPlan, Schedule, TermDeposit
from .preferences import view as preferences


def review(bank, identifier):
    account = owned(bank, identifier, allow_closed=True)
    groups = []

    def add(code, label, message, action, items):
        items = sorted(items, key=lambda i: (i["name"], i["id"]))
        groups.append({"code": code, "label": label, "message": message, "action": action,
                       "count": len(items), "items": items[:20], "olderItemsOmitted": len(items)>20})

    def item(row, name, **extra):
        return {"id": row.id, "name": name, "status": row.body["status"], **extra}

    if identifier == PRIMARY:
        add("linked", "원래 연결 계좌", "기존 연결 계좌는 해지할 수 없습니다.", None, [{"id": identifier, "name": "원래 연결 계좌"}])
    if default_id(bank) == identifier:
        add("default", "기본 입출금계좌", "기본 계좌를 다른 계좌로 바꾼 뒤 해지해 주세요.", "page:입출금계좌 관리", [{"id": identifier, "name": "기본 계좌"}])
    if account.balance:
        add("balance", "남아 있는 잔액", "잔액을 다른 계좌로 옮긴 뒤 해지해 주세요.", "page:입출금계좌 관리", [{"id": identifier, "name": "가상 잔액", "amount": account.balance}])
    from .funding_accounts import SERVICES
    bindings = [{"id": key, "name": SERVICES[key]} for key, value in preferences(bank).get("paymentAccounts", {}).items() if value == identifier and key in SERVICES]
    if bindings:
        add("funding", "새 업무의 출금 연결", "출금 계좌 연결을 다른 계좌로 바꾼 뒤 해지해 주세요.", "page:출금 계좌 연결", bindings)
    from .extra_cards import listing as extra_cards
    cards = [{"id": card["id"], "name": card["name"], "status": "잠금" if card["locked"] else "이용 가능"}
             for card in extra_cards(bank) if card.get("status", "사용 중") == "사용 중" and card["accountId"] == identifier]
    if cards:
        add("extra-cards", "연결한 추가 체크카드", "추가 체크카드를 해지하거나 출금 계좌를 먼저 변경해 주세요.", "page:카드", cards)
    from .bill_connections import registry
    billers = [{"id": c["id"], "name": c["alias"], "status": c["status"]} for c in registry(bank)["items"] if c["status"] == "연결 중" and c["accountId"] == identifier]
    if billers:
        add("billers", "연결한 납부 기관", "납부 기관의 연결 계좌를 변경하거나 기관 연결을 해지한 뒤 계좌를 해지해 주세요.", "page:납부 기관 연결", billers)
    savings = [item(r, r.body["contract"]["name"], amount=r.principal, date=r.body["maturityDate"]) for r in bank.rows(TermDeposit) if r.body["status"] == "운용 중" and savings_account_id(r.body) == identifier]
    if savings:
        add("savings", "납입·만기금이 연결된 예적금", "예적금 계약 상세에서 납입·지급 계좌를 변경하거나 해지/만기 지급을 마친 뒤 계좌를 해지해 주세요.", "page:계좌", savings)
    refunds = [item(r, r.body["merchant"], amount=r.body.get("netAmount", r.amount)) for r in bank.rows(CardPayment) if r.body["status"] == "승인 완료" and r.body.get("sourceAccountId", PRIMARY) == identifier]
    if refunds:
        add("card-refunds", "취소 환급 계좌로 보존한 카드 기록", "이 계좌로 출금한 카드 결제의 취소 가능 기록이 남아 있어 해지할 수 없습니다.", "page:카드", refunds)
    bills = [item(r, r.body["name"], amount=r.amount, date=r.body["scheduledDate"]) for r in bank.rows(BillInvoice) if r.body["status"] == "예약 중" and r.body.get("accountId") == identifier]
    if bills:
        add("bills", "예약 납부", "이 계좌의 예약 납부를 취소한 뒤 해지해 주세요.", "page:납부", bills)
    schedules = [item(r, r.body["recipient"], amount=r.amount, day=r.body["day"]) for r in bank.rows(Schedule) if r.body["status"] == "예약 중" and (r.body.get("sourceAccountId") or PRIMARY) == identifier]
    if schedules:
        add("schedules", "1회 예약 이체", "이 계좌의 예약 이체를 취소한 뒤 해지해 주세요.", "transfer-tab:schedule", schedules)
    recurring = [item(r, r.body["recipient"], amount=r.body["amount"]) for r in bank.rows(RecurringPlan) if r.body["status"] == "진행 중" and (r.body.get("sourceAccountId") or PRIMARY) == identifier]
    if recurring:
        add("recurring", "반복 이체", "이 계좌의 반복 이체를 변경하거나 해지한 뒤 해지해 주세요.", "transfer-tab:recurring", recurring)
    automatic = [{"id": r.goal_id, "name": r.body["goalName"], "status": r.body["status"], "amount": r.body["amount"]} for r in bank.rows(GoalAutoPlan) if r.body["status"] == "진행 중" and r.body["accountId"] == identifier]
    if automatic:
        add("goal-auto", "매달 목표 자동모으기", "이 계좌의 매달 자동모으기를 변경하거나 중지한 뒤 해지해 주세요.", "page:목표저축", automatic)
    from .alerts import pending_for_close, view as alert_view
    alerts = [alert_view(r) for r in pending_for_close(bank, identifier)]
    closed = identifier != PRIMARY and account.body["status"] != "사용 중"
    return {"accountId": identifier, "accountVersion": bank.account().version, "isClosed": closed,
            "canClose": not closed and not groups, "blockingGroupCount": len(groups),
            "blockingItemCount": sum(g["count"] for g in groups), "groups": groups, "alertsToStop": alerts,
            "notice": "조회만으로 연결을 바꾸거나 해지하지 않습니다. 연결된 업무는 각각 확인해 변경·중지해야 합니다. 실제 해지 미리보기와 확정 시 최신 상태를 다시 확인합니다. 해지해도 완료 거래·승인/실행 이력은 보존합니다."}


def chat(bank, text):
    import re
    from .everyday_chat import account_id
    from .checking import view
    query = re.fullmatch(r'(.+?)\s+(?:연결\s*업무\s*(?:보여\s*줘|알려\s*줘)|해지\s*전\s*확인해\s*줘)', text)
    if not query:
        return None
    identifier = account_id(bank, query[1].strip())
    if not identifier:
        return {'text':'내 입출금계좌의 정확한 이름을 지정해 주세요. 예: 생활비 통장 해지 전 확인해줘. 조회로 해지하거나 연결을 바꾸지 않습니다.', 'everydayPage':'입출금계좌 관리'}
    result = review(bank, identifier)
    lines = [view(bank, identifier)['name']+' · '+('해지 미리보기 가능' if result['canClose'] else '해지 전 연결 업무 확인 필요')]
    lines += [g['label']+' '+str(g['count'])+'건 · '+g['message'] for g in result['groups']]
    if result['alertsToStop']:
        lines.append('해지 시 함께 중지할 맞춤 알림 '+str(len(result['alertsToStop']))+'개 · 발생 이력 보존')
    return {'text':'\n'.join(lines)+'\n'+result['notice'], 'everydayPage':'입출금계좌 관리'}
