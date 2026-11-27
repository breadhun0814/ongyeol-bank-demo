"""Demo recurring transfers. One occurrence is attempted once, in the clock transaction."""
import calendar
from datetime import date, timedelta

from sqlalchemy import select

from .domain import require, stamp, uid
from .models import Meta, RecurringChange, RecurringExecution, RecurringPlan, Schedule


def base_date(bank):
    return date.fromisoformat(bank.s.get(Meta, "clock").body["baseDate"])


def clock_date(bank):
    return base_date(bank) + timedelta(days=bank.day())


def occurrence_date(anchor, unit, interval, offset):
    anchor = date.fromisoformat(anchor)
    if unit in {"day", "week"}:
        return anchor + timedelta(days=interval * offset * (7 if unit == "week" else 1))
    months = anchor.year * 12 + anchor.month - 1 + interval * offset
    year, month0 = divmod(months, 12)
    month = month0 + 1
    return date(year, month, min(anchor.day, calendar.monthrange(year, month)[1]))


def next_date(body):
    return occurrence_date(body["firstDate"], body["unit"], body["interval"], body["processed"] - body["anchorRun"])


def view(plan):
    body = plan.body
    return {"id": plan.id, "revision": plan.revision, **body,
            "remainingRuns": body["totalRuns"] - body["processed"],
            "nextDate": next_date(body).isoformat() if body["status"] == "진행 중" else None}


def owned(bank, plan_id):
    plan = bank.s.get(RecurringPlan, plan_id)
    require(plan and plan.owner == bank.owner, "반복 이체를 찾을 수 없습니다.", 404)
    return plan


def active(bank, plan_id):
    plan = owned(bank, plan_id)
    require(plan.body["status"] == "진행 중", "종료된 반복 이체는 변경할 수 없습니다.", 409)
    return plan


def parameters(bank, data):
    try:
        first = date.fromisoformat(data["firstDate"])
    except ValueError:
        require(False, "첫 실행 날짜를 확인해 주세요.")
    require(1 <= (first - clock_date(bank)).days <= 365, "첫 실행일은 모의 날짜 다음 날부터 365일 이내여야 합니다.", 409)
    # Bound every future date before a plan is accepted.
    occurrence_date(data["firstDate"], data["unit"], data["interval"], data["remainingRuns"] - 1)
    from .checking import view, PRIMARY
    from .funding_accounts import source_id
    source=data.get('sourceAccountId') or source_id(bank,'recurring')
    return {**{k: data[k] for k in ("recipient", "amount", "unit", "interval", "firstDate", "remainingRuns")},
            'sourceAccountId':source,'sourceAccount':view(bank,source)}


def audit(bank, plan, action, before):
    bank.s.add(RecurringChange(plan_id=plan.id, body={"action": action, "by": bank.user.id,
                 "at": stamp(), "before": before, "after": view(plan)}))


def route(bank, path, data):
    if path == "recurring-history":
        plan = owned(bank, data["planId"])
        query = select(RecurringExecution).where(RecurringExecution.plan_id == plan.id)
        if data.get("beforeOccurrence"):
            query = query.where(RecurringExecution.occurrence < data["beforeOccurrence"])
        rows = list(bank.s.scalars(query.order_by(RecurringExecution.occurrence.desc()).limit(51)))
        changes = list(bank.s.scalars(select(RecurringChange).where(RecurringChange.plan_id == plan.id).order_by(RecurringChange.sequence.desc()).limit(51)))
        return {"plan": view(plan), "executions": [{"id": r.id, "occurrence": r.occurrence, **r.body} for r in rows[:50]],
                "beforeOccurrence": rows[49].occurrence if len(rows) > 50 else None,
                "changes": [r.body for r in changes[:50]], "olderChangesOmitted": len(changes) > 50}
    if path == "recurring-preview":
        params = parameters(bank, data)
        require(sum(p.body["status"] == "진행 중" for p in bank.rows(RecurringPlan)) < 30, "진행 중인 반복 이체는 30개까지 등록할 수 있습니다.", 409)
        return bank.preview(path, {**params, "estimatedTotal": params["amount"] * params["remainingRuns"]})
    plan = active(bank, data["planId"])
    snapshot = {"planId": plan.id, "revision": plan.revision, "processed": plan.body["processed"], "previous": view(plan)}
    if path == "recurring-update-preview":
        params = parameters(bank, {**data,'sourceAccountId':data.get('sourceAccountId') or plan.body.get('sourceAccountId')})
        return bank.preview(path, {**params, **snapshot, "estimatedTotal": params["amount"] * params["remainingRuns"]})
    return bank.preview(path, snapshot)


def confirm(bank, path, data):
    if path == "recurring-confirm":
        params = parameters(bank, {**data,'sourceAccountId':data.get('sourceAccountId') or 'DEMO-CHECKING'})
        require(sum(p.body["status"] == "진행 중" for p in bank.rows(RecurringPlan)) < 30, "진행 중인 반복 이체는 30개까지 등록할 수 있습니다.", 409)
        plan = RecurringPlan(id=uid(), owner=bank.owner, revision=1,
                             body={**{k: v for k, v in params.items() if k != "remainingRuns"}, "anchorRun": 0,
                                   "totalRuns": params["remainingRuns"], "processed": 0, "status": "진행 중", "createdAt": stamp()})
        bank.s.add(plan)
        bank.s.flush()
        audit(bank, plan, "등록", None)
    else:
        plan = active(bank, data["planId"])
        require(plan.revision == data["revision"] and plan.body["processed"] == data["processed"],
                "반복 이체 상태가 바뀌었습니다. 미리보기를 다시 생성해 주세요.", 409)
        before = view(plan)
        if path == "recurring-update-confirm":
            params = parameters(bank, {**data,'sourceAccountId':data.get('sourceAccountId') or plan.body.get('sourceAccountId') or 'DEMO-CHECKING'})
            plan.body = {**plan.body, **{k: v for k, v in params.items() if k != "remainingRuns"},
                         "anchorRun": plan.body["processed"], "totalRuns": plan.body["processed"] + params["remainingRuns"]}
            action = "변경"
        else:
            plan.body = {**plan.body, "status": "해지 완료"}
            action = "해지"
        plan.revision += 1
        audit(bank, plan, action, before)
    return view(plan)


