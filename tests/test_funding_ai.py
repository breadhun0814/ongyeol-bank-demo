import pytest
from test_ai import ai_bank,ask,approve as ai_approve
from test_api import login,ok
from test_checking import MAIN,approve,opened,move
from test_funding_accounts import bind


def test_funding_source_change_graph_cancel_approve_and_duplicate_once(ai_bank):
    token=login(ai_bank);source=opened(ai_bank,token)
    text='카드 출금 계좌를 생활비 통장으로 연결해줘'
    pending=ask(ai_bank,token,text)
    assert pending['status']=='awaiting' and pending['operation']=='funding-change-confirm' and pending['ai']['mode']=='rules'
    assert pending['proposal']['sourceAccount']['id']==source['id']
    assert ok(ai_bank,token,'state')['paymentAccounts']['card']==MAIN
    assert ai_approve(ai_bank,token,pending,False)['status']=='cancelled'
    pending=ask(ai_bank,token,text);done=ai_approve(ai_bank,token,pending)
    assert done['status']=='done' and ai_approve(ai_bank,token,pending)==done
    assert ok(ai_bank,token,'state')['paymentAccounts']['card']==source['id']
    assert len(ok(ai_bank,token,'funding-settings')['changes'])==1
    assert ok(ai_bank,token,'state')['checking']['totalBalance']==3850000


def test_source_qualified_savings_approval_preserves_explicit_source_over_default(ai_bank):
    token=login(ai_bank);source=opened(ai_bank,token);move(ai_bank,token,source['id'],20000)
    pending=ask(ai_bank,token,'생활비 통장에서 온결 완납 적금 매달 1만 원 가입해줘')
    assert pending['status']=='awaiting' and pending['operation']=='savings-open-confirm' and pending['ai']['mode']=='rules'
    assert pending['proposal']['sourceAccountId']==source['id'] and pending['proposal']['contract']['id']=='DEMO-MONTHLY-3-COMPLETE'
    assert not ok(ai_bank,token,'state')['savings']['deposits']
    done=ai_approve(ai_bank,token,pending);assert done['status']=='done'
    state=ok(ai_bank,token,'state');assert state['savings']['deposits'][0]['sourceAccountId']==source['id']
    assert state['balance']==3830000 and next(a for a in state['checking']['accounts'] if a['id']==source['id'])['balance']==10000


@pytest.mark.parametrize('text',[
    '없는 통장에서 온결 차곡 예금 10만 원 가입해줘',
    '생활비 통장에서 온결 차곡 예금 1.5만 원 가입해줘',
    '생활비 통장에서 온결 차곡 예금 반값 가입해줘',
    '생활비 통장에서 온결 완납 적금 1만 원 납입해줘',
])
def test_source_qualified_unknown_savings_never_ignores_source_or_opens_wrong_contract(ai_bank,text):
    token=login(ai_bank);source=opened(ai_bank,token);move(ai_bank,token,source['id'],100000)
    run=ask(ai_bank,token,text)
    assert run['status']!='awaiting' and not run.get('proposal')
    assert not ok(ai_bank,token,'state')['savings']['deposits']


def test_closed_funding_source_cannot_resume_old_graph_approval(ai_bank):
    token=login(ai_bank);source=opened(ai_bank,token)
    run=ask(ai_bank,token,'카드 출금 계좌를 생활비 통장으로 연결해줘')
    approve(ai_bank,token,'checking-close',{'id':source['id']})
    failed=ai_approve(ai_bank,token,run)
    assert failed['status']=='failed' and failed['failureKind']=='refresh-approval'
    retried=ok(ai_bank,token,'ai-retry',{'workflowId':run['id']})
    assert retried['status']!='awaiting' and not retried.get('proposal')
    assert ok(ai_bank,token,'state')['paymentAccounts']['card']==MAIN


def test_pending_default_savings_approval_refreshes_to_new_default_only_after_review(ai_bank):
    token=login(ai_bank);source=opened(ai_bank,token);move(ai_bank,token,source['id'],100000)
    bind(ai_bank,token,'savings',source['id'])
    pending=ask(ai_bank,token,'온결 차곡 예금 1만 원 가입해줘')
    assert pending['proposal']['sourceAccountId']==source['id']
    bind(ai_bank,token,'savings',MAIN)
    failed=ai_approve(ai_bank,token,pending)
    assert failed['status']=='failed' and failed['failureKind']=='refresh-approval'
    assert not ok(ai_bank,token,'state')['savings']['deposits']
    retried=ok(ai_bank,token,'ai-retry',{'workflowId':pending['id']})
    assert retried['status']=='awaiting' and retried['proposal']['sourceAccountId']==MAIN
    assert ai_approve(ai_bank,token,retried)['status']=='done'
    state=ok(ai_bank,token,'state')
    assert state['savings']['deposits'][0]['sourceAccountId']==MAIN and next(a for a in state['checking']['accounts'] if a['id']==source['id'])['balance']==100000
