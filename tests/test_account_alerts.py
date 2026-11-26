import pytest
from sqlalchemy import event
from backend.db import transaction
from backend.models import NotificationRule
from test_api import bank,login,ok,post
from test_checking import MAIN,approve,opened,move
from test_alerts import create
from test_recurring import register
from test_funding_accounts import bind


def test_legacy_unscoped_rule_stays_primary_despite_changed_default_and_secondary_debit(bank):
    token=login(bank);source=opened(bank,token);move(bank,token,source['id'],100000)
    rule=create(bank,token,'large-outgoing',1000)
    with transaction(bank.app.state.engine) as s:
        row=s.get(NotificationRule,rule['id']);row.body={k:v for k,v in row.body.items() if k!='accountId'}
    approve(bank,token,'checking-default',{'id':source['id']})
    approve(bank,token,'transfer',{'recipient':'김하늘','amount':1000,'sourceAccountId':source['id']})
    assert not ok(bank,token,'alert-list')['events']
    approve(bank,token,'transfer',{'recipient':'김하늘','amount':1000,'sourceAccountId':MAIN})
    events=ok(bank,token,'alert-list')['events'];assert len(events)==1 and events[0]['accountId']==MAIN


def test_selected_balance_crossing_exact_boundary_credit_and_repeated_confirmation(bank):
    token=login(bank);source=opened(bank,token);move(bank,token,source['id'],100000)
    create(bank,token,threshold=50000,accountId=source['id'])
    approve(bank,token,'own-move',{'fromAccountId':source['id'],'toAccountId':MAIN,'amount':50000})
    assert not ok(bank,token,'alert-list')['events']
    approve(bank,token,'transfer',{'recipient':'김하늘','amount':1,'sourceAccountId':source['id']})
    events=ok(bank,token,'alert-list')['events'];assert len(events)==1 and events[0]['balanceAfter']==49999 and events[0]['account']['id']==source['id']
    move(bank,token,source['id'],1)
    approve(bank,token,'transfer',{'recipient':'김하늘','amount':1,'sourceAccountId':source['id']})
    assert len(ok(bank,token,'alert-list')['events'])==2


@pytest.mark.parametrize('kind',['bill','goal','own'])
def test_selected_cash_debit_source_filters_trigger_only_committed_kind(bank,kind):
    token=login(bank);source=opened(bank,token);move(bank,token,source['id'],100000)
    create(bank,token,'large-outgoing',10000,accountId=source['id'],sourceKind=kind)
    if kind=='bill':
        approve(bank,token,'bill-import',{});bill=ok(bank,token,'bill-list')['bills'][0]
        approve(bank,token,'bill-pay',{'id':bill['id'],'accountId':source['id']})
    elif kind=='goal':
        from datetime import date,timedelta
        target=(date.fromisoformat(ok(bank,token,'state')['clockDate'])+timedelta(days=100)).isoformat()
        goal=approve(bank,token,'goal-open',{'name':'계좌 알림 목표','target':100000,'targetDate':target})
        approve(bank,token,'goal-move',{'id':goal['id'],'accountId':source['id'],'amount':10000,'direction':'deposit'})
    else:approve(bank,token,'own-move',{'fromAccountId':source['id'],'toAccountId':MAIN,'amount':10000})
    events=ok(bank,token,'alert-list')['events'];assert len(events)==1 and events[0]['sourceKind']==kind and events[0]['accountId']==source['id']


def test_card_alert_uses_actual_discounted_debit_and_does_not_fire_on_refund(bank):
    token=login(bank);source=opened(bank,token);move(bank,token,source['id'],100000)
    approve(bank,token,'card-product',{'productId':'CHECK-DAILY'});bind(bank,token,'card',source['id'])
    high=create(bank,token,'large-outgoing',99000,accountId=source['id'],sourceKind='card')
    low=create(bank,token,'large-outgoing',98000,accountId=source['id'],sourceKind='card')
    paid=approve(bank,token,'card-payment',{'merchant':'합성 식당','amount':100000,'category':'food'})
    events=ok(bank,token,'alert-list')['events'];assert len(events)==1 and events[0]['ruleId']==low['id'] and events[0]['amount']==98000
    approve(bank,token,'card-cancel',{'id':paid['id']});assert len(ok(bank,token,'alert-list')['events'])==1


def test_service_binding_change_does_not_retarget_account_rule(bank):
    token=login(bank);first,second=opened(bank,token),opened(bank,token,'다른 카드 출금')
    move(bank,token,first['id'],10000);move(bank,token,second['id'],10000)
    rule=create(bank,token,'large-outgoing',1000,accountId=first['id'],sourceKind='card')
    bind(bank,token,'card',second['id']);approve(bank,token,'card-payment',{'merchant':'다른 계좌','amount':1000,'category':'other'})
    assert not ok(bank,token,'alert-list')['events']
    bind(bank,token,'card',first['id']);approve(bank,token,'card-payment',{'merchant':'지정 계좌','amount':1000,'category':'other'})
    assert ok(bank,token,'alert-list')['rules'][0]['accountId']==first['id'] and len(ok(bank,token,'alert-list')['events'])==1


