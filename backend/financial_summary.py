"""Read-only virtual account summaries and a deterministic registered-plan projection."""
import calendar
from datetime import date, datetime, timedelta

from .domain import SEOUL, stamp
from .ledger import entries
from .models import RecurringPlan, Schedule, TermDeposit, BillInvoice, SavingsGoal, GoalAutoPlan
from .recurring import base_date, clock_date, occurrence_date
from .savings_link import account_id as savings_account_id


def project(bank, horizon, event_limit=50):
    from .savings import installment_date, installment_interest, installment_maturity_bps

    end_day = bank.day() + horizon
    planned = []
    from .checking import listing, PRIMARY
    account_rows = listing(bank)['accounts']
    balances = {a['id']:a['balance'] for a in account_rows}
    for row in bank.rows(BillInvoice):
        if row.body['status']=='예약 중':
            due_day=(date.fromisoformat(row.body['scheduledDate'])-base_date(bank)).days
            if bank.day()<due_day<=end_day:
                planned.append({'sourceId':row.id,'kind':'bill','day':due_day,'name':row.body['name'],'amount':row.amount,'accountId':row.body['accountId'],'occurrence':1})
    goal_remaining = {g.id:max(0,g.target-g.balance) for g in bank.rows(SavingsGoal)}
    goal_held = sum(g.balance for g in bank.rows(SavingsGoal))
    for row in bank.rows(GoalAutoPlan):
        body = row.body
        if body['status'] != '진행 중': continue
        for index in range(body['processed'],body['totalRuns']):
            due = occurrence_date(body['firstDate'],'month',1,index)
            due_day = (due-base_date(bank)).days
            if bank.day()<due_day<=end_day:
                planned.append({'sourceId':row.goal_id,'kind':'goal-auto','day':due_day,'name':body['goalName']+' 자동모으기',
                                'amount':body['amount'],'accountId':body['accountId'],'occurrence':index+1})
    installments = {}
    for row in bank.rows(Schedule):
        if row.body["status"] == "예약 중" and bank.day() < row.body["day"] <= end_day:
            planned.append({"sourceId": row.id, "kind": "schedule", "day": row.body["day"], "name": row.body["recipient"], "amount": row.amount, "occurrence": 1,'accountId':row.body.get('sourceAccountId') or PRIMARY})
    for row in bank.rows(RecurringPlan):
        body = row.body
        if body["status"] != "진행 중":
            continue
        for index in range(body["processed"], body["totalRuns"]):
            due = occurrence_date(body["firstDate"], body["unit"], body["interval"], index-body["anchorRun"])
            day = (due - base_date(bank)).days
            if day > end_day:
                break
            if day > bank.day():
                planned.append({"sourceId": row.id, "kind": "recurring", "day": day, "name": body["recipient"], "amount": body["amount"], "occurrence": index+1,'accountId':body.get('sourceAccountId') or PRIMARY})
    for row in bank.rows(TermDeposit):
        body = row.body
        if body["status"] != "운용 중":
            continue
        if "payments" in body:
            installments[row.id] = {"payments": list(body["payments"]), "contract": body["contract"]}
            for index in range(len(body["payments"]), body["contract"]["months"]):
                day = (installment_date(body, index) - base_date(bank)).days
                if bank.day() < day <= end_day:
                    planned.append({"sourceId": row.id, "kind": "savings-installment", "day": day,
                                    "name": body["contract"]["name"]+" 납입", "amount": body["monthlyAmount"], "occurrence": index+1,'accountId':savings_account_id(body)})
        if bank.day() < body["maturityDay"] <= end_day:
            planned.append({"sourceId": row.id, "kind": "savings-maturity", "direction": "credit", "day": body["maturityDay"],
                            "name": body["contract"]["name"]+" 만기", "amount": row.principal+body["estimatedInterest"], "occurrence": 1,'accountId':savings_account_id(body)})
    planned.sort(key=lambda r: (r["day"], {"savings-maturity": -1, "schedule": 0, "recurring": 1, "savings-installment": 2, "bill":3,"goal-auto":4}[r["kind"]], r["sourceId"], r["occurrence"]))
    balance = bank.account().balance
    attempted_total = payable_total = failures = income = 0
    projected_events = []
    for entry in planned:
        if entry['kind']=='goal-auto':
            remaining=goal_remaining[entry['sourceId']]
            if not remaining: continue
            entry['amount']=min(entry['amount'],remaining)
        projected_events.append(entry)
        account_id=entry.setdefault('accountId',PRIMARY)
        balance=balances[account_id]
        due = base_date(bank)+timedelta(days=entry["day"])
        installment = installments.get(entry["sourceId"])
        if entry.get("direction") == "credit":
            if installment:
                payments = installment["payments"]
                bps = installment_maturity_bps(installment["contract"], payments)
                entry["amount"] = sum(payment["amount"] for payment in payments) + installment_interest(payments, bps, due)
            balance += entry["amount"]
            balances[account_id]=balance
            income += entry["amount"]
            entry.update(date=due.isoformat(), projectedStatus="만기 지급 예정", balanceAfter=balance)
            continue
        attempted_total += entry["amount"]
        available = balance >= entry["amount"]
        if available:
            balance -= entry["amount"]
            payable_total += entry["amount"]
            if entry['kind']=='goal-auto':
                goal_remaining[entry['sourceId']]-=entry['amount']
                goal_held+=entry['amount']
            if installment and entry["kind"] == "savings-installment":
                installment["payments"].append({"date": due.isoformat(), "amount": entry["amount"]})
        else:
            failures += 1
        entry.update(date=due.isoformat(), projectedStatus="실행 가능" if available else "잔액 부족 예상", balanceAfter=balance)
        balances[account_id]=balance
    return {"horizon": horizon, "clockDate": clock_date(bank).isoformat(), "endDate": (clock_date(bank)+timedelta(days=horizon)).isoformat(),
            "currentBalance": bank.account().balance, "projectedBalance": balances[PRIMARY], "attemptedTotal": attempted_total,
            "accountProjections":[{'id':a['id'],'name':a['name'],'currentBalance':a['balance'],'projectedBalance':balances[a['id']]} for a in account_rows],
            "projectedCheckingTotal":sum(balances.values()),
            "payableTotal": payable_total, "projectedIncomeTotal": income, "insufficientCount": failures, "projectedGoalHeldTotal":goal_held, "count": len(projected_events), "events": projected_events if event_limit is None else projected_events[:event_limit], "olderEventsOmitted": event_limit is not None and len(projected_events)>event_limit,
            "assumption": "계좌별 현재 잔액과 등록된 일정으로 계산합니다. 잔액 부족 회차를 건너뜁니다. 같은 날은 연결 계좌의 예적금 만기, 1회 예약, 반복 이체, 적금 납입, 선택 계좌의 예약 납부, 매달 자동모으기 순서입니다. 자동모으기는 목표 잔여액까지만 모으며 이후 회차를 중지합니다. 목표저축 월 권장액 자체는 자동 납입하지 않습니다."}


