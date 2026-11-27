from datetime import date, timedelta
import pytest

from backend.db import transaction
from backend.models import Meta
from test_api import bank, login, ok, post
from test_checking import MAIN, approve, opened, move
from test_goal_automatic import goal, params, detail
from test_ai import ai_bank, ask


def set_clock(bank, text):
    with transaction(bank.app.state.engine) as s:
        row=s.get(Meta,'clock');row.body={**row.body,'baseDate':text,'day':0}


def test_calendar_same_day_priority_goal_cap_account_projection_and_actual_match(bank):
    set_clock(bank,'2027-01-30');t,a=login(bank),login(bank,'admin')
    extra=opened(bank,t);move(bank,t,extra['id'],50000)
    g=goal(bank,t,5000);approve(bank,t,'goal-auto',params(bank,t,g,extra['id'],firstDate='2027-01-31',remainingRuns=2))
    approve(bank,t,'bill-import',{});bill=ok(bank,t,'bill-list')['bills'][0]
    approve(bank,t,'bill-pay',{'id':bill['id'],'accountId':extra['id'],'scheduledDate':'2027-01-31'})
    before=ok(bank,t,'state');cal=ok(bank,t,'financial-calendar')
    assert cal['availableMonths']==['2027-01','2027-02','2027-03'] and cal['firstWeekday']==5
    day=cal['days'][-1];assert [e['kind'] for e in day['events']]==['bill','goal-auto']
    assert [e['amount'] for e in day['events']]==[45000,5000]
    assert cal['outgoingTotal']==cal['payableOutgoingTotal']==50000 and cal['count']==2
    assert cal['projectedGoalHeldTotal']==5000 and cal['projectedCheckingTotal']==3800000
    assert all(e['accountName']==extra['name'] for e in day['events'])
    assert ok(bank,t,'state')['accountVersion']==before['accountVersion']
    ok(bank,a,'clock',{'days':1})
    actual=ok(bank,t,'state');assert actual['checking']['totalBalance']==cal['projectedCheckingTotal']
    assert actual['portfolio']['goalHeld']==cal['projectedGoalHeldTotal']
    assert ok(bank,t,'financial-calendar',{'month':'2027-02'})['count']==0


def test_calendar_keeps_all_items_while_standard_projection_remains_bounded(bank):
    set_clock(bank,'2027-01-30');t=login(bank)
    for i in range(55):approve(bank,t,'schedule',{'recipient':f'동일 날짜 {i:02d}','amount':1,'days':1})
    standard=ok(bank,t,'financial-summary',{})['projection'];assert standard['count']==55 and len(standard['events'])==50
    cal=ok(bank,t,'financial-calendar');assert cal['count']==cal['days'][-1]['count']==55
    assert len(cal['days'][-1]['events'])==55 and cal['outgoingTotal']==55


def test_future_month_simulates_earlier_month_cash_before_showing_selected_month(bank):
    set_clock(bank,'2027-01-30');t=login(bank);extra=opened(bank,t);move(bank,t,extra['id'],15000)
    g=goal(bank,t,30000);approve(bank,t,'goal-auto',params(bank,t,g,extra['id'],firstDate='2027-01-31',remainingRuns=3))
    cal=ok(bank,t,'financial-calendar',{'month':'2027-02'})
    assert len(cal['days'])==28 and cal['days'][-1]['count']==1
    assert cal['outgoingTotal']==10000 and cal['payableOutgoingTotal']==0 and cal['insufficientCount']==1
    assert cal['days'][-1]['events'][0]['balanceAfter']==5000
    assert cal['projectedGoalHeldTotal']==10000 and detail(bank,t,g)['goal']['balance']==0
    # Funds in the original account cannot make the selected source succeed.
    assert ok(bank,t,'state')['balance']==3835000


@pytest.mark.parametrize('clock,month,length,weekday', [('2028-02-28','2028-02',29,2),('2026-12-31','2027-01',31,5),('2027-01-31','2027-01',31,5)])
def test_calendar_leap_year_year_boundary_and_last_day_zero_horizon(bank,clock,month,length,weekday):
    set_clock(bank,clock);t=login(bank);cal=ok(bank,t,'financial-calendar',{'month':month})
    assert len(cal['days'])==length and cal['firstWeekday']==weekday and cal['count']==0
    assert cal['projectedCheckingTotal']==3850000


@pytest.mark.parametrize('month,status',[('2020-01',400),('2099-01',400),('2026-13',400),('2026-1',422),(True,422),(123,422)])
def test_calendar_invalid_months_do_not_mutate_or_infer_schedule(bank,month,status):
    t=login(bank);before=ok(bank,t,'state')['accountVersion']
    assert post(bank,t,'financial-calendar',{'month':month}).status_code==status
    assert ok(bank,t,'state')['accountVersion']==before


def test_calendar_owner_role_scope_and_fresh_read_with_idempotency_header(bank):
    set_clock(bank,'2027-01-30');t,other=login(bank),login(bank,'personal','personal-2')
    assert ok(bank,t,'financial-calendar',key='calendar-read')['count']==0

    scheduled=approve(bank,t,'schedule',{'recipient':'내 예정 거래','amount':100,'days':1})
    assert ok(bank,t,'financial-calendar',key='calendar-read')['count']==1
    assert ok(bank,other,'financial-calendar')['count']==0
    for role in ['business','staff','admin']:
        assert post(bank,login(bank,role),'financial-calendar').status_code==403
    approve(bank,t,'cancel',{'scheduleId':scheduled['id']})
    assert ok(bank,t,'financial-calendar',key='calendar-read')['count']==0


def test_calendar_chat_uses_registered_schedule_and_is_read_only(ai_bank):
    set_clock(ai_bank,'2027-01-30');t=login(ai_bank)
    approve(ai_bank,t,'schedule',{'recipient':'상담 조회 합성 일정','amount':1234,'days':1})
    before=ok(ai_bank,t,'state')['balance']
    run=ask(ai_bank,t,'예정 거래 달력 보여줘')
    assert run['status']=='done' and run['ai']['mode']=='rules' and 'operation' not in run
    assert '예정 거래 1건' in run['text'] and '1,234원' in run['text']
    assert run['calendarMonth']=='2027-01'
    assert ask(ai_bank,t,'2027-02 예정 거래 달력 보여줘')['calendarMonth']=='2027-02'
    assert ok(ai_bank,t,'state')['balance']==before
    outside=ask(ai_bank,t,'2099-01 예정 거래 달력 보여줘')
    assert outside['status']=='done' and '조회 월: 2027-01, 2027-02, 2027-03' in outside['text']
    assert 'calendarMonth' not in outside
