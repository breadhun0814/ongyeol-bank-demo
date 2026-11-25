from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
import pytest

from test_api import bank,login,ok,post
from test_ai import ai_bank,ask,approve


def set_limits(client,token,per=100000,daily=200000):
    p=ok(client,token,'transfer-limit-preview',{'perTransfer':per,'daily':daily})
    result=ok(client,token,'transfer-limit-confirm',{'id':p['id']})
    assert ok(client,token,'transfer-limit-confirm',{'id':p['id']})==result
    return result


def send(client,token,amount=50000,**fields):
    p=ok(client,token,'transfer-preview',{'recipient':'김하늘','amount':amount,**fields})
    result=ok(client,token,'transfer-confirm',{'id':p['id']})
    assert ok(client,token,'transfer-confirm',{'id':p['id']})==result
    return result


def test_account_overview_limits_scope_alias_and_preferences_preserved(bank):
    token,other=login(bank),login(bank,'personal','personal-2')
    d=ok(bank,token,'account-overview')
    assert d['demoAccountNumber'].startswith('OG-DEMO-') and d['balance']==3850000
    assert ok(bank,other,'account-overview')['demoAccountNumber']!=d['demoAccountNumber']
    ok(bank,token,'product-favorite',{'productId':'DEMO-FIXED-6','saved':True})
    set_limits(bank,token)
    ok(bank,token,'preferences-update',{'accountAlias':'생활비 계좌','notifications':False})
    d=ok(bank,token,'account-overview')
    assert d['accountAlias']=='생활비 계좌' and d['limits']['perTransfer']==100000 and len(d['limitChanges'])==1
    assert ok(bank,token,'product-catalog',{'favoritesOnly':True})['total']==1
    assert ok(bank,other,'account-overview')['limits']['revision']==0


def test_instant_limits_check_preview_confirm_and_reset_on_mock_date(bank):
    token,admin=login(bank),login(bank,'admin')
    old=ok(bank,token,'transfer-preview',{'recipient':'김하늘','amount':150000})
    set_limits(bank,token,100000,150000)
    assert post(bank,token,'transfer-confirm',{'id':old['id']}).status_code==409
    assert post(bank,token,'transfer-preview',{'recipient':'김하늘','amount':100001}).status_code==409
    send(bank,token,100000)
    assert ok(bank,token,'account-overview')['instantRemainingToday']==50000
    assert post(bank,token,'transfer-preview',{'recipient':'김하늘','amount':50001}).status_code==409
    send(bank,token,50000)
    assert ok(bank,token,'account-overview')['instantRemainingToday']==0
    ok(bank,admin,'clock',{'days':1})
    assert ok(bank,token,'account-overview')['instantRemainingToday']==150000
    send(bank,token,1000)


def test_limit_preview_stale_and_cannot_reduce_below_used(bank):
    token=login(bank)
    pending=ok(bank,token,'transfer-limit-preview',{'perTransfer':100000,'daily':200000})
    send(bank,token,10000)
    assert post(bank,token,'transfer-limit-confirm',{'id':pending['id']}).status_code==409
    assert post(bank,token,'transfer-limit-preview',{'perTransfer':100,'daily':100}).status_code==409
    assert post(bank,token,'transfer-limit-preview',{'perTransfer':200000,'daily':100000}).status_code==400


def test_saved_payee_details_version_snapshot_memo_and_old_receipt(bank):
    token,other=login(bank),login(bank,'personal','personal-2')
    saved=ok(bank,token,'payee-create',{'name':'김하늘','alias':'회비','bankName':'가상 새봄은행','accountNumber':'DEMO-100-200','memo':'매달 회비'})
    p=ok(bank,token,'transfer-preview',{'recipient':'김하늘','amount':50000,'payeeId':saved['id'],'memo':'11월 <회비>','senderName':'온결 모임'})
    assert p['payeeSnapshot']['accountNumber']=='DEMO-100-200'
    assert post(bank,other,'transfer-preview',{'recipient':'김하늘','amount':100,'payeeId':saved['id']}).status_code==404
    row=ok(bank,token,'transfer-confirm',{'id':p['id']})
    receipt=ok(bank,token,'receipt',{'id':row['id']})
    assert receipt['memo']=='11월 <회비>' and receipt['senderName']=='온결 모임'
    changed=ok(bank,token,'payee-update',{**{k:saved[k] for k in ['id','name','alias','revision','bankName','memo']},'accountNumber':'DEMO-CHANGED'})
    assert changed['revision']==2 and ok(bank,token,'receipt',{'id':row['id']})==receipt
    assert post(bank,token,'payee-update',{**saved,'memo':'잘못된 요청'}).status_code==422
    assert post(bank,token,'payee-create',{'name':'테스트','bankName':'은행만'}).status_code==400


