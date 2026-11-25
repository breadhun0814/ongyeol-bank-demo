from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import pytest
from test_api import bank, login, ok, post
from test_checking import MAIN, approve, opened, move
from test_ai import ai_bank, ask, approve as ai_approve


def bills(client,token):
    approve(client,token,'bill-import',{})
    return ok(client,token,'bill-list')['bills']


def goal(client,token,target=100000,name='여행 자금'):
    today=date.fromisoformat(ok(client,token,'state')['clockDate'])
    return approve(client,token,'goal-open',{'name':name,'target':target,'targetDate':(today+timedelta(days=180)).isoformat()})


def test_bill_import_preview_no_debit_and_month_reimport_cannot_duplicate(bank):
    token=login(bank)
    p=ok(bank,token,'bill-import-preview')
    assert len(p['bills'])==3 and p['total']==220000
    assert ok(bank,token,'bill-list')['bills']==[]
    q=ok(bank,token,'bill-import-preview')
    assert len(ok(bank,token,'bill-import-confirm',{'id':p['id']})['created'])==3
    assert ok(bank,token,'bill-import-confirm',{'id':q['id']})['count']==0
    assert post(bank,token,'bill-import-preview').status_code==409
    assert ok(bank,token,'state')['balance']==3850000


def test_payment_uses_selected_account_and_preserves_receipt_snapshot(bank):
    token,other=login(bank),login(bank,'personal','personal-2')
    extra=opened(bank,token)
    move(bank,token,extra['id'],200000)
    bill=bills(bank,token)[0]
    p=ok(bank,token,'bill-pay-preview',{'id':bill['id'],'accountId':extra['id']})
    assert ok(bank,token,'checking-detail',{'id':extra['id']})['account']['balance']==200000
    receipt=ok(bank,token,'bill-pay-confirm',{'id':p['id']})
    assert ok(bank,token,'bill-pay-confirm',{'id':p['id']})==receipt
    assert receipt['amount']==45000 and receipt['sourceAccount']['id']==extra['id']
    assert ok(bank,token,'checking-detail',{'id':extra['id']})['account']['balance']==155000
    assert ok(bank,token,'state')['balance']==3650000
    current=ok(bank,token,'checking-detail',{'id':extra['id']})['account']
    ok(bank,token,'checking-rename',{'id':extra['id'],'revision':current['revision'],'name':'바뀐 이름'})
    assert ok(bank,token,'bill-receipt',{'id':bill['id']})==receipt
    assert post(bank,other,'bill-receipt',{'id':bill['id']}).status_code==404
    assert post(bank,token,'bill-pay-preview',{'id':bill['id'],'accountId':MAIN}).status_code==409
    assert ok(bank,token,'financial-summary',{})['billPaid']==45000


def test_scheduled_payment_projection_success_and_close_guard(bank):
    token,admin=login(bank),login(bank,'admin')
    extra=opened(bank,token)
    bill=bills(bank,token)[0]
    today=date.fromisoformat(ok(bank,token,'state')['clockDate'])
    due=(today+timedelta(days=2)).isoformat()
    approve(bank,token,'bill-pay',{'id':bill['id'],'accountId':extra['id'],'scheduledDate':due})
    assert post(bank,token,'checking-close-preview',{'id':extra['id']}).status_code==409
    projection=ok(bank,token,'financial-summary',{'horizon':7})['projection']
    assert projection['insufficientCount']==1 and projection['events'][0]['accountId']==extra['id']
    move(bank,token,extra['id'],100000)
    projection=ok(bank,token,'financial-summary',{'horizon':7})['projection']
    assert next(a for a in projection['accountProjections'] if a['id']==extra['id'])['projectedBalance']==55000
    ok(bank,admin,'clock',{'days':3})
    record=ok(bank,token,'bill-receipt',{'id':bill['id']})
    assert record['automatic'] and record['paidDate']==due
    assert ok(bank,token,'checking-detail',{'id':extra['id']})['account']['balance']==55000
    assert ok(bank,token,'checking-list')['totalBalance']==projection['projectedCheckingTotal']
    ok(bank,admin,'clock',{'days':3})
    assert len(ok(bank,token,'ledger-search',{'kind':'bill'})['transactions'])==1


