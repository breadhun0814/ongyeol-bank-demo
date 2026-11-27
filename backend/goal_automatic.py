"""Explicit monthly goal contributions, immutable approvals and one attempt per month."""
from datetime import date

from sqlalchemy import select

from .checking import cash_entry, owned as account_owned, same_state, touch, view as account_view
from .domain import require, stamp, uid, won
from .models import GoalAutoEvent, GoalAutoPlan, SavingsGoal, User
from .recurring import clock_date, occurrence_date

NOTICE = "매달 자동모으기는 모의 날짜에만 실행합니다. 등록 시 출금하거나 잔액을 묶지 않습니다. 선택한 계좌에서 월 1회 시도하며 잔액 부족 회차는 재시도하지 않습니다. 마지막에는 목표까지 남은 금액만 모으고 종료합니다. 목표액·목표일을 바꾸면 중지하고 새 승인을 받습니다."
ACTIVE = "진행 중"


def next_date(body):
    return occurrence_date(body["firstDate"], "month", 1, body["processed"])


def view(row):
    if row is None:
        return None
    body = row.body
    return {"goalId": row.goal_id, "revision": row.revision, **body,
            "nextDate": next_date(body).isoformat() if body["status"] == ACTIVE else None,
            "remainingRuns": body["totalRuns"]-body["processed"]}


def event(bank, row, kind, *, event_key=None, **details):
    bank.s.add(GoalAutoEvent(goal_id=row.goal_id, owner=row.owner, event_key=event_key or uid(),
                            body={"kind": kind, "at": stamp(), "plan": view(row), **details}))


def suspend(bank, goal, reason, status="재확인 필요"):
    row = bank.s.get(GoalAutoPlan, goal.id)
    if row and row.body["status"] == ACTIVE:
        before = view(row)
        row.body = {**row.body, "status": status, "stopReason": reason, "stoppedAt": stamp()}
        row.revision += 1
        event(bank, row, "자동 중지", previous=before, reason=reason)
        bank.notify(bank.owner, goal.body["name"]+" 자동모으기 "+status+" · "+reason)


def validate(bank, goal, data):
    require(goal.body["status"] != "종료" and goal.balance < goal.target, "아직 달성하지 않은 목표에 등록해 주세요.", 409)
    account_owned(bank, data["accountId"])
    try:
        first = date.fromisoformat(data["firstDate"])
    except ValueError:
        require(False, "실제 존재하는 첫 모으기 날짜를 선택해 주세요.")
    require(1 <= (first-clock_date(bank)).days <= 365, "첫 모으기는 모의 날짜 다음 날부터 365일 이내로 선택해 주세요.")
    last = occurrence_date(data["firstDate"], "month", 1, data["remainingRuns"]-1)
    require(last <= date.fromisoformat(goal.body["targetDate"]), "마지막 모으기가 목표일을 넘습니다. 첫 날짜나 횟수를 조정해 주세요.")
    return last.isoformat()


def route(bank, path, data):
    from .goals import owned, view as goal_view
    goal = owned(bank, data["id"], allow_closed=path == "goal-auto-history")
    row = bank.s.get(GoalAutoPlan, goal.id)
    if path == "goal-auto-history":
        query = select(GoalAutoEvent).where(GoalAutoEvent.owner == bank.owner, GoalAutoEvent.goal_id == goal.id)
        if data["beforeSequence"] is not None:
            query = query.where(GoalAutoEvent.sequence < data["beforeSequence"])
        rows = list(bank.s.scalars(query.order_by(GoalAutoEvent.sequence.desc()).limit(51)))
        return {"items": [{"sequence": r.sequence, **r.body} for r in rows[:50]],
                "nextBeforeSequence": rows[49].sequence if len(rows) > 50 else None, "notice": NOTICE}
    require((row.revision if row else 0) == data["revision"], "자동모으기 조건이 바뀌었습니다. 다시 확인해 주세요.", 409)
    payload = {"goal": goal_view(bank, goal), "goalRevision": goal.revision, "previousPlan": view(row),
               "planRevision": row.revision if row else 0, "accountVersion": bank.account().version,
               "clockDate": clock_date(bank).isoformat(), "reason": data["reason"], "notice": NOTICE}
    if path == "goal-auto-stop-preview":
        require(row and row.body["status"] in {ACTIVE, "재확인 필요"}, "중지할 자동모으기가 없습니다.", 409)
    else:
        last = validate(bank, goal, data)
        payload.update({k: data[k] for k in ("accountId", "amount", "firstDate", "remainingRuns")},
                       lastDate=last, maximumTotal=data["amount"]*data["remainingRuns"],
                       sourceAccount=account_view(bank, data["accountId"]))
    return bank.preview(path, payload)


