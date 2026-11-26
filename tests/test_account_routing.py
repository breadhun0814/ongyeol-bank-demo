from datetime import date,timedelta
import pytest
from test_api import bank,login,ok,post
from test_checking import MAIN,approve,opened,move
from test_recurring import params,register
from test_work_plans import create,prepare,confirm,step


def balance(client,token,identifier):
    return ok(client,token,'checking-detail',{'id':identifier})['account']['balance']


def test_selected_schedule_and_recurring_use_only_approved_account_and_snapshot(bank):
    token,admin=login(bank),login(bank,'admin')
    source=opened(bank,token);move(bank,token,source['id'],10000)
    schedule=approve(bank,token,'schedule',{'recipient':'예약 고객','amount':6000,'days':1,'sourceAccountId':source['id']})
    plan=register(bank,token,sourceAccountId=source['id'],amount=6000,remainingRuns=2)
    ok(bank,admin,'clock',{'days':1})
    assert balance(bank,token,source['id'])==4000
    assert ok(bank,token,'state')['balance']==3840000
    history=ok(bank,token,'recurring-history',{'planId':plan['id']})
    assert history['executions'][0]['status']=='실패 · 잔액 부족'
    assert history['executions'][0]['sourceAccount']['number']==source['number']
    state=ok(bank,token,'state')
    transfer=next(t for t in state['transfers'] if t['recipient']=='예약 고객')
    assert transfer['sourceAccountId']==source['id'] and transfer['sourceAccount']['name']=='생활비 통장'
    assert ok(bank,token,'receipt',{'id':transfer['id']})['sourceAccountId']==source['id']
    assert next(s for s in state['schedules'] if s['id']==schedule['id'])['transferId']==transfer['id']
    move(bank,token,source['id'],6000)
    ok(bank,admin,'clock',{'days':1})
    assert balance(bank,token,source['id'])==4000
    history=ok(bank,token,'recurring-history',{'planId':plan['id']})
    assert [r['status'] for r in history['executions']]==['처리 완료','실패 · 잔액 부족']


def test_account_projection_matches_real_same_day_execution_without_pooling(bank):
    token,admin=login(bank),login(bank,'admin')
    first,second=opened(bank,token),opened(bank,token,'정기 출금')
    move(bank,token,first['id'],9000);move(bank,token,second['id'],1000)
    approve(bank,token,'schedule',{'recipient':'첫 예약','amount':5000,'days':1,'sourceAccountId':first['id']})
    register(bank,token,sourceAccountId=first['id'],amount=6000,remainingRuns=1)
    register(bank,token,sourceAccountId=second['id'],amount=1000,remainingRuns=2)
    projection=ok(bank,token,'financial-summary',{'horizon':7})['projection']
    assert projection['insufficientCount']==2
    assert {e['accountId'] for e in projection['events']}=={first['id'],second['id']}
    ok(bank,admin,'clock',{'days':2})
    current=ok(bank,token,'checking-list')
    assert projection['projectedCheckingTotal']==current['totalBalance']
    assert {p['id']:p['projectedBalance'] for p in projection['accountProjections']}=={a['id']:a['balance'] for a in current['accounts']}


def test_default_change_does_not_rebind_existing_or_legacy_automatic_transfers(bank):
    token,admin=login(bank),login(bank,'admin')
    source=opened(bank,token);move(bank,token,source['id'],10000)
    plan=register(bank,token,sourceAccountId=source['id'],amount=1000,remainingRuns=1)
    approve(bank,token,'schedule',{'recipient':'기존 연결','amount':1000,'days':1})
    approve(bank,token,'checking-default',{'id':source['id']})
    ok(bank,admin,'clock',{'days':1})
    assert balance(bank,token,source['id'])==9000
    assert ok(bank,token,'state')['balance']==3839000
    assert ok(bank,token,'recurring-history',{'planId':plan['id']})['executions'][0]['sourceAccountId']==source['id']


def test_recurring_change_moves_future_only_and_omitted_account_preserves_selection(bank):
    token,admin=login(bank),login(bank,'admin')
    first,second=opened(bank,token),opened(bank,token,'새 출금 계좌')
    move(bank,token,first['id'],10000);move(bank,token,second['id'],10000)
    plan=register(bank,token,sourceAccountId=first['id'],amount=1000,remainingRuns=3)
    ok(bank,admin,'clock',{'days':1})
    p=ok(bank,token,'recurring-update-preview',{**params(bank,token,amount=2000,remainingRuns=2),'planId':plan['id'],'sourceAccountId':second['id']})
    assert p['previous']['sourceAccountId']==first['id']
    updated=ok(bank,token,'recurring-update-confirm',{'id':p['id']})
    p=ok(bank,token,'recurring-update-preview',{**params(bank,token,amount=3000,remainingRuns=2),'planId':plan['id']})
    assert p['sourceAccountId']==second['id']
    ok(bank,token,'recurring-update-confirm',{'id':p['id']})
    ok(bank,admin,'clock',{'days':1})
    history=ok(bank,token,'recurring-history',{'planId':plan['id']})
    assert [e['sourceAccountId'] for e in history['executions']]==[second['id'],first['id']]
    assert balance(bank,token,first['id'])==9000 and balance(bank,token,second['id'])==7000


