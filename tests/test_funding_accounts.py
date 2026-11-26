from concurrent.futures import ThreadPoolExecutor
import pytest
from backend.db import transaction
from backend.models import CardPayment,Preview
from test_api import bank,login,ok,post
from test_checking import MAIN,approve,opened,move
from test_recurring import register,params


def bind(client,token,service,identifier):
    revision=ok(client,token,'funding-settings')['revision']
    return approve(client,token,'funding-change',{'service':service,'accountId':identifier,'revision':revision,'reason':'출금 계좌 명시 변경'})


def balance(client,token,identifier):
    return ok(client,token,'checking-detail',{'id':identifier})['account']['balance']


def test_original_defaults_and_preview_no_money_move_confirm_once_history(bank):
    token=login(bank);source=opened(bank,token)
    settings=ok(bank,token,'funding-settings')
    assert settings['revision']==0 and {r['account']['id'] for r in settings['services']}=={MAIN}
    p=ok(bank,token,'funding-change-preview',{'service':'savings','accountId':source['id'],'revision':0,'reason':'새 가입 출금 분리'})
    assert ok(bank,token,'state')['paymentAccounts']['savings']==MAIN
    result=ok(bank,token,'funding-change-confirm',{'id':p['id']})
    assert ok(bank,token,'funding-change-confirm',{'id':p['id']})==result
    settings=ok(bank,token,'funding-settings')
    assert settings['revision']==1 and len(settings['changes'])==1 and settings['changes'][0]['reason']=='새 가입 출금 분리'
    assert ok(bank,token,'state')['checking']['totalBalance']==3850000


def test_concurrent_setting_confirmations_require_fresh_approval(bank):
    token=login(bank);source=opened(bank,token)
    previews=[ok(bank,token,'funding-change-preview',{'service':service,'accountId':source['id'],'revision':0,'reason':'동시 연결 검토'}) for service in ['card','savings']]
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(lambda p:post(bank,token,'funding-change-confirm',{'id':p['id']}),previews))
    assert sorted(r.status_code for r in results)==[200,409]
    assert len(ok(bank,token,'funding-settings')['changes'])==1


def test_bindings_prevent_zero_account_closure_and_closed_source_confirmation(bank):
    token=login(bank);source=opened(bank,token)
    close=ok(bank,token,'checking-close-preview',{'id':source['id']})
    bind(bank,token,'card',source['id'])
    assert post(bank,token,'checking-close-confirm',{'id':close['id']}).status_code==409
    assert post(bank,token,'checking-close-preview',{'id':source['id']}).status_code==409
    bind(bank,token,'card',MAIN)
    p=ok(bank,token,'funding-change-preview',{'service':'savings','accountId':source['id'],'revision':2,'reason':'해지 전 미확정 연결'})
    approve(bank,token,'checking-close',{'id':source['id']})
    assert post(bank,token,'funding-change-confirm',{'id':p['id']}).status_code==409


@pytest.mark.parametrize('role',['business','staff','admin'])
def test_customer_only_settings_and_no_other_customer_binding(bank,role):
    token=login(bank,role)
    assert post(bank,token,'funding-settings').status_code==403
    assert post(bank,token,'funding-change-preview',{'service':'card','accountId':MAIN,'revision':0,'reason':'다른 역할'}).status_code==403


def test_foreign_closed_and_strict_fields_do_not_change_settings(bank):
    token,other=login(bank),login(bank,'personal','personal-2');source=opened(bank,token)
    data={'service':'card','accountId':source['id'],'revision':0,'reason':'검토'}
    assert post(bank,other,'funding-change-preview',data).status_code==404
    for bad in [{'revision':True},{'accountId':True},{'reason':' '},{'service':'foreign'},{'owner':'customer-2'}]:
        assert post(bank,token,'funding-change-preview',{**data,**bad}).status_code==422
    approve(bank,token,'checking-close',{'id':source['id']})
    assert post(bank,token,'funding-change-preview',data).status_code==409
    assert ok(bank,token,'funding-settings')['revision']==0