def test_changed_saved_payee_cannot_reuse_old_preview(bank):
    token=login(bank)
    saved=ok(bank,token,'payee-create',{'name':'김하늘'})
    preview=ok(bank,token,'transfer-preview',{'recipient':'김하늘','amount':1000,'payeeId':saved['id']})
    ok(bank,token,'payee-update',{'id':saved['id'],'revision':1,'name':'김하늘','bankName':'가상은행','accountNumber':'DEMO-123'})
    assert post(bank,token,'transfer-confirm',{'id':preview['id']}).status_code==409
    assert ok(bank,token,'state')['balance']==3850000


@pytest.mark.parametrize('payload',[{'perTransfer':True,'daily':100},{'perTransfer':1.1,'daily':100},{'perTransfer':0,'daily':100},{'perTransfer':100,'daily':100000001}])
def test_transfer_limits_strict_input(bank,payload):
    assert post(bank,login(bank),'transfer-limit-preview',payload).status_code==422


@pytest.mark.parametrize('role',['business','staff','admin'])
def test_account_controls_role_restrictions(bank,role):
    token=login(bank,role)
    assert post(bank,token,'account-overview').status_code==403
    assert post(bank,token,'transfer-limit-preview',{'perTransfer':100,'daily':100}).status_code==403


def test_rules_limit_change_and_memo_transfer_need_separate_confirmation(bank):
    token=login(bank)
    reply=ok(bank,token,'chat',{'text':'1회 20만 원 하루 50만 원 이체 한도로 변경해줘'})
    assert reply['proposalKind']=='transfer-limit'
    assert ok(bank,token,'account-overview')['limits']['revision']==0
    ok(bank,token,'transfer-limit-confirm',{'id':reply['proposal']['id']})
    reply=ok(bank,token,'chat',{'text':'홍길동에게 5만 원 이체 메모 "회비"'})
    assert reply['proposal']['memo']=='회비' and ok(bank,token,'state')['balance']==3850000
    done=ok(bank,token,'transfer-confirm',{'id':reply['proposal']['id']})
    assert ok(bank,token,'receipt',{'id':done['id']})['memo']=='회비'
    no=ok(bank,token,'chat',{'text':'1회 10만 원 하루 30만 원 이체 한도로 변경해줘 돈이 있으면'})
    assert 'proposal' not in no


def test_ai_limit_approval_is_durable_and_transfer_memo_is_saved(ai_bank):
    token=login(ai_bank)
    pending=ask(ai_bank,token,'1회 20만 원 하루 50만 원 이체 한도로 변경해줘')
    assert pending['status']=='awaiting' and pending['operation']=='transfer-limit-confirm'
    assert ok(ai_bank,token,'account-overview')['limits']['revision']==0
    done=approve(ai_bank,token,pending)
    assert done['status']=='done' and approve(ai_bank,token,pending)==done
    pending=ask(ai_bank,token,'홍길동에게 5만 원 이체 메모 "회비"')
    assert pending['status']=='awaiting' and pending['proposal']['memo']=='회비'
    done=approve(ai_bank,token,pending)
    assert ok(ai_bank,token,'receipt',{'id':done['transferId']})['memo']=='회비'


def test_concurrent_limit_recheck_and_idempotent_confirm(bank):
    token=login(bank)
    set_limits(bank,token,100000,100000)
    previews=[ok(bank,token,'transfer-preview',{'recipient':'김하늘','amount':60000}) for _ in range(2)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda p:post(bank,token,'transfer-confirm',{'id':p['id']}),previews))
    assert sorted(r.status_code for r in results)==[200,409]
    assert ok(bank,token,'account-overview')['instantTransferredToday']==60000
    assert ok(bank,token,'state')['balance']==3790000