@pytest.mark.parametrize('kind',['schedule','recurring'])
def test_zero_account_cannot_close_while_automatic_transfer_uses_it(bank,kind):
    token=login(bank);source=opened(bank,token)
    close=ok(bank,token,'checking-close-preview',{'id':source['id']})
    if kind=='schedule':item=approve(bank,token,'schedule',{'recipient':'가상 고객','amount':1,'days':1,'sourceAccountId':source['id']})
    else:item=register(bank,token,sourceAccountId=source['id'])
    assert post(bank,token,'checking-close-confirm',{'id':close['id']}).status_code==409
    assert post(bank,token,'checking-close-preview',{'id':source['id']}).status_code==409
    if kind=='schedule':approve(bank,token,'cancel',{'scheduleId':item['id']})
    else:approve(bank,token,'recurring-stop',{'planId':item['id']})
    assert approve(bank,token,'checking-close',{'id':source['id']})['status']=='해지 완료'


@pytest.mark.parametrize('kind',['schedule','recurring'])
def test_foreign_closed_and_closed_after_preview_sources_are_rejected(bank,kind):
    token,other=login(bank),login(bank,'personal','personal-2')
    source=opened(bank,token)
    data={'recipient':'가상 고객','amount':1,'days':1,'sourceAccountId':source['id']} if kind=='schedule' else params(bank,token,sourceAccountId=source['id'])
    assert post(bank,other,kind+'-preview',data).status_code==404
    p=ok(bank,token,kind+'-preview',data)
    approve(bank,token,'checking-close',{'id':source['id']})
    assert post(bank,token,kind+'-confirm',{'id':p['id']}).status_code==409
    assert post(bank,token,kind+'-preview',data).status_code==409


def test_automatic_secondary_debit_invalidates_old_global_ledger_preview(bank):
    token,admin=login(bank),login(bank,'admin')
    source=opened(bank,token);move(bank,token,source['id'],1000)
    register(bank,token,sourceAccountId=source['id'],amount=500,remainingRuns=1)
    instant=ok(bank,token,'transfer-preview',{'recipient':'김하늘','amount':1,'sourceAccountId':MAIN})
    version=ok(bank,token,'state')['accountVersion']
    ok(bank,admin,'clock',{'days':1})
    assert ok(bank,token,'state')['accountVersion']>version
    assert post(bank,token,'transfer-confirm',{'id':instant['id']}).status_code==409


def test_saved_work_and_template_pin_source_despite_default_change(bank):
    token=login(bank);source=opened(bank,token);move(bank,token,source['id'],10000)
    plan=create(bank,token,[step(sourceAccountId=source['id'],amount=1000)])
    approve(bank,token,'checking-default',{'id':source['id']})
    approve(bank,token,'checking-default',{'id':MAIN})
    preview=prepare(bank,token,plan)
    assert preview['proposal']['sourceAccountId']==source['id']
    result=confirm(bank,token,preview)
    assert balance(bank,token,source['id'])==9000
    assert result['plan']['steps'][0]['result']['sourceAccountId']==source['id']
    plan=result['plan']
    template=ok(bank,token,'template-save',{'id':plan['id'],'revision':plan['revision'],'name':'출금 계좌 고정 양식'})
    new=ok(bank,token,'template-run',{'id':template['id'],'revision':template['revision']})
    assert new['steps'][0]['definition']['sourceAccountId']==source['id']
    assert prepare(bank,token,new)['proposal']['sourceAccountId']==source['id']


def test_work_rejects_foreign_account_and_nontransfer_account_field(bank):
    token,other=login(bank),login(bank,'personal','personal-2');source=opened(bank,token)
    assert post(bank,other,'work-create',{'name':'가상 업무','steps':[step(sourceAccountId=source['id'])]}).status_code==404
    assert post(bank,token,'work-create',{'name':'가상 업무','steps':[step('card',locked=True,sourceAccountId=MAIN)]}).status_code==422