def test_future_card_payments_use_binding_old_refund_uses_original_account(bank):
    token=login(bank);first,second=opened(bank,token),opened(bank,token,'새 카드 출금')
    move(bank,token,first['id'],100000);approve(bank,token,'card-product',{'productId':'CHECK-DAILY'})
    bind(bank,token,'card',first['id'])
    payment=approve(bank,token,'card-payment',{'merchant':'예시 식당','amount':100000,'category':'food'})
    assert payment['netAmount']==98000 and payment['sourceAccountId']==first['id'] and balance(bank,token,first['id'])==2000
    bind(bank,token,'card',second['id'])
    assert post(bank,token,'card-payment-preview',{'merchant':'가상 가게','amount':3000,'category':'food'}).status_code==409
    refund=approve(bank,token,'card-cancel',{'id':payment['id']})
    assert refund['sourceAccountId']==first['id'] and balance(bank,token,first['id'])==100000 and balance(bank,token,second['id'])==0
    assert ok(bank,token,'state')['balance']==3750000
    rows=ok(bank,token,'ledger-search',{'accountId':first['id']})['transactions']
    assert len([r for r in rows if r['kind']=='card'])==2 and all(r['amount']==98000 for r in rows if r['kind']=='card')
    assert not [r for r in ok(bank,token,'ledger-search',{'accountId':second['id']})['transactions'] if r['kind']=='card']
    assert ok(bank,token,'state')['card']['benefits']['productDiscountUsed']==0


def test_card_binding_change_rejects_old_payment_and_cancel_approval(bank):
    token=login(bank);source=opened(bank,token)
    old=approve(bank,token,'card-payment',{'merchant':'예시','amount':1000,'category':'other'})
    pending=ok(bank,token,'card-payment-preview',{'merchant':'예시','amount':1000,'category':'other'})
    cancel=ok(bank,token,'card-cancel-preview',{'id':old['id']})
    bind(bank,token,'card',source['id'])
    assert post(bank,token,'card-payment-confirm',{'id':pending['id']}).status_code==409
    assert post(bank,token,'card-cancel-confirm',{'id':cancel['id']}).status_code==409
    assert approve(bank,token,'card-cancel',{'id':old['id']})['sourceAccountId']==MAIN


def test_legacy_card_without_source_refunds_primary_after_new_binding(bank):
    token=login(bank);source=opened(bank,token)
    old=approve(bank,token,'card-payment',{'merchant':'구버전 합성 결제','amount':1000,'category':'other'})
    with transaction(bank.app.state.engine) as s:
        row=s.get(CardPayment,old['id']);row.body={k:v for k,v in row.body.items() if k not in {'sourceAccountId','sourceAccount'}}
    bind(bank,token,'card',source['id'])
    approve(bank,token,'card-cancel',{'id':old['id']})
    assert ok(bank,token,'state')['balance']==3850000 and balance(bank,token,source['id'])==0


def test_uncancelled_card_payment_prevents_original_account_closure(bank):
    token=login(bank);source=opened(bank,token);move(bank,token,source['id'],1000)
    bind(bank,token,'card',source['id'])
    payment=approve(bank,token,'card-payment',{'merchant':'예시','amount':1000,'category':'other'})
    bind(bank,token,'card',MAIN)
    assert balance(bank,token,source['id'])==0 and post(bank,token,'checking-close-preview',{'id':source['id']}).status_code==409
    approve(bank,token,'card-cancel',{'id':payment['id']})
    approve(bank,token,'own-move',{'fromAccountId':source['id'],'toAccountId':MAIN,'amount':1000})
    assert approve(bank,token,'checking-close',{'id':source['id']})['status']=='해지 완료'


def test_new_savings_default_and_explicit_account_and_old_close_are_separate(bank):
    token,admin=login(bank),login(bank,'admin');first,second=opened(bank,token),opened(bank,token,'새 가입 계좌')
    move(bank,token,first['id'],100000);bind(bank,token,'savings',first['id'])
    old=approve(bank,token,'savings-open',{'productId':'DEMO-FIXED-6','amount':50000})
    bind(bank,token,'savings',second['id'])
    assert post(bank,token,'savings-open-preview',{'productId':'DEMO-FIXED-6','amount':10000}).status_code==409
    quote=ok(bank,token,'product-calculate',{'productId':'DEMO-FIXED-6','amount':10000,'sourceAccountId':first['id']})
    assert quote['eligibility']['canOpen'] and quote['eligibility']['sourceAccount']['id']==first['id']
    new=approve(bank,token,'savings-open',{'productId':'DEMO-FIXED-6','amount':10000,'sourceAccountId':first['id']})
    ok(bank,admin,'clock',{'days':2})
    closed=approve(bank,token,'savings-close',{'id':old['id']})
    assert closed['sourceAccountId']==first['id'] and balance(bank,token,second['id'])==0
    assert balance(bank,token,first['id'])==90000+closed['payout']['interest']
    assert ok(bank,token,'statement',{'kind':'term-deposit','depositId':new['id']})['sourceAccountId']==first['id']


