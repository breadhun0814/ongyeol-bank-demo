from datetime import timedelta

from test_api import bank, login, ok, post
from test_checking import MAIN, approve, opened, move
from test_goal_automatic import goal, params, today, detail
from test_recurring import register
from test_funding_accounts import bind
from test_ai import ai_bank, ask


def review(bank,t,identifier):
    return ok(bank,t,'checking-detail',{'id':identifier})['connections']


def test_empty_account_review_is_read_only_and_alerts_are_declared_not_a_block(bank):
    t=login(bank);extra=opened(bank,t)
    alert=ok(bank,t,'alert-create',{'name':'해지 때 중지할 알림','kind':'balance-below','threshold':10000,'sourceKind':'all','accountId':extra['id'],'enabled':True})
    before=ok(bank,t,'state');r=review(bank,t,extra['id'])
    assert r['canClose'] and r['groups']==[] and r['blockingItemCount']==0
    assert r['alertsToStop'][0]['id']==alert['id'] and r['alertsToStop'][0]['enabled']
    assert ok(bank,t,'state')['accountVersion']==before['accountVersion']
    assert ok(bank,t,'alert-list')['rules'][0]['enabled']
    closed=approve(bank,t,'checking-close',{'id':extra['id']})
    assert closed['disabledAlertIds']==[alert['id']]
    r=review(bank,t,extra['id']);assert r['isClosed'] and not r['canClose'] and not r['alertsToStop']


def test_review_collects_all_obligations_not_only_the_first_closure_failure(bank):
    t=login(bank);extra=opened(bank,t);move(bank,t,extra['id'],100000)
    approve(bank,t,'checking-default',{'id':extra['id']});bind(bank,t,'card',extra['id'])
    saving=approve(bank,t,'savings-open',{'productId':'DEMO-FIXED-1','amount':10000,'sourceAccountId':extra['id']})
    paid=approve(bank,t,'card-payment',{'merchant':'합성 환급 대상','amount':1000,'category':'other'})
    approve(bank,t,'bill-import',{});bill=ok(bank,t,'bill-list')['bills'][0]
    due=(today(bank,t)+timedelta(days=1)).isoformat()
    approve(bank,t,'bill-pay',{'id':bill['id'],'accountId':extra['id'],'scheduledDate':due})
    schedule=approve(bank,t,'schedule',{'recipient':'합성 예약 대상','amount':100,'days':1,'sourceAccountId':extra['id']})
    recurring=register(bank,t,sourceAccountId=extra['id'])
    g=goal(bank,t);approve(bank,t,'goal-auto',params(bank,t,g,extra['id']))
    connection=approve(bank,t,'bill-connection-open',{'billerId':'ELECTRIC','customerNumber':'DEMO-REVIEW-1','alias':'합성 전기 연결','accountId':extra['id'],'automatic':False,'monthlyLimit':100000,'registryRevision':0,'reason':'연결 확인'})
    r=review(bank,t,extra['id']);groups={g['code']:g for g in r['groups']}
    assert set(groups)=={'default','balance','funding','billers','savings','card-refunds','bills','schedules','recurring','goal-auto'}
    assert not r['canClose'] and r['blockingGroupCount']==r['blockingItemCount']==10
    assert groups['savings']['items'][0]['id']==saving['id']
    assert groups['card-refunds']['items'][0]['id']==paid['id']
    assert groups['bills']['items'][0]['date']==due
    assert groups['schedules']['items'][0]['id']==schedule['id']
    assert groups['recurring']['items'][0]['id']==recurring['id']
    assert groups['goal-auto']['items'][0]['id']==g['id']
    assert all(group['action'] for group in r['groups'])
    assert post(bank,t,'checking-close-preview',{'id':extra['id']}).json()['error']==groups['default']['message']
    approve(bank,t,'card-cancel',{'id':paid['id']})
    assert 'card-refunds' not in {g['code'] for g in review(bank,t,extra['id'])['groups']}


