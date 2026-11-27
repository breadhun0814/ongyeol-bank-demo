from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from backend.db import transaction
from backend.models import GoalAutoEvent, GoalAutoPlan, Meta, SavingsGoal
from backend.recurring import occurrence_date
from test_api import bank, login, ok, post
from test_checking import MAIN, approve, opened, move
from test_ai import ai_bank, ask, approve as ai_approve


def today(bank, token):
    return date.fromisoformat(ok(bank,token,'state')['clockDate'])


def goal(bank, token, target=25000, name='여행 자금', days=300):
    return approve(bank,token,'goal-open',{'name':name,'target':target,'targetDate':(today(bank,token)+timedelta(days=days)).isoformat()})


def params(bank, token, g, source=MAIN, **kw):
    return {'id':g['id'],'revision':g.get('automatic',{}).get('revision',0) if g.get('automatic') else 0,
            'accountId':source,'amount':10000,'firstDate':(today(bank,token)+timedelta(days=1)).isoformat(),
            'remainingRuns':3,'reason':'합성 목표 자동모으기 승인',**kw}


def detail(bank, token, g):
    return ok(bank,token,'goal-detail',{'id':g['id']})


def advance_to(bank, admin, token, day):
    days=(date.fromisoformat(day)-today(bank,token)).days
    while days>0:
        step=min(365,days)
        ok(bank,admin,'clock',{'days':step});days-=step


def test_monthly_preview_approval_caps_last_payment_conserves_assets_and_forecast(bank):
    t,a=login(bank),login(bank,'admin'); extra=opened(bank,t);move(bank,t,extra['id'],30000)
    g=goal(bank,t);data=params(bank,t,g,extra['id'])
    p=ok(bank,t,'goal-auto-preview',data)
    assert detail(bank,t,g)['goal']['automatic'] is None
    assert detail(bank,t,g)['goal']['balance']==0
    assert p['maximumTotal']==30000 and p['lastDate']==occurrence_date(data['firstDate'],'month',1,2).isoformat()
    approve(bank,t,'goal-auto',data)
    projection=ok(bank,t,'financial-summary',{'horizon':90})['projection']
    assert [e['amount'] for e in projection['events'] if e['kind']=='goal-auto']==[10000,10000,5000]
    assert projection['projectedGoalHeldTotal']==25000 and projection['projectedCheckingTotal']==3825000
    advance_to(bank,a,t,p['lastDate'])
    d=detail(bank,t,g)
    assert d['goal']['balance']==25000 and d['goal']['status']=='달성'
    assert d['goal']['automatic']['status']=='목표 달성 종료'
    assert sorted(e['amount'] for e in d['history'])==[5000,10000,10000]
    assert all(e['automatic'] and e['accountId']==extra['id'] for e in d['history'])
    assert ok(bank,t,'state')['portfolio']['totalAssets']==3850000
    assert ok(bank,t,'checking-list')['totalBalance']==projection['projectedCheckingTotal']
    assert len(d['automaticHistory']['items'])==4
    ok(bank,a,'clock',{'days':365})
    assert detail(bank,t,g)['history']==d['history']


def test_failure_does_not_borrow_retry_or_prevent_later_month(bank):
    t,a=login(bank),login(bank,'admin');extra=opened(bank,t);g=goal(bank,t,50000)
    data=params(bank,t,g,extra['id']);approve(bank,t,'goal-auto',data)
    advance_to(bank,a,t,data['firstDate'])
    d=detail(bank,t,g);assert not d['history'] and d['goal']['automatic']['processed']==1
    assert d['goal']['automatic']['lastResult']['status']=='잔액 부족 · 재시도 없음'
    assert ok(bank,t,'state')['balance']==3850000
    move(bank,t,extra['id'],15000);ok(bank,a,'clock',{'days':1})
    assert not detail(bank,t,g)['history']
    advance_to(bank,a,t,occurrence_date(data['firstDate'],'month',1,2).isoformat())
    d=detail(bank,t,g)
    assert d['goal']['balance']==10000 and d['goal']['automatic']['status']=='횟수 완료'
    assert len([e for e in d['automaticHistory']['items'] if e['kind']=='실행'])==3