def confirm(bank, path, data):
    from .goals import owned, view as goal_view
    same_state(bank, data)
    require(data["clockDate"] == clock_date(bank).isoformat(), "모의 날짜가 바뀌었습니다. 다시 미리보기해 주세요.", 409)
    goal = owned(bank, data["goal"]["id"])
    row = bank.s.get(GoalAutoPlan, goal.id)
    require(goal.revision == data["goalRevision"] and (row.revision if row else 0) == data["planRevision"],
            "목표나 자동모으기 조건이 바뀌었습니다. 다시 확인해 주세요.", 409)
    before = view(row)
    if path == "goal-auto-stop-confirm":
        require(row and row.body["status"] in {ACTIVE, "재확인 필요"}, "자동모으기 상태가 바뀌었습니다.", 409)
        row.body = {**row.body, "status": "중지", "stopReason": data["reason"], "stoppedAt": stamp()}
        row.revision += 1
        kind = "중지"
    else:
        validate(bank, goal, data)
        body = {"configId": uid(), "status": ACTIVE, "accountId": data["accountId"], "sourceAccount": data["sourceAccount"],
                "amount": data["amount"], "firstDate": data["firstDate"], "totalRuns": data["remainingRuns"], "processed": 0,
                "approvedTarget": goal.target, "approvedTargetDate": goal.body["targetDate"], "goalName": goal.body["name"],
                "createdAt": stamp(), "reason": data["reason"], "approvedBy": bank.user.id}
        if row:
            row.body = body
            row.revision += 1
        else:
            row = GoalAutoPlan(goal_id=goal.id, owner=bank.owner, revision=1, body=body)
            bank.s.add(row)
        kind = "변경" if before else "등록"
    event(bank, row, kind, previous=before, reason=data["reason"])
    touch(bank)
    bank.s.flush()
    return {"goal": goal_view(bank, goal), "automatic": view(row), "notice": NOTICE}


def execute(bank, row, due):
    """Called in the same writer transaction as clock advancement and cash ledger."""
    actor = type(bank)(bank.s, bank.s.scalar(select(User).where(User.owner == row.owner, User.role == "personal")))
    goal = bank.s.get(SavingsGoal, row.goal_id)
    body = row.body
    if body["status"] != ACTIVE:
        return
    if goal.body["status"] == "종료" or goal.target != body["approvedTarget"] or goal.body["targetDate"] != body["approvedTargetDate"]:
        suspend(actor, goal, "승인한 목표 조건이 변경됐습니다.")
        return
    if goal.balance >= goal.target:
        suspend(actor, goal, "목표 금액을 모두 모았습니다.", "목표 달성 종료")
        return
    account = account_owned(actor, body["accountId"])
    amount = min(body["amount"], goal.target-goal.balance)
    before = goal.balance
    success = account.balance >= amount
    entry = None
    if success:
        account.balance -= amount
        goal.balance += amount
        goal.revision += 1
        achieved = goal.balance >= goal.target
        goal.body = {**goal.body, "status": "달성" if achieved else "진행 중",
                     **({"achievedAt": stamp()} if achieved and not goal.body.get("achievedAt") else {})}
        entry = cash_entry(actor, body["accountId"], amount, "debit", "goal", goal.body["name"]+" · 매달 자동모으기", uid(),
                           goalId=goal.id, goalBefore=before, goalAfter=goal.balance, accountSnapshot=body["sourceAccount"],
                           automatic=True, configId=body["configId"], occurrence=body["processed"]+1, mockDate=due.isoformat())
    processed = body["processed"]+1
    status = "목표 달성 종료" if goal.balance >= goal.target else "횟수 완료" if processed == body["totalRuns"] else ACTIVE
    row.body = {**body, "processed": processed, "status": status,
                "lastResult": {"date": due.isoformat(), "amount": amount, "status": "모으기 완료" if success else "잔액 부족 · 재시도 없음"}}
    row.revision += 1
    event(actor, row, "실행", event_key=body["configId"]+":"+str(processed), date=due.isoformat(), amount=amount,
          status="모으기 완료" if success else "잔액 부족 · 재시도 없음", occurrence=processed,
          entryId=entry.id if entry else None, goalBefore=before, goalAfter=goal.balance,
          sourceBalanceAfter=account.balance)
    touch(actor, account) if success else touch(actor)
    actor.notify(actor.owner, goal.body["name"]+" 자동모으기 · "+(won(amount)+" 모으기 완료" if success else "잔액 부족 · 해당 회차 재시도 없음")+
                 (" · 목표 달성" if goal.balance >= goal.target else ""))
