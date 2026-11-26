from concurrent.futures import ThreadPoolExecutor
from datetime import date,timedelta
import pytest
from test_api import bank,login,ok,post
from test_ai import ai_bank,ask,approve as ai_approve
from test_checking import approve


def payload(client,token,identifier='DEMO-FIXED-6',family='savings',days=0,**changes):
    detail=ok(client,token,'product-admin-detail',{'family':family,'productId':identifier})
    product=detail['latest']
    keys=['annualBps','earlyBps','minimum','maximum','completionBonusBps'] if family=='savings' else ['rateBps','monthlyCap','minimumPayment','categories']
    terms={key:product.get(key,0) for key in keys}
    terms.update(changes)
    return {'family':family,'productId':identifier,'registryRevision':detail['registryRevision'],
            'effectiveDate':(date.fromisoformat(detail['clockDate'])+timedelta(days=days)).isoformat(),
            'availableForNew':product.get('availableForNew',True),'reason':'가상 조건 개정 확인',family:terms}


def revise(client,admin,**kwargs):
    data=payload(client,admin,**kwargs)
    return approve(client,admin,'product-revision',data)


def test_admin_preview_read_only_confirm_once_history_and_owner_balances_unchanged(bank):
    admin,token=login(bank,'admin'),login(bank)
    p=ok(bank,admin,'product-revision-preview',payload(bank,admin,annualBps=425))
    assert ok(bank,token,'product-detail',{'productId':'DEMO-FIXED-6'})['product']['annualBps']==300
    result=ok(bank,admin,'product-revision-confirm',{'id':p['id']})
    assert ok(bank,admin,'product-revision-confirm',{'id':p['id']})==result
    d=ok(bank,admin,'product-admin-detail',{'family':'savings','productId':'DEMO-FIXED-6'})
    assert len(d['history'])==1 and d['current']['version']==2 and d['current']['annualBps']==425
    assert d['history'][0]['by']=='admin-1' and d['history'][0]['reason']=='가상 조건 개정 확인'
    assert ok(bank,token,'state')['balance']==3850000


def test_new_deposit_terms_existing_contract_and_close_preview_are_preserved(bank):
    admin,token=login(bank,'admin'),login(bank)
    old=approve(bank,token,'savings-open',{'productId':'DEMO-FIXED-6','amount':100000})
    close=ok(bank,token,'savings-close-preview',{'id':old['id']})
    revise(bank,admin,annualBps=450,earlyBps=75)
    assert ok(bank,token,'savings-account-detail',{'id':old['id']})['account']['contract']==old['contract']
    closed=ok(bank,token,'savings-close-confirm',{'id':close['id']})
    assert closed['contract']['version']==1 and closed['payout']['appliedBps']==50
    new=approve(bank,token,'savings-open',{'productId':'DEMO-FIXED-6','amount':100000})
    assert new['contract']['version']==2 and new['contract']['annualBps']==450
    assert ok(bank,token,'statement',{'kind':'term-deposit','depositId':old['id']})['contract']==old['contract']


def test_effective_date_active_on_boundary_and_old_preview_rejected(bank):
    admin,token=login(bank,'admin'),login(bank)
    revise(bank,admin,days=2,annualBps=475)
    assert ok(bank,token,'product-detail',{'productId':'DEMO-FIXED-6'})['product']['version']==1
    old=ok(bank,token,'savings-open-preview',{'productId':'DEMO-FIXED-6','amount':100000})
    ok(bank,admin,'clock',{'days':1})
    assert ok(bank,token,'product-detail',{'productId':'DEMO-FIXED-6'})['product']['annualBps']==300
    ok(bank,admin,'clock',{'days':1})
    assert post(bank,token,'savings-open-confirm',{'id':old['id']}).status_code==409
    assert ok(bank,token,'product-detail',{'productId':'DEMO-FIXED-6'})['product']['annualBps']==475
    assert ok(bank,token,'state')['balance']==3850000


def test_same_day_revision_invalidates_unconfirmed_product_only(bank):
    admin,token=login(bank,'admin'),login(bank)
    old=ok(bank,token,'savings-open-preview',{'productId':'DEMO-FIXED-6','amount':100000})
    transfer=ok(bank,token,'transfer-preview',{'recipient':'김하늘','amount':1000})
    revise(bank,admin,annualBps=400)
    assert post(bank,token,'savings-open-confirm',{'id':old['id']}).status_code==409
    assert ok(bank,token,'transfer-confirm',{'id':transfer['id']})['amount']==1000