def test_installment_source_is_frozen_after_default_change_and_projection_matches(bank):
    token,admin=login(bank),login(bank,'admin');source=opened(bank,token);move(bank,token,source['id'],10000)
    bind(bank,token,'savings',source['id'])
    deposit=approve(bank,token,'savings-open',{'productId':'DEMO-MONTHLY-3-COMPLETE','amount':10000})
    bind(bank,token,'savings',MAIN)
    assert post(bank,token,'checking-close-preview',{'id':source['id']}).status_code==409
    forecast=ok(bank,token,'financial-summary',{'horizon':90})['projection']
    assert forecast['insufficientCount']==2 and all(e['accountId']==source['id'] for e in forecast['events'])
    ok(bank,admin,'clock',{'days':90})
    assert {p['id']:p['projectedBalance'] for p in forecast['accountProjections']}=={a['id']:a['balance'] for a in ok(bank,token,'checking-list')['accounts']}
    ok(bank,admin,'clock',{'days':10})
    detail=ok(bank,token,'savings-account-detail',{'id':deposit['id']})
    assert detail['account']['status']=='만기 지급' and detail['account']['sourceAccountId']==source['id']
    assert detail['missedOccurrences']==2 and detail['account']['payout']['appliedBps']==280
    assert balance(bank,token,source['id'])==detail['account']['payout']['payout']
    assert ok(bank,token,'state')['balance']==3840000


def test_savings_selected_account_ledger_certificate_and_assets_preserved(bank):
    token=login(bank);source=opened(bank,token);move(bank,token,source['id'],100000)
    opened_deposit=approve(bank,token,'savings-open',{'productId':'DEMO-FIXED-1','amount':10000,'sourceAccountId':source['id']})
    state=ok(bank,token,'state')
    assert state['portfolio']['totalAssets']==3850000 and state['savings']['totalAssets']==3850000
    row=ok(bank,token,'checking-detail',{'id':source['id']})['account']
    ok(bank,token,'checking-rename',{'id':source['id'],'revision':row['revision'],'name':'이름 바뀐 계좌'})
    cert=ok(bank,token,'statement',{'kind':'term-deposit','depositId':opened_deposit['id']})
    assert cert['sourceAccount']['name']=='생활비 통장'
    closed=approve(bank,token,'savings-close',{'id':opened_deposit['id']})
    assert closed['payoutAccount']['name']=='이름 바뀐 계좌'
    ledger=ok(bank,token,'ledger-search',{'accountId':source['id']})['transactions']
    assert len([r for r in ledger if r['kind']=='savings'])==2


def test_schedule_and_recurring_defaults_only_affect_new_previews(bank):
    token=login(bank);source=opened(bank,token)
    old=ok(bank,token,'schedule-preview',{'recipient':'원래 계좌','amount':1,'days':1})
    old_repeat=ok(bank,token,'recurring-preview',params(bank,token))
    bind(bank,token,'schedule',source['id']);bind(bank,token,'recurring',source['id'])
    assert ok(bank,token,'schedule-confirm',{'id':old['id']})['sourceAccountId']==MAIN
    assert ok(bank,token,'recurring-confirm',{'id':old_repeat['id']})['sourceAccountId']==MAIN
    assert ok(bank,token,'schedule-preview',{'recipient':'새 계좌','amount':1,'days':1})['sourceAccountId']==source['id']
    assert register(bank,token)['sourceAccountId']==source['id']


def test_legacy_recurring_approval_without_account_never_silently_uses_new_default(bank):
    token=login(bank);source=opened(bank,token)
    p=ok(bank,token,'recurring-preview',params(bank,token))
    with transaction(bank.app.state.engine) as s:
        row=s.get(Preview,p['id']);row.body={k:v for k,v in row.body.items() if k not in {'sourceAccountId','sourceAccount'}}
    bind(bank,token,'recurring',source['id'])
    assert ok(bank,token,'recurring-confirm',{'id':p['id']})['sourceAccountId']==MAIN


def test_funding_state_and_admin_card_inspection_are_owner_scoped(bank):
    token,other,admin=login(bank),login(bank,'personal','personal-2'),login(bank,'admin');source=opened(bank,token)
    bind(bank,token,'card',source['id'])
    assert ok(bank,other,'state')['paymentAccounts']['card']==MAIN
    cards=ok(bank,admin,'state')['cards']
    assert next(c for c in cards if c['customerId']=='customer-1')['sourceAccount']['id']==source['id']
    assert next(c for c in cards if c['customerId']=='customer-2')['sourceAccount']['id']==MAIN
