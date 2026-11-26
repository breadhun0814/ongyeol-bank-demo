from concurrent.futures import ThreadPoolExecutor
import pytest
from test_api import bank, login, ok, post

MAIN = 'DEMO-CHECKING'


def approve(client, token, operation, data):
    preview = ok(client, token, operation+'-preview', data)
    result = ok(client, token, operation+'-confirm', {'id':preview['id']})
    assert ok(client, token, operation+'-confirm', {'id':preview['id']}) == result
    return result


def opened(client, token, name='생활비 통장'):
    return approve(client, token, 'checking-open', {'name':name})


def move(client, token, account, amount=100000):
    return approve(client, token, 'own-move', {'fromAccountId':MAIN, 'toAccountId':account, 'amount':amount, 'memo':'내 돈 이동'})


def test_new_account_zero_balance_owner_scope_and_old_account_unchanged(bank):
    token, other = login(bank), login(bank,'personal','personal-2')
    p = ok(bank, token, 'checking-open-preview', {'name':'생활비 통장'})
    assert len(ok(bank, token, 'checking-list')['accounts']) == 1
    row = ok(bank, token, 'checking-open-confirm', {'id':p['id']})
    assert row['balance'] == 0 and row['number'].startswith('OG-DEMO-')
    state = ok(bank, token, 'state')
    assert state['balance'] == state['checking']['totalBalance'] == 3850000
    assert post(bank, other, 'checking-detail', {'id':row['id']}).status_code == 404
    assert len(ok(bank, other, 'checking-list')['accounts']) == 1


def test_own_move_conserves_money_two_immutable_legs_and_per_account_ledger(bank):
    token = login(bank)
    row = opened(bank, token)
    result = move(bank, token, row['id'])
    assert result['fromAccount']['balance'] == 3750000 and result['toAccount']['balance'] == 100000
    assert ok(bank, token, 'checking-list')['totalBalance'] == 3850000
    a = ok(bank, token, 'ledger-search', {'accountId':MAIN})
    b = ok(bank, token, 'checking-detail', {'id':row['id']})['ledger']
    assert a['debitTotal'] == b['creditTotal'] == 100000
    assert len(a['transactions']) == len(b['transactions']) == 1
    assert a['transactions'][0]['groupId'] == b['transactions'][0]['groupId']
    assert ok(bank, token, 'financial-summary', {})['transferOut'] == 0
    changed = ok(bank, token, 'checking-rename', {'id':row['id'],'revision':result['toAccount']['revision'],'name':'새 생활비'})
    assert changed['name'] == '새 생활비'
    assert ok(bank, token, 'ledger-search', {'accountId':MAIN})['transactions'][0]['toAccount']['name'] == '생활비 통장'


def test_default_applies_new_instant_only_and_preview_pins_source(bank):
    token = login(bank)
    row = opened(bank, token)
    move(bank, token, row['id'])
    approve(bank, token, 'checking-default', {'id':row['id']})
    p = ok(bank, token, 'transfer-preview', {'recipient':'김하늘','amount':20000})
    assert p['sourceAccountId'] == row['id'] and p['balance'] == 100000
    result = ok(bank, token, 'transfer-confirm', {'id':p['id']})
    assert result['sourceAccount']['name'] == '생활비 통장'
    state = ok(bank, token, 'state')
    assert state['balance'] == 3750000 and state['checking']['totalBalance'] == 3830000
    assert ok(bank, token, 'checking-detail', {'id':row['id']})['account']['balance'] == 80000
    assert ok(bank, token, 'receipt', {'id':result['id']})['sourceAccountId'] == row['id']
    schedule = approve(bank, token, 'schedule', {'recipient':'예약 고객','amount':5000,'days':1})
    ok(bank, login(bank,'admin'), 'clock', {'days':1})
    assert ok(bank, token, 'state')['balance'] == 3745000
    assert ok(bank, token, 'checking-detail', {'id':row['id']})['account']['balance'] == 80000


