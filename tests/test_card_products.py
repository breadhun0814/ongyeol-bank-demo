from uuid import uuid4
import pytest

from backend.db import transaction
from backend.models import Preview
from test_api import bank,login,ok,post


def switch(client,token,product):
    p=ok(client,token,'card-product-preview',{'productId':product})
    result=ok(client,token,'card-product-confirm',{'id':p['id']})
    assert ok(client,token,'card-product-confirm',{'id':p['id']})==result
    return result


def pay(client,token,amount=100000,category='food'):
    p=ok(client,token,'card-payment-preview',{'merchant':'합성 가맹점','amount':amount,'category':category})
    result=ok(client,token,'card-payment-confirm',{'id':p['id']})
    assert ok(client,token,'card-payment-confirm',{'id':p['id']})==result
    return result


def cancel(client,token,payment):
    p=ok(client,token,'card-cancel-preview',{'id':payment['id']})
    result=ok(client,token,'card-cancel-confirm',{'id':p['id']})
    assert ok(client,token,'card-cancel-confirm',{'id':p['id']})==result
    return result


def test_four_products_simulation_no_money_and_grounded_discount(bank):
    token=login(bank)
    products=ok(bank,token,'card-products')
    assert len(products['products'])==4 and products['benefits']['product']['id']=='CHECK-BASIC'
    q=ok(bank,token,'card-benefit-quote',{'productId':'CHECK-DAILY','amount':100001,'category':'food'})
    assert q['discountAmount']==2000 and q['netAmount']==98001
    assert ok(bank,token,'card-benefit-quote',{'productId':'CHECK-DAILY','amount':999,'category':'food'})['discountAmount']==0
    assert ok(bank,token,'card-benefit-quote',{'productId':'CHECK-DAILY','amount':10000,'category':'transport'})['discountAmount']==0
    assert ok(bank,token,'state')['balance']==3850000


def test_discount_actual_debit_refund_ledger_and_contract_preserved(bank):
    token=login(bank)
    switch(bank,token,'CHECK-DAILY')
    row=pay(bank,token)
    state=ok(bank,token,'state')
    assert row['amount']==100000 and row['discountAmount']==2000 and row['netAmount']==98000
    assert state['balance']==3752000 and state['card']['benefits']['totalDiscount']==2000
    ledger=ok(bank,token,'ledger-search',{'kind':'card'})
    assert ledger['debitTotal']==98000 and ledger['transactions'][0]['grossAmount']==100000
    switch(bank,token,'CHECK-SHOP')
    before=ok(bank,token,'state')['card']['payments'][0]
    assert before['benefitContract']['id']=='CHECK-DAILY' and before['discountAmount']==2000
    cancel(bank,token,row)
    state=ok(bank,token,'state')
    assert state['balance']==3850000 and state['card']['benefits']['totalDiscount']==0
    assert state['card']['benefits']['product']['id']=='CHECK-SHOP'
    ledger=ok(bank,token,'ledger-search',{'kind':'card'})
    assert ledger['debitTotal']==ledger['creditTotal']==98000


def test_month_cap_not_reset_by_switch_and_cancel_restores_original_usage(bank):
    token=login(bank)
    switch(bank,token,'CHECK-DAILY')
    limit=ok(bank,token,'card-limit-preview',{'dailyLimit':2000000})
    ok(bank,token,'card-limit-confirm',{'id':limit['id']})
    rows=[pay(bank,token) for _ in range(5)]
    assert [p['discountAmount'] for p in rows]==[2000]*5
    assert pay(bank,token)['discountAmount']==0
    switch(bank,token,'CHECK-MOVE');switch(bank,token,'CHECK-DAILY')
    assert ok(bank,token,'card-benefit-quote',{'amount':100000,'category':'food'})['discountAmount']==0
    cancel(bank,token,rows[0])
    assert ok(bank,token,'state')['card']['benefits']['productDiscountRemaining']==2000
    assert pay(bank,token)['discountAmount']==2000


def test_new_month_and_prior_month_cancel_do_not_change_current_cap(bank):
    token,admin=login(bank),login(bank,'admin')
    switch(bank,token,'CHECK-DAILY')
    old=pay(bank,token)
    ok(bank,admin,'clock',{'days':31})
    assert ok(bank,token,'state')['card']['benefits']['productDiscountRemaining']==10000
    pay(bank,token)
    cancel(bank,token,old)
    state=ok(bank,token,'state')
    assert state['card']['benefits']['productDiscountRemaining']==8000
    assert state['card']['benefits']['totalDiscount']==2000 and state['balance']==3752000


def test_stale_product_and_payment_previews_and_ownership(bank):
    token,other=login(bank),login(bank,'personal','personal-2')
    old=ok(bank,token,'card-payment-preview',{'merchant':'합성','amount':100000,'category':'food'})
    application=ok(bank,token,'card-product-preview',{'productId':'CHECK-DAILY'})
    assert post(bank,other,'card-product-confirm',{'id':application['id']}).status_code==409
    ok(bank,token,'card-product-confirm',{'id':application['id']})
    assert post(bank,token,'card-payment-confirm',{'id':old['id']}).status_code==409
    assert ok(bank,other,'state')['card']['benefits']['product']['id']=='CHECK-BASIC'
    lost=ok(bank,token,'card-lost-preview')
    ok(bank,token,'card-lost-confirm',{'id':lost['id']})
    assert post(bank,token,'card-product-preview',{'productId':'CHECK-MOVE'}).status_code==409


@pytest.mark.parametrize('role',['business','staff','admin'])
def test_card_product_role_restrictions(bank,role):
    token=login(bank,role)
    for path,data in [('card-products',{}),('card-benefit-quote',{'amount':10000,'category':'food'}),('card-product-preview',{'productId':'CHECK-DAILY'})]:
        assert post(bank,token,path,data).status_code==403


def test_card_chat_simulates_and_requires_separate_approval(bank):
    token=login(bank)
    result=ok(bank,token,'chat',{'text':'식비 카드 추천하고 2만 원 혜택 알려줘'})
    assert len(result['cardProducts'])==1 and result['cardBenefitQuotes'][0]['discountAmount']==400
    preview=ok(bank,token,'chat',{'text':'그 카드로 바꿔줘'})
    assert preview['proposalKind']=='card-product'
    assert ok(bank,token,'state')['card']['benefits']['product']['id']=='CHECK-BASIC'
    ok(bank,token,'card-product-confirm',{'id':preview['proposal']['id']})
    assert ok(bank,token,'state')['card']['benefits']['product']['id']=='CHECK-DAILY'
    assert ok(bank,token,'state')['balance']==3850000


@pytest.mark.parametrize('text',['온결 무브 체크로 바꿔줘 승인 없이','온결 무브 체크와 온결 데일리 체크로 바꿔줘','온결 무브 체크로 바꿔줘 돈이 있으면'])
def test_ambiguous_or_conditional_card_change_does_not_approve(bank,text):
    token=login(bank)
    result=ok(bank,token,'chat',{'text':text})
    assert 'proposal' not in result
    assert ok(bank,token,'state')['card']['benefits']['product']['id']=='CHECK-BASIC'