@pytest.mark.parametrize('change', ['target','targetDate','name'])
def test_goal_changes_pause_only_material_conditions(bank,change):
    t,a=login(bank),login(bank,'admin');g=goal(bank,t);data=params(bank,t,g);approve(bank,t,'goal-auto',data)
    g=detail(bank,t,g)['goal'];edit={k:g[k] for k in ('id','revision','name','target','targetDate')}
    edit[change]={'target':35000,'targetDate':(today(bank,t)+timedelta(days=310)).isoformat(),'name':'새 여행'}[change]
    updated=ok(bank,t,'goal-update',edit)
    assert updated['automatic']['status']==('진행 중' if change=='name' else '재확인 필요')
    advance_to(bank,a,t,data['firstDate'])
    assert detail(bank,t,g)['goal']['balance']==(10000 if change=='name' else 0)
    if change!='name':
        changed=detail(bank,t,g)['goal'];approve(bank,t,'goal-auto',params(bank,t,changed,remainingRuns=1))
        ok(bank,a,'clock',{'days':1});assert detail(bank,t,g)['goal']['balance']==10000


def test_manual_achievement_stops_and_withdrawal_never_reactivates(bank):
    t,a=login(bank),login(bank,'admin');g=goal(bank,t,10000);data=params(bank,t,g);approve(bank,t,'goal-auto',data)
    approve(bank,t,'goal-move',{'id':g['id'],'accountId':MAIN,'amount':10000,'direction':'deposit'})
    assert detail(bank,t,g)['goal']['automatic']['status']=='목표 달성 종료'
    approve(bank,t,'goal-move',{'id':g['id'],'accountId':MAIN,'amount':10000,'direction':'withdraw'})
    advance_to(bank,a,t,data['firstDate']);assert detail(bank,t,g)['goal']['balance']==0


def test_explicit_stop_close_guards_and_owner_isolation(bank):
    t,other,admin=login(bank),login(bank,'personal','personal-2'),login(bank,'admin')
    extra=opened(bank,t);g=goal(bank,t);approve(bank,t,'goal-auto',params(bank,t,g,extra['id']))
    for op,body in [('goal-auto-preview',params(bank,t,g)),('goal-auto-history',{'id':g['id']})]:
        assert post(bank,other,op,body).status_code==404
        assert post(bank,admin,op,body).status_code==403
    assert '자동모으기' in post(bank,t,'checking-close-preview',{'id':extra['id']}).json()['error']
    assert '자동모으기' in post(bank,t,'goal-close-preview',{'id':g['id']}).json()['error']
    current=detail(bank,t,g)['goal'];approve(bank,t,'goal-auto-stop',{'id':g['id'],'revision':current['automatic']['revision'],'reason':'합성 중지'})
    approve(bank,t,'checking-close',{'id':extra['id']})
    assert post(bank,t,'goal-auto-preview',params(bank,t,detail(bank,t,g)['goal'],extra['id'])).status_code==409
    approve(bank,t,'goal-close',{'id':g['id']})
    assert len(ok(bank,t,'goal-auto-history',{'id':g['id']})['items'])==2


@pytest.mark.parametrize('invalid', [{'amount':True},{'amount':0},{'amount':100000001},{'remainingRuns':0},{'remainingRuns':61},{'remainingRuns':True},{'revision':-1},{'reason':'  '}])
def test_strict_fields_do_not_create_plan(bank,invalid):
    t=login(bank);g=goal(bank,t)
    assert post(bank,t,'goal-auto-preview',params(bank,t,g,**invalid)).status_code==422
    assert detail(bank,t,g)['goal']['automatic'] is None


@pytest.mark.parametrize('invalid', [{'firstDate':'2026-02-30'},{'firstDate':'2020-01-01'},{'firstDate':'2099-01-01'},{'remainingRuns':60}])
def test_invalid_or_beyond_goal_dates_rejected(bank,invalid):
    t=login(bank);g=goal(bank,t)
    assert post(bank,t,'goal-auto-preview',params(bank,t,g,**invalid)).status_code==400


