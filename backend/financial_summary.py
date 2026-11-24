"""Read-only virtual account summaries and a deterministic registered-plan projection."""
import calendar
from datetime import date, datetime, timedelta

from .domain import SEOUL, stamp
from .ledger import entries
from .models import RecurringPlan, Schedule, TermDeposit
from .recurring import base_date, clock_date, occurrence_date


def project(bank, horizon):
    from .savings import installment_date, installment_interest, installment_maturity_bps

    end_day = bank.day() + horizon
    planned = []
    installments = {}
    for row in bank.rows(Schedule):
        if row.body["status"] == "예약 중" and bank.day() < row.body["day"] <= end_day:
            planned.append({"sourceId": row.id, "kind": "schedule", "day": row.body["day"], "name": row.body["recipient"], "amount": row.amount, "occurrence": 1})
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
                planned.append({"sourceId": row.id, "kind": "recurring", "day": day, "name": body["recipient"], "amount": body["amount"], "occurrence": index+1})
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
                                    "name": body["contract"]["name"]+" 납입", "amount": body["monthlyAmount"], "occurrence": index+1})
        if bank.day() < body["maturityDay"] <= end_day:
            planned.append({"sourceId": row.id, "kind": "savings-maturity", "direction": "credit", "day": body["maturityDay"],
                            "name": body["contract"]["name"]+" 만기", "amount": row.principal+body["estimatedInterest"], "occurrence": 1})
    planned.sort(key=lambda r: (r["day"], {"savings-maturity": -1, "schedule": 0, "recurring": 1, "savings-installment": 2}[r["kind"]], r["sourceId"], r["occurrence"]))
    balance = bank.account().balance
    attempted_total = payable_total = failures = income = 0
    for entry in planned:
        due = base_date(bank)+timedelta(days=entry["day"])
        installment = installments.get(entry["sourceId"])
        if entry.get("direction") == "credit":
            if installment:
                payments = installment["payments"]
                bps = installment_maturity_bps(installment["contract"], payments)
                entry["amount"] = sum(payment["amount"] for payment in payments) + installment_interest(payments, bps, due)
            balance += entry["amount"]
            income += entry["amount"]
            entry.update(date=due.isoformat(), projectedStatus="만기 지급 예정", balanceAfter=balance)
            continue
        attempted_total += entry["amount"]
        available = balance >= entry["amount"]
        if available:
            balance -= entry["amount"]
            payable_total += entry["amount"]
            if installment and entry["kind"] == "savings-installment":
                installment["payments"].append({"date": due.isoformat(), "amount": entry["amount"]})
        else:
            failures += 1
        entry.update(date=due.isoformat(), projectedStatus="실행 가능" if available else "잔액 부족 예상", balanceAfter=balance)
    return {"horizon": horizon, "clockDate": clock_date(bank).isoformat(), "endDate": (clock_date(bank)+timedelta(days=horizon)).isoformat(),
            "currentBalance": bank.account().balance, "projectedBalance": balance, "attemptedTotal": attempted_total,
            "payableTotal": payable_total, "projectedIncomeTotal": income, "insufficientCount": failures, "count": len(planned), "events": planned[:50], "olderEventsOmitted": len(planned)>50,
            "assumption": "현재 입출금 잔액과 등록된 일정으로 계산합니다. 잔액 부족 회차를 건너뜁니다. 같은 날은 예금·적금 만기 지급, 1회 예약, 반복 이체, 적금 납입 순서입니다."}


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
            "transferOut": transfers, "cardApproved": charges, "cardRefunded": refunds, "cardNet": charges-refunds,
            "transactionCount": len(rows), "categories": categories,
            "merchants": [{"name": name, "net": amount} for name, amount in sorted(merchants.items(), key=lambda item: (-item[1], item[0]))[:5]],
            "projection": project(bank, data["horizon"])}