def advance(bank, day):
    """Chronological order; one-off schedules precede recurring plans on equal dates."""
    schedules = [r for r in bank.s.scalars(select(Schedule)) if r.body["status"] == "예약 중" and r.body["day"] <= day]
    plans = [r for r in bank.s.scalars(select(RecurringPlan)) if r.body["status"] == "진행 중"]
    from .models import TermDeposit
    from .savings import installment_date, pay_installment, payout
    deposits = [row for row in bank.s.scalars(select(TermDeposit)) if row.body["status"] == "운용 중"]
    from .models import BillInvoice
    from .bill_payments import execute_scheduled
    bills = [r for r in bank.s.scalars(select(BillInvoice)) if r.body['status']=='예약 중' and (date.fromisoformat(r.body['scheduledDate'])-base_date(bank)).days <= day]
    from .goal_automatic import next_date as goal_next, execute as goal_execute
    from .models import GoalAutoPlan
    goal_plans = [r for r in bank.s.scalars(select(GoalAutoPlan)) if r.body["status"]=="진행 중"]
    while True:
        due = [(r.body["day"], 0, r.id, r) for r in schedules]
        due += [((date.fromisoformat(r.body['scheduledDate'])-base_date(bank)).days, 3, r.id, r) for r in bills]
        due += [(r.body["maturityDay"], -1, r.id, r) for r in deposits if r.body["maturityDay"] <= day]
        for deposit in deposits:
            payments = deposit.body.get("payments")
            if payments is not None and len(payments) < deposit.body["contract"]["months"]:
                installment_day = (installment_date(deposit.body, len(payments)) - base_date(bank)).days
                if installment_day <= day:
                    due.append((installment_day, 2, deposit.id, deposit))
        due += [((next_date(p.body) - base_date(bank)).days, 1, p.id, p) for p in plans if (next_date(p.body) - base_date(bank)).days <= day]
        due += [((goal_next(r.body)-base_date(bank)).days,4,r.goal_id,r) for r in goal_plans if r.body["status"]=="진행 중" and (goal_next(r.body)-base_date(bank)).days<=day]
        if not due:
            break
        due_day, kind, _, row = min(due, key=lambda item: item[:3])
        if kind == 4:
            goal_execute(bank,row,base_date(bank)+timedelta(days=due_day))
            continue
        if kind == 3:
            execute_scheduled(bank,row,base_date(bank)+timedelta(days=due_day))
            bills.remove(row)
            continue
        if kind == -1:
            payout(bank, row, date.fromisoformat(row.body["maturityDate"]), automatic=True)
            deposits.remove(row)
            continue
        if kind == 2:
            pay_installment(bank, row, base_date(bank) + timedelta(days=due_day))
            continue
        from .checking import owned, view as account_view, PRIMARY
        source=row.body.get('sourceAccountId') or PRIMARY
        if kind == 0 and row.body.get("internal"):
            from .next_banking import run_schedule
            entry, status = run_schedule(bank, row, {"amount": row.amount, "sourceAccountId": source,
                "transferType": "scheduled", "mockDate": (base_date(bank)+timedelta(days=due_day)).isoformat()})
            row.body = {**row.body, "status": status, **({"transferId": entry["id"]} if entry else {})}
            schedules.remove(row)
            continue
        params = {"recipient": row.body["recipient"], "amount": row.amount if kind == 0 else row.body["amount"], 'sourceAccountId':source,
                  'sourceAccount':account_view(bank,source,owner=row.owner),
                  'transferType':'scheduled','mockDate':(base_date(bank)+timedelta(days=due_day)).isoformat()}
        success = owned(bank,source,owner=row.owner).balance >= params["amount"]
        entry = bank.execute_transfer(params, row.owner) if success else None
        status = "처리 완료" if success else "실패 · 잔액 부족"
        if not success:
            bank.notify(row.owner, params["recipient"] + "님 예약 이체 실패 · 잔액 부족")
        if kind == 0:
            row.body = {**row.body, "status": status, **({"transferId": entry["id"]} if entry else {})}
            schedules.remove(row)
        else:
            processed = row.body["processed"] + 1
            bank.s.add(RecurringExecution(id=uid(), plan_id=row.id, occurrence=processed,
                         body={**params, "dueDay": due_day, "dueDate": (base_date(bank) + timedelta(days=due_day)).isoformat(),
                               "status": status, "transferId": entry["id"] if entry else None,
                               "revision": row.revision, "at": stamp()}))
            row.body = {**row.body, "processed": processed, "status": "완료" if processed == row.body["totalRuns"] else "진행 중"}
            row.revision += 1
            if row.body["status"] != "진행 중":
                plans.remove(row)