def test_update_without_account_preserves_target_foreign_and_closed_targets_rejected(bank):
    token,other=login(bank),login(bank,'personal','personal-2');source=opened(bank,token)
    rule=create(bank,token,'large-outgoing',1000,accountId=source['id'])
    values={k:rule[k] for k in ('id','revision','name','kind','threshold','sourceKind','enabled')}
    assert ok(bank,token,'alert-update',{**values,'enabled':False})['accountId']==source['id']
    assert post(bank,other,'alert-create',{'name':'권한 오류','kind':'large-outgoing','threshold':1,'accountId':source['id']}).status_code==404
    approve(bank,token,'checking-close',{'id':source['id']})
    assert post(bank,token,'alert-create',{'name':'해지 오류','kind':'large-outgoing','threshold':1,'accountId':source['id']}).status_code==409


def test_secondary_automatic_debit_alert_owner_and_immutable_name_snapshot(bank):
    token,other,admin=login(bank),login(bank,'personal','personal-2'),login(bank,'admin')
    source=opened(bank,token);move(bank,token,source['id'],10000)
    create(bank,token,'large-outgoing',1000,accountId=source['id'],sourceKind='transfer');register(bank,token,amount=1000,remainingRuns=1,sourceAccountId=source['id'])
    ok(bank,admin,'clock',{'days':1});assert not ok(bank,other,'alert-list')['events']
    current=ok(bank,token,'checking-detail',{'id':source['id']})['account'];ok(bank,token,'checking-rename',{'id':source['id'],'revision':current['revision'],'name':'바뀐 통장 이름'})
    event=ok(bank,token,'alert-list')['events'][0]
    assert event['account']['name']=='생활비 통장' and event['accountId']==source['id']


def test_account_close_declares_and_disables_target_alerts_with_history_and_stale_guard(bank):
    token=login(bank);source=opened(bank,token)
    close=ok(bank,token,'checking-close-preview',{'id':source['id']});rule=create(bank,token,threshold=1000,accountId=source['id'])
    assert post(bank,token,'checking-close-confirm',{'id':close['id']}).status_code==409
    p=ok(bank,token,'checking-close-preview',{'id':source['id']});assert [r['id'] for r in p['alertRules']]==[rule['id']]
    result=ok(bank,token,'checking-close-confirm',{'id':p['id']});assert result['disabledAlertIds']==[rule['id']]
    current=ok(bank,token,'alert-list')['rules'][0]
    assert not current['enabled'] and current['account']['status']=='해지 완료' and current['changes'][-1]['action']=='입출금계좌 해지로 중지'
    values={k:current[k] for k in ('id','revision','name','kind','threshold','sourceKind','enabled','accountId')}
    assert post(bank,token,'alert-update',{**values,'enabled':True}).status_code==409
    assert ok(bank,token,'alert-update',{**values,'enabled':True,'accountId':MAIN})['accountId']==MAIN


def test_app_notifications_off_and_failed_withdrawal_do_not_create_wrong_account_notice(bank):
    token=login(bank);source=opened(bank,token);move(bank,token,source['id'],10000)
    ok(bank,token,'preferences-update',{'accountAlias':'온결','notifications':False});before=len(ok(bank,token,'state')['notifications'])
    create(bank,token,'large-outgoing',5000,accountId=source['id'])
    assert post(bank,token,'transfer-preview',{'recipient':'잔액 부족','amount':20000,'sourceAccountId':source['id']}).status_code in {400,409}
    assert not ok(bank,token,'alert-list')['events']
    approve(bank,token,'transfer',{'recipient':'김하늘','amount':5000,'sourceAccountId':source['id']})
    event=ok(bank,token,'alert-list')['events'][0];assert event['accountId']==source['id'] and not event['noticeCreated']
    assert len(ok(bank,token,'state')['notifications'])==before


def test_alert_insertion_failure_rolls_back_selected_account_bill_and_receipt(bank):
    token=login(bank);source=opened(bank,token);move(bank,token,source['id'],100000)
    approve(bank,token,'bill-import',{});bill=ok(bank,token,'bill-list')['bills'][0]
    create(bank,token,'large-outgoing',1000,accountId=source['id'],sourceKind='bill')
    p=ok(bank,token,'bill-pay-preview',{'id':bill['id'],'accountId':source['id']})
    def fail(connection,cursor,statement,parameters,context,many):
        if statement.startswith('INSERT INTO notification_events'):raise RuntimeError('synthetic selected account alert storage failure')
    event.listen(bank.app.state.engine,'before_cursor_execute',fail)
    try:
        with pytest.raises(RuntimeError):ok(bank,token,'bill-pay-confirm',{'id':p['id']})
    finally:event.remove(bank.app.state.engine,'before_cursor_execute',fail)
    assert ok(bank,token,'checking-detail',{'id':source['id']})['account']['balance']==100000
    assert next(b for b in ok(bank,token,'bill-list')['bills'] if b['id']==bill['id'])['status']=='미납'
    assert not ok(bank,token,'ledger-search',{'kind':'bill'})['transactions']
    ok(bank,token,'bill-pay-confirm',{'id':p['id']})
    assert len(ok(bank,token,'alert-list')['events'])==1