def test_global_instant_limit_applies_across_accounts_and_no_stale_preview(bank):
    token = login(bank)
    row = opened(bank, token)
    move(bank, token, row['id'])
    approve(bank, token, 'transfer-limit', {'perTransfer':60000,'daily':60000})
    approve(bank, token, 'transfer', {'recipient':'김하늘','amount':40000,'sourceAccountId':row['id']})
    assert post(bank, token, 'transfer-preview', {'recipient':'김하늘','amount':20001,'sourceAccountId':MAIN}).status_code == 409
    p = ok(bank, token, 'own-move-preview', {'fromAccountId':row['id'],'toAccountId':MAIN,'amount':100})
    move(bank, token, row['id'], 100)
    assert post(bank, token, 'own-move-confirm', {'id':p['id']}).status_code == 409


def test_close_zero_nondefault_keeps_history_and_rejects_future_usage(bank):
    token = login(bank)
    row = opened(bank, token)
    move(bank, token, row['id'])
    assert post(bank, token, 'checking-close-preview', {'id':row['id']}).status_code == 409
    approve(bank, token, 'own-move', {'fromAccountId':row['id'],'toAccountId':MAIN,'amount':100000})
    approve(bank, token, 'checking-default', {'id':row['id']})
    assert post(bank, token, 'checking-close-preview', {'id':row['id']}).status_code == 409
    approve(bank, token, 'checking-default', {'id':MAIN})
    closed = approve(bank, token, 'checking-close', {'id':row['id']})
    assert closed['status'] == '해지 완료'
    assert len(ok(bank, token, 'checking-detail', {'id':row['id']})['ledger']['transactions']) == 2
    assert post(bank, token, 'transfer-preview', {'recipient':'고객','amount':1,'sourceAccountId':row['id']}).status_code == 409
    assert post(bank, token, 'checking-close-preview', {'id':MAIN}).status_code == 409


def test_account_cap_unique_names_strict_input_and_role_scope(bank):
    token = login(bank)
    for i in range(4): opened(bank, token, '추가 계좌 '+str(i))
    assert post(bank, token, 'checking-open-preview', {'name':'여섯 번째'}).status_code == 409
    assert post(bank, token, 'own-move-preview', {'fromAccountId':MAIN,'toAccountId':MAIN,'amount':1}).status_code == 400
    assert post(bank, token, 'own-move-preview', {'fromAccountId':MAIN,'toAccountId':'fake','amount':True}).status_code == 422
    assert post(bank, token, 'recurring-preview', {'recipient':'고객','amount':1,'unit':'month','interval':1,'firstDate':'2026-12-01','remainingRuns':1,'sourceAccountId':True}).status_code == 422
    for role in ['business','staff','admin']:
        assert post(bank, login(bank,role), 'checking-list').status_code == 403


def test_concurrent_own_moves_cannot_create_money(bank):
    token = login(bank)
    row = opened(bank, token)
    previews = [ok(bank, token, 'own-move-preview', {'fromAccountId':MAIN,'toAccountId':row['id'],'amount':3000000}) for _ in range(2)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda p:post(bank, token, 'own-move-confirm', {'id':p['id']}), previews))
    assert sorted(r.status_code for r in results) == [200,409]
    assert ok(bank, token, 'checking-list')['totalBalance'] == 3850000


def test_rules_chat_uses_funded_default_even_when_linked_account_empty_and_scoped_statements(bank):
    token,other=login(bank),login(bank,'personal','personal-2')
    row=opened(bank,token)
    move(bank,token,row['id'],3850000)
    approve(bank,token,'checking-default',{'id':row['id']})
    reply=ok(bank,token,'chat',{'text':'홍길동에게 100원 이체'})
    assert reply['proposal']['sourceAccountId']==row['id']
    result=ok(bank,token,'transfer-confirm',{'id':reply['proposal']['id']})
    certificate=ok(bank,token,'statement',{'kind':'balance','accountId':row['id']})
    assert certificate['balance']==3849900 and certificate['account']=='생활비 통장'
    assert post(bank,other,'statement',{'kind':'balance','accountId':row['id']}).status_code==404
    assert ok(bank,token,'statement',{'kind':'transactions','accountId':MAIN})['transfers']==[]
    assert ok(bank,token,'statement',{'kind':'transactions','accountId':row['id']})['transfers'][0]['id']==result['id']
    assert '3,849,900원' in ok(bank,token,'chat',{'text':'생활비 통장 잔액 알려줘'})['text']