def test_failed_scheduled_bill_has_no_debit_or_automatic_retry_then_explicit_retry(bank):
    token,admin=login(bank),login(bank,'admin')
    extra=opened(bank,token)
    bill=bills(bank,token)[0]
    due=(date.fromisoformat(ok(bank,token,'state')['clockDate'])+timedelta(days=1)).isoformat()
    approve(bank,token,'bill-pay',{'id':bill['id'],'accountId':extra['id'],'scheduledDate':due})
    ok(bank,admin,'clock',{'days':1})
    assert ok(bank,token,'bill-list')['bills'][0]['status']=='납부 실패'
    assert ok(bank,token,'ledger-search',{'kind':'bill'})['transactions']==[]
    move(bank,token,extra['id'],50000)
    ok(bank,admin,'clock',{'days':1})
    assert ok(bank,token,'checking-detail',{'id':extra['id']})['account']['balance']==50000
    receipt=approve(bank,token,'bill-pay',{'id':bill['id'],'accountId':extra['id']})
    assert receipt['balanceAfter']==5000 and not receipt['automatic']


def test_bill_cancel_stale_preview_date_validation_and_owner_scope(bank):
    token,other=login(bank),login(bank,'personal','personal-2')
    bill=bills(bank,token)[0]
    tomorrow=(date.fromisoformat(ok(bank,token,'state')['clockDate'])+timedelta(days=1)).isoformat()
    assert post(bank,other,'bill-pay-preview',{'id':bill['id'],'accountId':MAIN}).status_code==404
    assert post(bank,token,'bill-pay-preview',{'id':bill['id'],'accountId':MAIN,'scheduledDate':'2027-02-30'}).status_code==400
    stale=ok(bank,token,'bill-pay-preview',{'id':bill['id'],'accountId':MAIN})
    approve(bank,token,'bill-pay',{'id':bill['id'],'accountId':MAIN,'scheduledDate':tomorrow})
    assert post(bank,token,'bill-pay-confirm',{'id':stale['id']}).status_code==409
    approve(bank,token,'bill-stop',{'id':bill['id']})
    ok(bank,login(bank,'admin'),'clock',{'days':1})
    assert ok(bank,token,'bill-list')['bills'][0]['status']=='미납'
    assert ok(bank,token,'state')['balance']==3850000


