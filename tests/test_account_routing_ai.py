from datetime import date,timedelta
import pytest
from test_api import bank,login,ok,post
from test_ai import ai_bank,ask,approve as ai_approve
from test_checking import opened,move,approve


def test_exact_source_rules_instant_and_schedule_are_separate_approvals(bank):
    token,admin=login(bank),login(bank,'admin');source=opened(bank,token);move(bank,token,source['id'],50000)
    response=ok(bank,token,'chat',{'text':'생활비 통장에서 김하늘에게 1만 원 보내줘'})
    assert response['proposalOperation']=='transfer-confirm' and response['proposal']['sourceAccountId']==source['id']
    assert ok(bank,token,'checking-detail',{'id':source['id']})['account']['balance']==50000
    ok(bank,token,'transfer-confirm',{'id':response['proposal']['id']})
    response=ok(bank,token,'chat',{'text':'생활비 통장에서 김하늘에게 1만 원 3일 후 예약 이체해줘'})
    assert response['proposalOperation']=='schedule-confirm' and response['proposal']['sourceAccountId']==source['id']
    ok(bank,token,'schedule-confirm',{'id':response['proposal']['id']})
    assert ok(bank,token,'checking-detail',{'id':source['id']})['account']['balance']==40000
    ok(bank,admin,'clock',{'days':3})
    assert ok(bank,token,'checking-detail',{'id':source['id']})['account']['balance']==30000


def test_recurring_source_rules_graph_approval_once_cancel_and_closed_source(ai_bank):
    token=login(ai_bank);source=opened(ai_bank,token);move(ai_bank,token,source['id'],100000)
    first=(date.fromisoformat(ok(ai_bank,token,'state')['clockDate'])+timedelta(days=1)).isoformat()
    text=f'생활비 통장에서 김하늘에게 매달 1만 원 3회 {first}부터 반복 이체 등록해줘'
    pending=ask(ai_bank,token,text)
    assert pending['ai']['mode']=='rules' and pending['status']=='awaiting'
    assert pending['operation']=='recurring-confirm' and pending['proposal']['sourceAccountId']==source['id']
    assert not ok(ai_bank,token,'state')['recurringPlans']
    done=ai_approve(ai_bank,token,pending)
    assert done['status']=='done' and '출금하지' in done['text']
    assert ai_approve(ai_bank,token,pending)==done
    assert len(ok(ai_bank,token,'state')['recurringPlans'])==1
    pending=ask(ai_bank,token,text)
    assert ai_approve(ai_bank,token,pending,False)['status']=='cancelled'
    assert len(ok(ai_bank,token,'state')['recurringPlans'])==1


@pytest.mark.parametrize('text',[
    '생활비 통장에서 김하늘에게 1만 원 0일 후 예약 이체해줘',
    '생활비 통장에서 김하늘에게 1만 원 999일 후 예약 이체해줘',
    '생활비 통장에서 김하늘에게 1만 원 3일 뒤 이체해줘',
    '모르는 통장에서 김하늘에게 1만 원 보내줘',
    '생활비 통장에서 김하늘에게 1.5만 원 보내줘',
    '생활비 통장에서 김하늘에게 1만 원 보내지 마',
])
def test_unsupported_source_timing_amount_or_negative_never_falls_through_to_instant(ai_bank,text):
    token=login(ai_bank);source=opened(ai_bank,token);move(ai_bank,token,source['id'],100000)
    result=ask(ai_bank,token,text)
    assert result['status']!='awaiting' and not result.get('proposal')
    state=ok(ai_bank,token,'state')
    assert not state['schedules'] and not state['recurringPlans'] and not state['transfers']
    assert next(a for a in state['checking']['accounts'] if a['id']==source['id'])['balance']==100000
