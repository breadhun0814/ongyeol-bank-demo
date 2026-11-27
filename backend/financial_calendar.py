"""Read-only monthly view of registered, owner-scoped future cash movements."""
import calendar
from datetime import date

from .domain import require, stamp
from .financial_summary import project
from .recurring import clock_date


def month_at(today, offset):
    index = today.year*12+today.month-1+offset
    return date(index//12, index%12+1, 1)


def totals(events):
    debits = [e for e in events if e.get("direction") != "credit"]
    return {"count": len(events), "outgoingTotal": sum(e["amount"] for e in debits),
            "payableOutgoingTotal": sum(e["amount"] for e in debits if e["projectedStatus"] == "실행 가능"),
            "incomeTotal": sum(e["amount"] for e in events if e.get("direction") == "credit"),
            "insufficientCount": sum(e["projectedStatus"] == "잔액 부족 예상" for e in events)}


def listing(bank, data):
    today = clock_date(bank)
    available = [month_at(today, i).isoformat()[:7] for i in range(3)]
    selected = data.get("month") or available[0]
    require(selected in available, "예정 거래 달력은 현재 모의 월부터 다음 두 달까지 조회할 수 있습니다.")
    start = date.fromisoformat(selected+"-01")
    end = start.replace(day=calendar.monthrange(start.year, start.month)[1])
    projection = project(bank, (end-today).days, event_limit=None)
    accounts = {a["id"]: a for a in projection["accountProjections"]}
    events = [{**e, "accountName": accounts[e["accountId"]]["name"]} for e in projection["events"] if start.isoformat() <= e["date"] <= end.isoformat()]
    days = []
    for day in range(1, end.day+1):
        text = start.replace(day=day).isoformat()
        entries = [e for e in events if e["date"] == text]
        days.append({"date": text, "day": day, "isPast": text < today.isoformat(), "isToday": text == today.isoformat(),
                     "events": entries, **totals(entries)})
    return {"month": selected, "availableMonths": available, "clockDate": today.isoformat(), "asOf": stamp(),
            "firstWeekday": (start.weekday()+1)%7, "days": days, **totals(events),
            "accountProjections": projection["accountProjections"], "projectedCheckingTotal": projection["projectedCheckingTotal"],
            "projectedGoalHeldTotal": projection["projectedGoalHeldTotal"], "endDate": end.isoformat(),
            "assumption": projection["assumption"],
            "notice": "승인해 등록한 미래 일정만 보여줍니다. 완료 거래·오늘 이미 실행한 업무·예측하지 않은 입금은 포함하지 않습니다. 예정 출금은 소비 합계가 아니며 저축 이동도 포함합니다. 잔액과 조건을 바꾸면 예상 결과가 달라집니다. 조회로 출금하거나 일정을 변경하지 않습니다."}


def chat(bank, text):
    import re
    from .domain import won
    query = re.fullmatch(r'(?:(\d{4}-\d{2})\s+)?예정\s*거래\s*(?:달력|일정)\s*(?:보여\s*줘|알려\s*줘)', text)
    if not query:
        return None
    today = clock_date(bank)
    available = [month_at(today, i).isoformat()[:7] for i in range(3)]
    if query[1] and query[1] not in available:
        return {'text':'현재 모의 월부터 다음 두 달까지 조회할 수 있습니다. 조회 월: '+', '.join(available), 'everydayPage':'예정 거래 달력'}
    result = listing(bank, {'month':query[1]})
    active = [d for d in result['days'] if d['count']]
    lines = [result['month']+' 예정 거래 '+str(result['count'])+'건 · 예정 출금 '+won(result['outgoingTotal'])+
             ' · 만기 입금 '+won(result['incomeTotal'])+' · 잔액 부족 예상 '+str(result['insufficientCount'])+'건']
    lines += [d['date']+' · '+str(d['count'])+'건 · 출금 '+won(d['outgoingTotal'])+' / 만기 입금 '+won(d['incomeTotal']) for d in active[:10]]
    if len(active)>10:
        lines.append('나머지 날짜와 계좌별 내용은 예정 거래 달력에서 확인해 주세요.')
    return {'text':'\n'.join(lines)+'\n'+result['notice'], 'everydayPage':'예정 거래 달력', 'calendarMonth':result['month']}