def summary(bank, data):
    today = datetime.now(SEOUL).date().replace(day=1)
    if data["period"] == "last-month":
        today = (today-timedelta(days=1)).replace(day=1)
    month = today.strftime("%Y-%m")
    rows = [r for r in entries(bank) if datetime.fromisoformat(r["at"].replace("Z", "+00:00")).astimezone(SEOUL).strftime("%Y-%m") == month]
    transfers = sum(r["amount"] for r in rows if r["kind"] == "transfer")
    charges = sum(r["amount"] for r in rows if r["kind"] == "card" and r["direction"] == "debit")
    refunds = sum(r["amount"] for r in rows if r["kind"] == "card" and r["direction"] == "credit")
    categories = {}
    merchants = {}
    for row in rows:
        if row["kind"] == "card":
            sign = 1 if row["direction"] == "debit" else -1
            categories[row["category"]] = categories.get(row["category"], 0) + sign*row["amount"]
            merchants[row["name"]] = merchants.get(row["name"], 0) + sign*row["amount"]
    return {"month": month, "asOf": stamp(), "version": bank.account().version, "dateBasis": "은행 기록 시각 · 한국 시간",
            "transferOut": transfers, "billPaid":sum(r['amount'] for r in rows if r['kind']=='bill'), "cardApproved": charges, "cardRefunded": refunds, "cardNet": charges-refunds,
            "transactionCount": len(rows), "categories": categories,
            "merchants": [{"name": name, "net": amount} for name, amount in sorted(merchants.items(), key=lambda item: (-item[1], item[0]))[:5]],
            "projection": project(bank, data["horizon"])}