def test_cancel_future_preserves_history_version_numbers_and_does_not_apply(bank):
    admin,token=login(bank,'admin'),login(bank)
    future=revise(bank,admin,days=5,annualBps=450)
    cannot=payload(bank,admin,annualBps=400)
    assert post(bank,admin,'product-revision-preview',cannot).status_code==409
    current=ok(bank,admin,'product-admin-list')['registryRevision']
    approve(bank,admin,'product-revision-cancel',{'revisionId':future['id'],'registryRevision':current,'reason':'예약 조건 재검토'})
    replacement=revise(bank,admin,annualBps=400)
    assert replacement['version']==3
    d=ok(bank,admin,'product-admin-detail',{'family':'savings','productId':'DEMO-FIXED-6'})
    assert next(r for r in d['history'] if r['version']==2)['status']=='예약 취소'
    ok(bank,admin,'clock',{'days':6})
    assert ok(bank,token,'product-detail',{'productId':'DEMO-FIXED-6'})['product']['annualBps']==400
    assert post(bank,admin,'product-revision-cancel-preview',{'revisionId':replacement['id'],'registryRevision':d['registryRevision'],'reason':'현재 조건 취소'}).status_code==409


def test_new_sales_stop_keeps_existing_installment_contract_and_payment_schedule(bank):
    admin,token=login(bank,'admin'),login(bank)
    old=approve(bank,token,'savings-open',{'productId':'DEMO-MONTHLY-3-COMPLETE','amount':10000})
    data=payload(bank,admin,identifier='DEMO-MONTHLY-3-COMPLETE',completionBonusBps=100)
    data['availableForNew']=False
    approve(bank,admin,'product-revision',data)
    d=ok(bank,token,'product-detail',{'productId':data['productId']})
    assert not d['eligibility']['canOpen'] and not d['product']['availableForNew']
    assert post(bank,token,'savings-open-preview',{'productId':data['productId'],'amount':10000}).status_code==409
    assert 'proposal' not in ok(bank,token,'chat',{'text':'온결 완납 적금 매달 1만 원 가입해줘'})
    ok(bank,admin,'clock',{'days':32})
    saved=ok(bank,token,'savings-account-detail',{'id':old['id']})['account']
    assert saved['contract']==old['contract'] and saved['principal']==20000
    ok(bank,admin,'clock',{'days':65})
    matured=ok(bank,token,'savings-account-detail',{'id':old['id']})['account']
    assert matured['payout']['appliedBps']==320 and matured['contract']['completionBonusBps']==40


def test_card_opt_in_revision_preserves_past_payments_refund_and_monthly_usage(bank):
    admin,token=login(bank,'admin'),login(bank)
    approve(bank,token,'card-product',{'productId':'CHECK-DAILY'})
    old=approve(bank,token,'card-payment',{'merchant':'예시 식당','amount':100000,'category':'food'})
    assert old['discountAmount']==2000
    revise(bank,admin,identifier='CHECK-DAILY',family='card',rateBps=500,monthlyCap=3000)
    current=ok(bank,token,'card-products')['benefits']['product']
    assert current['version']==1 and current['rateBps']==200
    reply=ok(bank,token,'chat',{'text':'내 카드 식비 10만 원 혜택 알려줘'})
    assert reply['cardBenefitQuotes'][0]['discountAmount']==2000
    approve(bank,token,'card-product',{'productId':'CHECK-DAILY'})
    new=approve(bank,token,'card-payment',{'merchant':'예시 가게','amount':100000,'category':'food'})
    assert new['discountAmount']==1000 and new['benefitContract']['version']==2
    refunded=approve(bank,token,'card-cancel',{'id':old['id']})
    assert refunded['netAmount']==98000 and refunded['benefitContract']==old['benefitContract']
    assert ok(bank,token,'card-products')['benefits']['productDiscountRemaining']==2000


def test_card_catalog_sale_stop_does_not_stop_existing_card_payment_or_refund(bank):
    admin,token=login(bank,'admin'),login(bank)
    approve(bank,token,'card-product',{'productId':'CHECK-MOVE'})
    pending=ok(bank,token,'card-payment-preview',{'merchant':'버스','amount':20000,'category':'transport'})
    change=ok(bank,token,'card-product-preview',{'productId':'CHECK-SHOP'})
    data=payload(bank,admin,identifier='CHECK-SHOP',family='card');data['availableForNew']=False
    approve(bank,admin,'product-revision',data)
    assert post(bank,token,'card-product-confirm',{'id':change['id']}).status_code==409
    assert ok(bank,token,'card-payment-confirm',{'id':pending['id']})['discountAmount']==1000
    data=payload(bank,admin,identifier='CHECK-MOVE',family='card');data['availableForNew']=False
    approve(bank,admin,'product-revision',data)
    assert approve(bank,token,'card-payment',{'merchant':'지하철','amount':20000,'category':'transport'})['discountAmount']==1000
    assert 'proposal' not in ok(bank,token,'chat',{'text':'온결 쇼핑 체크로 바꿔줘'})