def test_active_goal_block_matches_closure_then_stop_removes_it_without_erasing_history(bank):
    t=login(bank);extra=opened(bank,t);g=goal(bank,t);approve(bank,t,'goal-auto',params(bank,t,g,extra['id']))
    r=review(bank,t,extra['id']);assert [x['code'] for x in r['groups']]==['goal-auto']
    assert post(bank,t,'checking-close-preview',{'id':extra['id']}).json()['error']==r['groups'][0]['message']
    g=detail(bank,t,g)['goal'];approve(bank,t,'goal-auto-stop',{'id':g['id'],'revision':g['automatic']['revision'],'reason':'새 출금 계좌 검토'})
    assert review(bank,t,extra['id'])['canClose']
    approve(bank,t,'checking-close',{'id':extra['id']})
    assert len(detail(bank,t,g)['automaticHistory']['items'])==2


def test_approval_stale_after_new_connection_and_review_never_changes_it(bank):
    t=login(bank);extra=opened(bank,t)
    pending=ok(bank,t,'checking-close-preview',{'id':extra['id']})
    g=goal(bank,t);approve(bank,t,'goal-auto',params(bank,t,g,extra['id']))
    before=detail(bank,t,g);r=review(bank,t,extra['id'])
    assert not r['canClose'] and r['groups'][0]['code']=='goal-auto'
    assert post(bank,t,'checking-close-confirm',{'id':pending['id']}).status_code==409
    assert detail(bank,t,g)==before and not review(bank,t,extra['id'])['isClosed']


def test_review_is_owner_scoped_including_original_account_and_always_fresh(bank):
    t,other=login(bank),login(bank,'personal','personal-2');extra=opened(bank,t)
    assert post(bank,other,'checking-detail',{'id':extra['id']}).status_code==404
    for role in ['business','staff','admin']:
        assert post(bank,login(bank,role),'checking-detail',{'id':extra['id']}).status_code==403
    initial=ok(bank,t,'checking-detail',{'id':extra['id']},key='read-key')
    assert initial['connections']['canClose']
    g=goal(bank,t);approve(bank,t,'goal-auto',params(bank,t,g,extra['id']))
    fresh=ok(bank,t,'checking-detail',{'id':extra['id']},key='read-key')
    assert not fresh['connections']['canClose']
    assert not review(bank,other,MAIN)['canClose']
    assert {x['code'] for x in review(bank,other,MAIN)['groups']}=={'linked','default','balance'}


def test_many_items_are_counted_even_when_detail_is_bounded(bank):
    t=login(bank);extra=opened(bank,t)
    for i in range(22):approve(bank,t,'schedule',{'recipient':f'합성 예약 {i:02d}','amount':1,'days':1,'sourceAccountId':extra['id']})
    group=review(bank,t,extra['id'])['groups'][0]
    assert group['code']=='schedules' and group['count']==22 and len(group['items'])==20 and group['olderItemsOmitted']
    assert post(bank,t,'checking-close-preview',{'id':extra['id']}).status_code==409


def test_chat_connection_review_uses_current_bank_rows_and_never_closes(ai_bank):
    t=login(ai_bank);extra=opened(ai_bank,t,'자동모으기 통장');g=goal(ai_bank,t)
    approve(ai_bank,t,'goal-auto',params(ai_bank,t,g,extra['id']))
    before=detail(ai_bank,t,g)
    run=ask(ai_bank,t,'자동모으기 통장 해지 전 확인해줘')
    assert run['status']=='done' and run['ai']['mode']=='rules'
    assert '매달 목표 자동모으기 1건' in run['text']
    assert 'operation' not in run and detail(ai_bank,t,g)==before
    assert not review(ai_bank,t,extra['id'])['isClosed']
    unknown=ask(ai_bank,t,'없는 통장 연결 업무 보여줘')
    assert unknown['status']=='done' and '정확한 이름' in unknown['text']
