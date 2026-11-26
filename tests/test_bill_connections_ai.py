from test_ai import ai_bank,ask,approve as ai_approve
from test_api import login,ok,post
from test_checking import opened,move,approve
from test_bill_connections import connect,synchronize,csv_payload


def test_graph_sync_approval_once_original_source_fact_and_stopping_auto_consent(ai_bank):
    token=login(ai_bank);c=connect(ai_bank,token,automatic=True)
    pending=ask(ai_bank,token,'우리 집 전기 이번 달 고지서 불러와줘')
    assert pending['status']=='awaiting' and pending['ai']['mode']=='rules' and pending['operation']=='bill-sync-confirm'
    assert not ok(ai_bank,token,'bill-list')['bills']
    done=ai_approve(ai_bank,token,pending)
    assert done['status']=='done' and done['billSourceId'] and '지금은 출금하지' in done['text']
    assert ai_approve(ai_bank,token,pending)==done
    bill=ok(ai_bank,token,'bill-list')['bills'][0]
    assert bill['status']=='예약 중'
    source=ask(ai_bank,token,'우리 집 전기 청구서 원본 알려줘')
    assert source['billSourceId']==bill['sourceId'] and '45,000원' in source['text']
    stop=ask(ai_bank,token,'우리 집 전기 자동 납부 꺼줘')
    assert stop['status']=='awaiting' and len(stop['proposal']['cancelReservations'])==1
    assert ai_approve(ai_bank,token,stop,False)['status']=='cancelled'
    assert ok(ai_bank,token,'bill-list')['bills'][0]['status']=='예약 중'
    stop=ask(ai_bank,token,'우리 집 전기 자동 납부 중지해줘');assert ai_approve(ai_bank,token,stop)['status']=='done'
    assert ok(ai_bank,token,'bill-list')['bills'][0]['status']=='미납'
    assert ok(ai_bank,token,'state')['balance']==3850000


def test_manual_chat_payment_uses_imported_connection_source_without_pooling(ai_bank):
    token=login(ai_bank);source=opened(ai_bank,token);move(ai_bank,token,source['id'],100000)
    c=connect(ai_bank,token,accountId=source['id']);synchronize(ai_bank,token,c)
    run=ask(ai_bank,token,'우리 집 전기 납부해줘')
    assert run['status']=='awaiting' and run['proposal']['accountId']==source['id']
    assert ai_approve(ai_bank,token,run)['status']=='done'
    assert ok(ai_bank,token,'checking-detail',{'id':source['id']})['account']['balance']==55000
    assert ok(ai_bank,token,'state')['balance']==3750000


def test_new_bill_since_pending_consent_stop_requires_review_again(ai_bank):
    token=login(ai_bank);c=connect(ai_bank,token,automatic=True)
    run=ask(ai_bank,token,'우리 집 전기 자동 납부 꺼줘')
    synchronize(ai_bank,token,c)
    failed=ai_approve(ai_bank,token,run)
    assert failed['status']=='failed' and failed['failureKind']=='refresh-approval'
    refreshed=ok(ai_bank,token,'ai-retry',{'workflowId':run['id']})
    assert refreshed['status']=='awaiting' and len(refreshed['proposal']['cancelReservations'])==1
    assert ai_approve(ai_bank,token,refreshed)['status']=='done'
    assert ok(ai_bank,token,'bill-list')['bills'][0]['status']=='미납'


def test_bill_read_and_unknown_connection_never_cross_customer_scope(ai_bank):
    token,other=login(ai_bank),login(ai_bank,'personal','personal-2')
    c=connect(ai_bank,token);synchronize(ai_bank,token,c)
    for text in ['우리 집 전기 고지서 불러와줘','우리 집 전기 청구서 원본 알려줘','우리 집 전기 자동 납부 꺼줘']:
        result=ask(ai_bank,other,text);assert result['status']!='awaiting' and not result.get('billSourceId')
    assert not ok(ai_bank,other,'bill-list')['bills']