def test_concurrent_admin_previews_and_stale_editor_only_one_revision(bank):
    admin=login(bank,'admin')
    data=payload(bank,admin,annualBps=450)
    previews=[ok(bank,admin,'product-revision-preview',data) for _ in range(2)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda p:post(bank,admin,'product-revision-confirm',{'id':p['id']}),previews))
    assert sorted(r.status_code for r in results)==[200,409]
    assert post(bank,admin,'product-revision-preview',data).status_code==409
    assert len(ok(bank,admin,'product-admin-detail',{'family':'savings','productId':data['productId']})['history'])==1


@pytest.mark.parametrize('role',['personal','business','staff'])
def test_only_admin_can_read_or_publish_catalog_history(bank,role):
    token=login(bank,role)
    assert post(bank,token,'product-admin-list').status_code==403
    assert post(bank,token,'product-admin-detail',{'family':'card','productId':'CHECK-DAILY'}).status_code==403


@pytest.mark.parametrize('changes',[{'annualBps':True},{'annualBps':3.5},{'annualBps':2001},{'minimum':0}])
def test_strict_conditions_reject_bad_types_and_ranges(bank,changes):
    admin=login(bank,'admin')
    assert post(bank,admin,'product-revision-preview',payload(bank,admin,**changes)).status_code==422


def test_cross_field_validation_noop_bad_dates_and_immutable_identity(bank):
    admin=login(bank,'admin')
    assert post(bank,admin,'product-revision-preview',payload(bank,admin)).status_code==400
    for changes in [{'annualBps':200,'earlyBps':300},{'minimum':20000,'maximum':10000},{'completionBonusBps':50}]:
        assert post(bank,admin,'product-revision-preview',payload(bank,admin,**changes)).status_code==400
    data=payload(bank,admin,annualBps=400);data['effectiveDate']='2027-02-30'
    assert post(bank,admin,'product-revision-preview',data).status_code==400
    data=payload(bank,admin,annualBps=400);data['savings']['months']=1
    assert post(bank,admin,'product-revision-preview',data).status_code==422
    data=payload(bank,admin,identifier='CHECK-DAILY',family='card',categories=['food','food'])
    assert post(bank,admin,'product-revision-preview',data).status_code==400


def test_ai_refresh_uses_latest_catalog_without_changing_existing_contract(ai_bank):
    admin,token=login(ai_bank,'admin'),login(ai_bank)
    old=approve(ai_bank,token,'savings-open',{'productId':'DEMO-FIXED-6','amount':100000})
    pending=ask(ai_bank,token,'온결 차곡 예금 10만 원 가입해줘')
    assert pending['status']=='awaiting'
    revise(ai_bank,admin,annualBps=450)
    failed=ai_approve(ai_bank,token,pending)
    assert failed['status']=='failed' and failed['failureKind']=='refresh-approval'
    retried=ok(ai_bank,token,'ai-retry',{'workflowId':pending['id']})
    assert retried['proposal']['contract']['annualBps']==450
    assert ai_approve(ai_bank,token,pending)['status']=='done'
    assert ok(ai_bank,token,'savings-account-detail',{'id':old['id']})['account']['contract']['annualBps']==300


def test_marketing_and_new_eligibility_match_revised_minimum_and_removed_bonus(bank):
    admin,token=login(bank,'admin'),login(bank)
    revise(bank,admin,identifier='DEMO-MONTHLY-12-START',minimum=20000)
    detail=ok(bank,token,'product-detail',{'productId':'DEMO-MONTHLY-12-START'})
    assert '20,000원' in detail['product']['summary'] and '1천' not in detail['product']['summary']
    assert post(bank,token,'savings-open-preview',{'productId':'DEMO-MONTHLY-12-START','amount':1000}).status_code==400
    reply=ok(bank,token,'chat',{'text':'온결 첫걸음 적금 가입 조건 알려줘'})
    assert '20,000원' in reply['text']
    revise(bank,admin,identifier='DEMO-MONTHLY-3-COMPLETE',completionBonusBps=0)
    product=ok(bank,token,'product-detail',{'productId':'DEMO-MONTHLY-3-COMPLETE'})['product']
    assert '우대' not in product['summary'] and product['maximumAnnualBps']==product['annualBps']
    assert '별도 우대조건이 없는 기본 금리 상품입니다.' in product['terms']