def test_stale_balance_goal_clock_or_plan_cannot_be_approved(bank):
    t,a=login(bank),login(bank,'admin');g=goal(bank,t)
    p=ok(bank,t,'goal-auto-preview',params(bank,t,g));ok(bank,a,'clock',{'days':1})
    assert post(bank,t,'goal-auto-confirm',{'id':p['id']}).status_code==409
    p=ok(bank,t,'goal-auto-preview',params(bank,t,g));approve(bank,t,'goal-move',{'id':g['id'],'accountId':MAIN,'amount':1,'direction':'deposit'})
    assert post(bank,t,'goal-auto-confirm',{'id':p['id']}).status_code==409
    g=detail(bank,t,g)['goal'];p=ok(bank,t,'goal-auto-preview',params(bank,t,g));approve(bank,t,'goal-auto',params(bank,t,g))
    assert post(bank,t,'goal-auto-confirm',{'id':p['id']}).status_code==409


def test_concurrent_confirm_single_event_and_duplicate_clock_no_repeat(bank):
    t,a=login(bank),login(bank,'admin');g=goal(bank,t);data=params(bank,t,g)
    p=ok(bank,t,'goal-auto-preview',data)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _:ok(bank,t,'goal-auto-confirm',{'id':p['id']}),range(2)))
    assert results[0]==results[1]
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda _:ok(bank,a,'clock',{'days':1}),range(2)))
    d=detail(bank,t,g);assert len(d['history'])==1 and len(d['automaticHistory']['items'])==2


@pytest.mark.parametrize('year,dates', [(2027,['2027-01-31','2027-02-28','2027-03-31']), (2028,['2028-01-31','2028-02-29','2028-03-31'])])
def test_calendar_month_anchor_and_long_clock_jump(bank,year,dates):
    with transaction(bank.app.state.engine) as s:
        clock=s.get(Meta,'clock');clock.body={**clock.body,'baseDate':f'{year}-01-30','day':0}
    t,a=login(bank),login(bank,'admin');g=goal(bank,t,30000);approve(bank,t,'goal-auto',params(bank,t,g,firstDate=dates[0]))
    advance_to(bank,a,t,dates[-1])
    assert sorted(e['mockDate'] for e in detail(bank,t,g)['history'])==dates


def test_history_pagination_immutable_before_after_no_pruning(bank):
    t=login(bank);g=goal(bank,t)
    for index in range(53):
        g=detail(bank,t,g)['goal'];approve(bank,t,'goal-auto',params(bank,t,g,reason=f'조건 검토 {index}'))
    first=ok(bank,t,'goal-auto-history',{'id':g['id']})
    second=ok(bank,t,'goal-auto-history',{'id':g['id'],'beforeSequence':first['nextBeforeSequence']})
    assert len(first['items'])==50 and len(second['items'])==3 and second['nextBeforeSequence'] is None
    assert len({e['sequence'] for e in first['items']+second['items']})==53
    assert second['items'][-1]['reason']=='조건 검토 0' and second['items'][-1]['previous'] is None


def test_chat_register_and_stop_require_durable_explicit_approval(ai_bank):
    t=login(ai_bank);g=goal(ai_bank,t);first=(today(ai_bank,t)+timedelta(days=1)).isoformat()
    run=ask(ai_bank,t,f'연결 계좌에서 여행 자금에 매달 1만 원씩 {first}부터 3회 자동모으기 등록해줘')
    assert run['status']=='awaiting' and run['ai']['mode']=='rules'
    assert detail(ai_bank,t,g)['goal']['automatic'] is None
    done=ai_approve(ai_bank,t,run);assert done['status']=='done'
    assert ai_approve(ai_bank,t,run)==done
    stop=ask(ai_bank,t,'여행 자금 자동모으기 중지해줘');assert stop['status']=='awaiting'
    ai_approve(ai_bank,t,stop,False)
    assert detail(ai_bank,t,g)['goal']['automatic']['status']=='진행 중'


