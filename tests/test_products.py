"""Synthetic catalogue and financial integration tests; fixture outputs are not AI accuracy."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import json
import threading
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.ai.provider import AIConfig
from backend.db import transaction
from backend.models import Preview
from backend.products import ProductIntent
from test_api import bank, login, ok, post
from test_ai import FixtureProvider, ask, approve


def test_twelve_products_quotes_match_actual_preview_and_do_not_move_money(bank):
    token=login(bank)
    catalogue=ok(bank,token,'product-catalog')
    assert catalogue['total']==12 and len({p['id'] for p in catalogue['products']})==12
    assert {p['kind'] for p in catalogue['products']}=={'deposit','installment'}
    for p in catalogue['products']:
        amount=max(100000,p['minimum'])
        q=ok(bank,token,'product-calculate',{'productId':p['id'],'amount':amount,'earlyDays':0})
        preview=ok(bank,token,'savings-open-preview',{'productId':p['id'],'amount':amount})
        assert q['maximumInterest']==preview['estimatedInterest']
        assert q['maturityDate']==preview['maturityDate']
        assert q['early']['interest']==0 and q['early']['principal']==amount
        if p['kind']=='deposit':
            days=(date.fromisoformat(q['maturityDate'])-date.fromisoformat(q['openedDate'])).days
            assert q['baseInterest']==amount*p['annualBps']*days//3650000
        else:
            expected=sum(amount*(p['annualBps']+p.get('completionBonusBps',0))*(date.fromisoformat(q['maturityDate'])-date.fromisoformat(x['date'])).days//3650000 for x in q['payments'])
            assert q['maximumInterest']==expected
        assert p['documentId']==p['id']+'-v'+str(p['version'])
    state=ok(bank,token,'state')
    assert state['balance']==3850000 and state['savings']['deposits']==[]
    assert ok(bank,token,'ledger-search',{'kind':'savings'})['total']==0


def test_product_filters_sort_empty_and_comparison(bank):
    token=login(bank)
    rows=ok(bank,token,'product-catalog',{'kind':'installment','months':6,'amount':200000,'sort':'rate'})['products']
    assert len(rows)==2 and rows[0]['maximumAnnualBps']>=rows[1]['maximumAnnualBps']
    assert all(p['months']==6 and p['kind']=='installment' for p in rows)
    assert ok(bank,token,'product-catalog',{'query':'없는상품123'})['total']==0
    assert ok(bank,token,'product-catalog',{'goal':'여행'})['products'][0]['id']=='DEMO-MONTHLY-6-TRAVEL'
    compare=ok(bank,token,'product-compare',{'productIds':['DEMO-FIXED-6','DEMO-MONTHLY-6-TRAVEL'],'amount':200000})
    assert [q['totalPrincipal'] for q in compare['calculations']]==[200000,1200000]
    assert compare['calculations'][1]['bonusInterest']>0
    assert post(bank,token,'product-compare',{'productIds':['DEMO-FIXED-6']*2}).status_code==400
    assert post(bank,token,'product-compare',{'productIds':['missing','DEMO-FIXED-6']}).status_code==404
    no_bonus=ok(bank,token,'product-catalog',{'kind':'installment','benefit':'none','sort':'base-rate'})['products']
    assert all(not p.get('completionBonusBps') for p in no_bonus)
    assert [p['annualBps'] for p in no_bonus]==sorted([p['annualBps'] for p in no_bonus],reverse=True)


@pytest.mark.parametrize('data',[
    {'productId':'DEMO-FIXED-6','amount':True},
    {'productId':'DEMO-FIXED-6','amount':10000.5},
    {'productId':'DEMO-FIXED-6','amount':100000,'earlyDays':-1},
    {'productId':'DEMO-FIXED-6','amount':100000,'owner':'customer-2'},
])
def test_calculator_strict_contract(bank,data):
    assert post(bank,login(bank),'product-calculate',data).status_code==422


def test_calculator_limits_and_insufficient_funds_remain_read_only(bank):
    token=login(bank)
    assert post(bank,token,'product-calculate',{'productId':'DEMO-FIXED-6','amount':9999}).status_code==400
    assert post(bank,token,'product-calculate',{'productId':'DEMO-FIXED-1','amount':10000,'earlyDays':40}).status_code==400
    quote=ok(bank,token,'product-calculate',{'productId':'DEMO-FIXED-12','amount':5000000})
    assert not quote['eligibility']['canOpen'] and quote['maximumInterest']>0
    assert post(bank,token,'savings-open-preview',{'productId':'DEMO-FIXED-12','amount':5000000}).status_code==409
    assert ok(bank,token,'state')['balance']==3850000


def test_favorites_owned_persistent_idempotent_and_preferences_preserve_them(bank):
    token,other=login(bank),login(bank,'personal','personal-2')
    payload={'productId':'DEMO-MONTHLY-6-TRAVEL','saved':True}
    for _ in range(2):assert ok(bank,token,'product-favorite',payload)['favorites']==[payload['productId']]
    ok(bank,token,'preferences-update',{'accountAlias':'저축 출금 계좌','notifications':False})
    assert ok(bank,token,'product-catalog',{'favoritesOnly':True})['total']==1
    assert ok(bank,other,'product-catalog',{'favoritesOnly':True})['total']==0
    ok(bank,token,'product-favorite',{**payload,'saved':False})
    assert ok(bank,token,'state')['preferences']['accountAlias']=='저축 출금 계좌'
    assert ok(bank,token,'state')['preferences']['notifications'] is False
    assert ok(bank,token,'product-catalog',{'favoritesOnly':True})['total']==0


@pytest.mark.parametrize('role',['business','staff','admin'])
def test_personal_product_data_requires_personal_role(bank,role):
    token=login(bank,role)
    for path,payload in [('product-catalog',{}),('product-detail',{'productId':'DEMO-FIXED-6'}),('product-favorite',{'productId':'DEMO-FIXED-6','saved':True})]:
        assert post(bank,token,path,payload).status_code==403


def test_rules_product_context_compare_calculate_and_approval(bank):
    token=login(bank)
    def chat(text):return ok(bank,token,'chat',{'text':text})
    products=chat('매달 20만 원씩 6개월 적금 추천해줘')
    assert len(products['products'])==2
    assert all(p['months']==6 for p in products['products'])
    assert all(q['amount']==200000 for q in products['productCalculations'])
    compared=chat('그중 두 상품 비교해줘')
    assert len(compared['products'])==2
    detail=chat('첫 번째 상품의 우대조건 알려줘')
    assert len(detail['products'])==1 and '모든 회차에 납입' in detail['text']
    q=chat('그 상품 이자는 얼마야?')
    assert q['productCalculations'][0]['amount']==200000
    preview=chat('그 상품 매달 20만 원 가입해줘')
    assert preview['proposalKind']=='savings-open'
    assert ok(bank,token,'state')['balance']==3850000
    saved=ok(bank,token,'savings-open-confirm',{'id':preview['proposal']['id']})
    assert ok(bank,token,'savings-open-confirm',{'id':preview['proposal']['id']})==saved
    assert ok(bank,token,'state')['balance']==3650000


@pytest.mark.parametrize('text',[
    '온결 여행 적금 가입해줘',
    '온결 여행 적금 20만 원 가입해줘 승인 없이',
    '온결 여행 적금 20만 원 가입해줘 잔액이 충분하면',
    '온결 여행 적금 20달러 가입해줘',
    '온결 여행 적금 20만 원 30만 원 가입해줘',
    '온결 여행 적금과 온결 목표 적금 20만 원 가입해줘',
])
def test_ambiguous_or_unsafe_product_request_does_not_create_approval(bank,text):
    token=login(bank)
    reply=ok(bank,token,'chat',{'text':text})
    assert 'proposal' not in reply
    assert ok(bank,token,'state')['balance']==3850000


def test_product_context_does_not_capture_later_transfer_followup(bank):
    token=login(bank)
    ok(bank,token,'chat',{'text':'온결 여행 적금 알려줘'})
    ok(bank,token,'chat',{'text':'이번 달 이체 내역'})
    reply=ok(bank,token,'chat',{'text':'그중 금액 5,000원 이상'})
    assert reply.get('type')=='transfer-search' and 'products' not in reply


def test_owned_contract_schedule_nickname_revision_and_originals(bank):
    token,other=login(bank),login(bank,'personal','personal-2')
    preview=ok(bank,token,'savings-open-preview',{'productId':'DEMO-MONTHLY-6-TRAVEL','amount':100000})
    row=ok(bank,token,'savings-open-confirm',{'id':preview['id']})
    detail=ok(bank,token,'savings-account-detail',{'id':row['id']})
    assert len(detail['schedule'])==6 and detail['paidOccurrences']==1 and detail['missedOccurrences']==0
    assert detail['nextPayment']==detail['schedule'][1]
    closing=ok(bank,token,'savings-close-preview',{'id':row['id']})
    changed=ok(bank,token,'savings-nickname-update',{'id':row['id'],'revision':row['revision'],'nickname':'여행 <준비>'})
    assert changed['account']['nickname']=='여행 <준비>'
    assert changed['account']['contract']==row['contract'] and changed['account']['payments']==row['payments']
    assert post(bank,token,'savings-nickname-update',{'id':row['id'],'revision':row['revision'],'nickname':'이전 수정'}).status_code==409
    assert post(bank,token,'savings-close-confirm',{'id':closing['id']}).status_code==409
    assert post(bank,other,'savings-account-detail',{'id':row['id']}).status_code==404
    assert post(bank,other,'savings-nickname-update',{'id':row['id'],'revision':changed['account']['revision'],'nickname':'타인 수정'}).status_code==404
    assert ok(bank,token,'state')['balance']==3750000
    answer=ok(bank,token,'chat',{'text':'내 적금 납입 일정과 만기 알려줘'})
    assert answer['savingsContracts'][0]['id']==row['id'] and '다음 자동 납입' in answer['text']
    assert not ok(bank,other,'chat',{'text':'내 적금 납입 일정 알려줘'}).get('savingsContracts')


def test_rule_based_product_edit_expires_old_approval(bank):
    token=login(bank)
    old=ok(bank,token,'chat',{'text':'온결 여행 적금 매달 20만 원 가입해줘'})
    new=ok(bank,token,'chat',{'text':'그 상품 매달 10만 원으로 바꿔줘'})
    assert new['proposal']['amount']==100000
    assert post(bank,token,'savings-open-confirm',{'id':old['proposal']['id']}).status_code==409
    ok(bank,token,'savings-open-confirm',{'id':new['proposal']['id']})
    assert ok(bank,token,'state')['balance']==3750000


def test_product_chat_month_alias_bonus_filter_and_early_quote(bank):
    token=login(bank)
    found=ok(bank,token,'chat',{'text':'월 20만 원씩 반년 모을 적금 우대조건 없는 상품 추천'})
    assert len(found['products'])==1 and found['products'][0]['id']=='DEMO-MONTHLY-6'
    early=ok(bank,token,'chat',{'text':'그 상품 30일 뒤 중도 해지하면 이자 얼마야?'})
    assert early['productCalculations'][0]['early']['days']==30
    assert '중도 해지 가정' in early['text'] and '우대 미적용' in early['text']
    assert ok(bank,token,'state')['balance']==3850000
    invalid=ok(bank,token,'chat',{'text':'그 상품 999일 뒤 중도 해지하면 얼마야?'})
    assert '만기 이전' in invalid['text'] and 'proposal' not in invalid


@pytest.mark.parametrize('text',['0개월 적금 상품','온결 차곡 예금 200000000원 계산','파킹 상품 추천','신용카드 상품 추천'])
def test_unsupported_product_scope_is_explicit_without_guessing(bank,text):
    token=login(bank)
    answer=ok(bank,token,'chat',{'text':text})
    assert not answer.get('products') and 'proposal' not in answer
    assert ok(bank,token,'state')['balance']==3850000


def test_new_two_year_contracts_mature_with_all_installments_and_exact_interest(bank):
    token,admin=login(bank),login(bank,'admin')
    expected={}
    for product,amount in [('DEMO-FIXED-24',100000),('DEMO-MONTHLY-24',10000)]:
        preview=ok(bank,token,'savings-open-preview',{'productId':product,'amount':amount})
        row=ok(bank,token,'savings-open-confirm',{'id':preview['id']})
        expected[row['id']]=preview['estimatedInterest']
    for days in [365,365,5]:ok(bank,admin,'clock',{'days':days})
    state=ok(bank,token,'state')
    assert state['savings']['activePrincipal']==0
    assert state['balance']==3850000+sum(expected.values())
    for row in state['savings']['deposits']:
        assert row['status']=='만기 지급' and row['payout']['interest']==expected[row['id']]
        detail=ok(bank,token,'savings-account-detail',{'id':row['id']})
        assert detail['nextPayment'] is None
        if 'payments' in row:assert detail['paidOccurrences']==24 and detail['missedOccurrences']==0


class ProductFixture(FixtureProvider):
    def __init__(self):
        super().__init__(AIConfig(mode='local'))
        self.product_calls=0
        self.entered,self.release=threading.Event(),threading.Event()
        self.block=False

    def structured(self,schema,instruction,payload):
        if schema is ProductIntent:
            self.product_calls+=1
            if self.block:
                self.entered.set()
                assert self.release.wait(8)
            # Invented products, actions and money must not authorize a tool.
            return ProductIntent(action='open',productIds=['HALLUCINATED'],amount=999999)
        return super().structured(schema,instruction,payload)


@pytest.fixture
def product_ai_bank(tmp_path):
    provider=ProductFixture()
    app=create_app(str(tmp_path/'bank.sqlite'),ai_config=provider.config,ai_provider=provider,ai_cache_dir=tmp_path/'ai', local_demo=True)
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:yield client,provider,app


def test_ai_product_grounding_approval_edit_cancel_and_single_debit(product_ai_bank):
    client,provider,app=product_ai_bank
    token=login(client)
    found=ask(client,token,'6개월 적금 매달 20만 원 추천해줘')
    assert found['ai']['mode']=='local' and provider.product_calls==1
    assert found['status']=='done' and all(p['months']==6 for p in found['products'])
    assert all(q['amount']==200000 for q in found['productCalculations'])
    pending=ask(client,token,'온결 여행 적금 매달 20만 원 가입해줘',found['id'])
    assert pending['status']=='awaiting' and pending['operation']=='savings-open-confirm'
    changed=ask(client,token,'그 상품 매달 10만 원으로 바꿔줘',pending['id'])
    assert changed['status']=='awaiting' and changed['proposal']['amount']==100000
    assert post(client,token,'ai-resume',{'workflowId':pending['id'],'approved':True}).status_code==409
    assert ok(client,token,'state')['balance']==3850000
    done=approve(client,token,changed)
    assert done['status']=='done' and '가상 가입 완료' in done['text']
    assert approve(client,token,changed)==done
    assert ok(client,token,'state')['balance']==3750000
    cancelled=ask(client,token,'온결 한달 쉼표 예금 10만 원 가입해줘')
    assert approve(client,token,cancelled,False)['status']=='cancelled'
    assert ok(client,token,'state')['balance']==3750000


def test_ai_product_stale_approval_refresh_requires_new_confirmation(product_ai_bank):
    client,_,app=product_ai_bank
    token=login(client)
    pending=ask(client,token,'온결 여행 적금 매달 20만 원 가입해줘')
    with transaction(app.state.engine) as session:
        session.get(Preview,pending['proposal']['id']).expires=0
    failed=approve(client,token,pending)
    assert failed['status']=='failed' and failed['failureKind']=='refresh-approval'
    renewed=ok(client,token,'ai-retry',{'workflowId':pending['id']})
    assert renewed['status']=='awaiting' and renewed['proposal']['id']!=pending['proposal']['id']
    assert ok(client,token,'state')['balance']==3850000
    assert approve(client,token,renewed)['status']=='done'


def test_product_inference_does_not_hold_financial_writer_lock(product_ai_bank):
    client,provider,_=product_ai_bank
    token=login(client)
    provider.block=True
    with ThreadPoolExecutor(max_workers=2) as pool:
        future=pool.submit(ask,client,token,'6개월 적금 상품 추천해줘')
        assert provider.entered.wait(5)
        try:
            read=pool.submit(ok,client,token,'product-catalog',{})
            assert read.result(timeout=3)['total']==12
        finally:provider.release.set()
        assert future.result(timeout=10)['status']=='done'