def test_two_payment_previews_and_concurrent_confirm_only_debit_once(bank):
    token=login(bank)
    bill=bills(bank,token)[0]
    previews=[ok(bank,token,'bill-pay-preview',{'id':bill['id'],'accountId':MAIN}) for _ in range(2)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses=list(pool.map(lambda p:post(bank,token,'bill-pay-confirm',{'id':p['id']}),previews))
    assert sorted(r.status_code for r in responses)==[200,409]
    assert ok(bank,token,'state')['balance']==3805000


def test_goal_cash_is_separate_conserved_achieved_and_returned(bank):
    token=login(bank)
    extra=opened(bank,token)
    move(bank,token,extra['id'],200000)
    g=goal(bank,token)
    p=ok(bank,token,'goal-move-preview',{'id':g['id'],'accountId':extra['id'],'amount':100000,'direction':'deposit'})
    assert ok(bank,token,'goal-list')['heldTotal']==0
    done=ok(bank,token,'goal-move-confirm',{'id':p['id']})
    assert done['goal']['progressPercent']==100 and done['goal']['status']=='달성'
    assert ok(bank,token,'goal-move-confirm',{'id':p['id']})==done
    state=ok(bank,token,'state')
    assert state['checking']['totalBalance']==3750000 and state['portfolio']['totalAssets']==3850000
    assert state['portfolio']['goalHeld']==100000
    assert sum('목표저축 달성' in n['text'] for n in state['notifications'])==1
    assert post(bank,token,'goal-close-preview',{'id':g['id']}).status_code==409
    assert post(bank,token,'goal-move-preview',{'id':g['id'],'accountId':MAIN,'amount':1,'direction':'deposit'}).status_code==409
    approve(bank,token,'goal-move',{'id':g['id'],'accountId':MAIN,'amount':100000,'direction':'withdraw'})
    state=ok(bank,token,'state')
    assert state['portfolio']['totalAssets']==state['checking']['totalBalance']==3850000
    approve(bank,token,'goal-close',{'id':g['id']})
    detail=ok(bank,token,'goal-detail',{'id':g['id']})
    assert detail['goal']['status']=='종료' and len(detail['history'])==2


def test_goal_edit_revisions_concurrent_funding_and_suggestions_are_not_autodebits(bank):
    token,admin=login(bank),login(bank,'admin')
    g=goal(bank,token)
    previews=[ok(bank,token,'goal-move-preview',{'id':g['id'],'accountId':MAIN,'amount':70000,'direction':'deposit'}) for _ in range(2)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses=list(pool.map(lambda p:post(bank,token,'goal-move-confirm',{'id':p['id']}),previews))
    assert sorted(r.status_code for r in responses)==[200,409]
    current=ok(bank,token,'goal-detail',{'id':g['id']})['goal']
    change={'id':g['id'],'revision':current['revision'],'name':'가을 여행','target':150000,'targetDate':current['targetDate']}
    updated=ok(bank,token,'goal-update',change)
    assert updated['remaining']==80000 and updated['suggestedMonthly']>0
    assert post(bank,token,'goal-update',change).status_code==409
    before=ok(bank,token,'state')['balance']
    ok(bank,admin,'clock',{'days':200})
    assert ok(bank,token,'state')['balance']==before
    assert ok(bank,token,'goal-detail',{'id':g['id']})['goal']['overdue']


def test_goals_owner_input_validation_and_no_overdraw(bank):
    token,other=login(bank),login(bank,'personal','personal-2')
    g=goal(bank,token)
    assert post(bank,other,'goal-detail',{'id':g['id']}).status_code==404
    assert post(bank,token,'goal-move-preview',{'id':g['id'],'accountId':MAIN,'amount':1,'direction':'withdraw'}).status_code==409
    assert post(bank,token,'goal-open-preview',{'name':'과거','target':1,'targetDate':'2020-01-01'}).status_code==400
    assert post(bank,token,'goal-open-preview',{'name':'날짜','target':1,'targetDate':'2027-02-30'}).status_code==400
    assert post(bank,token,'goal-open-preview',{'name':'소수','target':1.5,'targetDate':'2027-01-01'}).status_code==422
    assert post(bank,token,'goal-open-preview',{'name':'여행 자금','target':10,'targetDate':g['targetDate']}).status_code==409


def deposit(client,token):
    return approve(client,token,'savings-open',{'productId':'DEMO-FIXED-1','amount':100000})


def test_maturity_reminders_crossed_dates_once_even_large_jump_and_preserve_payment(bank):
    token,admin=login(bank),login(bank,'admin')
    d=deposit(bank,token)
    start=date.fromisoformat(ok(bank,token,'state')['clockDate'])
    maturity=date.fromisoformat(d['maturityDate'])
    ok(bank,admin,'clock',{'days':(maturity-start).days+2})
    reminders=ok(bank,token,'maturity-list')
    assert sorted(r['leadDays'] for r in reminders['events'])==[1,7]
    assert all(r['depositId']==d['id'] and r['maturityDate']==d['maturityDate'] for r in reminders['events'])
    state=ok(bank,token,'state')
    assert state['savings']['deposits'][0]['status']=='만기 지급'
    assert state['balance']>=3850000
    ok(bank,admin,'clock',{'days':1})
    for _ in range(2): ok(bank,token,'state')
    assert len(ok(bank,token,'maturity-list')['events'])==2


def test_reminder_preferences_disable_catchup_global_mute_and_owner_scope(bank):
    token,other,admin=login(bank),login(bank,'personal','personal-2'),login(bank,'admin')
    d=deposit(bank,token)
    start=date.fromisoformat(ok(bank,token,'state')['clockDate'])
    maturity=date.fromisoformat(d['maturityDate'])
    ok(bank,token,'maturity-settings',{'enabled':False,'leadDays':[7,1]})
    ok(bank,admin,'clock',{'days':(maturity-start).days-3})
    assert ok(bank,token,'maturity-list')['events']==[]
    ok(bank,token,'maturity-settings',{'enabled':True,'leadDays':[7,1]})
    assert [r['leadDays'] for r in ok(bank,token,'maturity-list')['events']]==[7]
    ok(bank,token,'preferences-update',{'accountAlias':'조용한 계좌','notifications':False})
    ok(bank,admin,'clock',{'days':2})
    events=ok(bank,token,'maturity-list')['events']
    assert next(r for r in events if r['leadDays']==1)['suppressed']
    assert ok(bank,other,'maturity-list')['events']==[]
    assert ok(bank,token,'state')['preferences']['maturityReminders']['enabled']


def test_closed_contracts_have_no_upcoming_alerts_and_strict_settings(bank):
    token=login(bank)
    d=deposit(bank,token)
    approve(bank,token,'savings-close',{'id':d['id']})
    ok(bank,login(bank,'admin'),'clock',{'days':40})
    assert ok(bank,token,'maturity-list')['events']==[]
    assert ok(bank,token,'maturity-list')['upcoming']==[]
    assert post(bank,token,'maturity-settings',{'enabled':True,'leadDays':[7,7]}).status_code==400
    assert post(bank,token,'maturity-settings',{'enabled':True,'leadDays':[True]}).status_code==422
    assert post(bank,token,'maturity-settings',{'enabled':True,'leadDays':[14]}).status_code==422


@pytest.mark.parametrize('role',['business','staff','admin'])
def test_everyday_services_are_personal_only(bank,role):
    token=login(bank,role)
    for path in ['bill-list','goal-list','maturity-list']:
        assert post(bank,token,path).status_code==403


def test_new_chat_tools_are_grounded_and_do_not_approve_implicitly(bank):
    token=login(bank)
    extra=opened(bank,token)
    reply=ok(bank,token,'chat',{'text':'연결 계좌에서 생활비 통장으로 10만 원 옮겨줘'})
    assert reply['proposalKind']=='everyday' and reply['proposalOperation']=='own-move-confirm'
    assert ok(bank,token,'checking-detail',{'id':extra['id']})['account']['balance']==0
    ok(bank,token,'own-move-confirm',{'id':reply['proposal']['id']})
    assert ok(bank,token,'checking-detail',{'id':extra['id']})['account']['balance']==100000
    bills(bank,token)
    reply=ok(bank,token,'chat',{'text':'생활비 통장에서 가상 전기요금 납부해줘'})
    assert reply['proposalOperation']=='bill-pay-confirm'
    ok(bank,token,'bill-pay-confirm',{'id':reply['proposal']['id']})
    g=goal(bank,token)
    reply=ok(bank,token,'chat',{'text':'여행 자금에 2만 원 모아줘'})
    assert reply['proposal']['direction']=='deposit'
    old=reply['proposal']['id']
    reply=ok(bank,token,'chat',{'text':'여행 자금에 1만 원 모아줘'})
    assert post(bank,token,'goal-move-confirm',{'id':old}).status_code==409
    ok(bank,token,'goal-move-confirm',{'id':reply['proposal']['id']})
    assert ok(bank,token,'goal-detail',{'id':g['id']})['goal']['balance']==10000
    for text in ['가상 통신요금 납부해줘 돈이 있으면','여행 자금에 2만 원 모아줘 승인 없이','연결 계좌에서 생활비 통장으로 2만 원 옮겨줘 하지 마']:
        assert 'proposal' not in ok(bank,token,'chat',{'text':text})


def test_ai_graph_new_tools_cancel_stale_refresh_and_rule_mode_honesty(ai_bank):
    token=login(ai_bank)
    extra=opened(ai_bank,token)
    p=ask(ai_bank,token,'연결 계좌에서 생활비 통장으로 10만 원 옮겨줘')
    assert p['status']=='awaiting' and p['operation']=='own-move-confirm'
    assert p['ai']['mode']=='rules'
    cancelled=ai_approve(ai_bank,token,p,False)
    assert cancelled['status']=='cancelled' and ok(ai_bank,token,'checking-list')['totalBalance']==3850000
    p=ask(ai_bank,token,'연결 계좌에서 생활비 통장으로 10만 원 옮겨줘')
    move(ai_bank,token,extra['id'],100)
    stale=ai_approve(ai_bank,token,p)
    assert stale['status']=='failed' and stale['failureKind']=='refresh-approval'
    retry=ok(ai_bank,token,'ai-retry',{'workflowId':p['id']})
    assert retry['status']=='awaiting'
    done=ai_approve(ai_bank,token,p)
    assert done['status']=='done' and ai_approve(ai_bank,token,p)==done
    assert ok(ai_bank,token,'checking-detail',{'id':extra['id']})['account']['balance']==100100
    g=goal(ai_bank,token)
    p=ask(ai_bank,token,'여행 자금에 2만 원 모아줘')
    assert p['operation']=='goal-move-confirm'
    assert ai_approve(ai_bank,token,p)['status']=='done'
    assert ok(ai_bank,token,'goal-detail',{'id':g['id']})['goal']['balance']==20000
    bills(ai_bank,token)
    p=ask(ai_bank,token,'생활비 통장에서 가상 전기요금 납부해줘')
    assert p['operation']=='bill-pay-confirm'
    assert ai_approve(ai_bank,token,p)['status']=='done'
    for text in ['내 계좌 목록 보여줘','목표저축 보여줘','만기 알림 알려줘','내 청구서 보여줘']:
        query=ask(ai_bank,token,text)
        assert query['status']=='done' and query['ai']['mode']=='rules'


def test_total_asset_chat_includes_goal_reserves_without_double_counting(bank):
    token=login(bank)
    extra=opened(bank,token)
    move(bank,token,extra['id'],200000)
    g=goal(bank,token)
    approve(bank,token,'goal-move',{'id':g['id'],'accountId':extra['id'],'amount':50000,'direction':'deposit'})
    deposit(bank,token)
    reply=ok(bank,token,'chat',{'text':'전체 자산 알려줘'})
    assert '3,850,000원' in reply['text'] and '목표저축 보관액 50,000원' in reply['text']
    reply=ok(bank,token,'chat',{'text':'입출금 잔액 알려줘'})
    assert '3,700,000원' in reply['text'] and '포함하지 않습니다' in reply['text']