@pytest.mark.parametrize('text',['여행 자금에 매달 1만 원 모아줘','연결 계좌에서 여행 자금에 매달 1만 원 자동모으기 하지마','잔액이 있으면 여행 자금 매달 자동모으기','여행 자금 자동모으기 중지하지마','목표저축 자동모으기 현황'])
def test_ambiguous_negated_conditional_chat_never_moves_money(ai_bank,text):
    t=login(ai_bank);g=goal(ai_bank,t);run=ask(ai_bank,t,text)
    assert run['status']=='done' and run['ai']['mode']=='rules'
    assert detail(ai_bank,t,g)['goal']['automatic'] is None
    assert ok(ai_bank,t,'state')['balance']==3850000


@pytest.mark.parametrize('text', [
    '여행 목표로 매달 20만 원씩 모으려고 해. 6개월 적금 상품을 추천해줘',
    '매달 20만 원 모으기 좋은 6개월 적금 상품 뭐가 있어?',
    '목표저축 말고 매달 20만 원씩 모을 6개월 적금 상품 추천해줘',
    '매달 20만 원 모으려고 하는데 6개월 적금 알려줘',
    '매달 20만 원 모을 6개월 적금 찾아줘',
    '여행 목표로 매달 20만 원 모을 6개월 적금 보여줘',
])
def test_monthly_product_lookup_is_not_intercepted_by_goal_tools(ai_bank,text):
    t=login(ai_bank)
    run=ask(ai_bank,t,text)
    assert run['status']=='done' and run.get('products')
    assert all(p['kind']=='installment' and p['months']==6 for p in run['products'])
    assert all(q['amount']==200000 for q in run['productCalculations'])
    assert 'operation' not in run and ok(ai_bank,t,'state')['balance']==3850000
    assert ok(ai_bank,t,'goal-list')['goals']==[]


def test_goal_pocket_interest_question_stays_a_goal_query(ai_bank):
    t=login(ai_bank);goal(ai_bank,t)
    run=ask(ai_bank,t,'목표저축 이자가 얼마야')
    assert run['status']=='done' and run['ai']['mode']=='rules'
    assert not run.get('products') and '이자 없는 가상 보관함' in run['text']
    assert ok(ai_bank,t,'state')['balance']==3850000


def test_same_day_bill_precedes_goal_and_projection_matches_actual(bank):
    t,a=login(bank),login(bank,'admin');extra=opened(bank,t);move(bank,t,extra['id'],50000)
    g=goal(bank,t);data=params(bank,t,g,extra['id'],remainingRuns=1)
    approve(bank,t,'goal-auto',data);approve(bank,t,'bill-import',{})
    bill=ok(bank,t,'bill-list')['bills'][0]
    approve(bank,t,'bill-pay',{'id':bill['id'],'accountId':extra['id'],'scheduledDate':data['firstDate']})
    projection=ok(bank,t,'financial-summary',{'horizon':7})['projection']
    assert [e['kind'] for e in projection['events']]==['bill','goal-auto']
    assert projection['insufficientCount']==1 and projection['projectedGoalHeldTotal']==0
    advance_to(bank,a,t,data['firstDate'])
    assert ok(bank,t,'bill-receipt',{'id':bill['id']})['amount']==45000
    assert detail(bank,t,g)['goal']['balance']==0
    assert ok(bank,t,'checking-list')['totalBalance']==projection['projectedCheckingTotal']


def test_automatic_debit_clock_and_history_roll_back_together(bank,monkeypatch):
    from backend.domain import Banking
    t,a=login(bank),login(bank,'admin');g=goal(bank,t);approve(bank,t,'goal-auto',params(bank,t,g))
    before=detail(bank,t,g);clock=today(bank,t);balance=ok(bank,t,'state')['balance']
    original=Banking.notify
    def failed_notify(self,owner,message):
        if '자동모으기' in message: raise RuntimeError('synthetic failure after debit')
        return original(self,owner,message)
    monkeypatch.setattr(Banking,'notify',failed_notify)
    with pytest.raises(RuntimeError,match='synthetic failure after debit'):
        post(bank,a,'clock',{'days':1})
    assert detail(bank,t,g)==before and today(bank,t)==clock
    assert ok(bank,t,'state')['balance']==balance
    monkeypatch.setattr(Banking,'notify',original)
    ok(bank,a,'clock',{'days':1});assert detail(bank,t,g)['goal']['balance']==10000
