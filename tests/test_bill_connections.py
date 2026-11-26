import base64,csv,hashlib,io
from concurrent.futures import ThreadPoolExecutor
from datetime import date,timedelta
from threading import Barrier
import pytest
from backend.db import transaction
from backend.models import BillInvoice
from test_api import bank,login,ok,post
from test_checking import MAIN,approve,opened,move


def connect(client,token,**changes):
    data={'billerId':'ELECTRIC','customerNumber':'DEMO-1001','alias':'우리 집 전기','accountId':MAIN,'automatic':False,'monthlyLimit':100000,
          'registryRevision':ok(client,token,'bill-connections')['registryRevision'],'reason':'가상 기관 연결 확인',**changes}
    return approve(client,token,'bill-connection-open',data)['connection']


def update(client,token,connection,**changes):
    data={k:connection[k] for k in ('id','revision','alias','accountId','automatic','monthlyLimit')}
    return approve(client,token,'bill-connection-update',{**data,'reason':'가상 연결 조건 변경',**changes})['connection']


def synchronize(client,token,*connections,month=None):return approve(client,token,'bill-sync',{'connectionIds':[c['id'] for c in connections],'month':month})


def due_days(client,token,bill):return (date.fromisoformat(bill['dueDate'])-date.fromisoformat(ok(client,token,'state')['clockDate'])).days


def csv_payload(client,token,rows=None,raw=None):
    if raw is None:
        period=ok(client,token,'state')['clockDate'][:7]
        current=date.fromisoformat(period+'-01');next_month=(current.replace(day=28)+timedelta(days=4)).replace(day=1)
        out=io.StringIO(newline='');writer=csv.writer(out,lineterminator='\r\n');writer.writerow(['기관코드','고객번호','청구월','금액','납기일','메모'])
        for r in rows or [['ELECTRIC','DEMO-1001',period,'45,000',next_month.replace(day=7).isoformat(),'합성 메모']]:writer.writerow(r)
        raw=out.getvalue().encode('utf-8-sig')
    return {'filename':'합성 청구서.csv','content':base64.b64encode(raw).decode()},raw


def test_connection_preview_no_money_masked_number_confirm_once_and_reconnect_identity(bank):
    token=login(bank)
    c=connect(bank,token)
    assert c['customerNumberMasked'].endswith('1001') and 'customerNumber' not in c
    assert len(ok(bank,token,'bill-connections')['directory'])==4
    assert not ok(bank,token,'bill-list')['bills'] and ok(bank,token,'state')['balance']==3850000
    assert post(bank,token,'bill-connection-open-preview',{'billerId':'ELECTRIC','customerNumber':'demo-1001','alias':'중복','accountId':MAIN,'automatic':False,'monthlyLimit':100000,'registryRevision':1,'reason':'중복 연결'}).status_code==409
    stopped=approve(bank,token,'bill-connection-stop',{'id':c['id'],'revision':c['revision'],'reason':'연결 해지'})['connection']
    assert stopped['status']=='해지'
    new=connect(bank,token)
    assert new['id']==c['id'] and new['revision']==3 and len(new['history'])==3


def test_source_connection_account_scope_and_zero_balance_closure_guard(bank):
    token,other=login(bank),login(bank,'personal','personal-2');source=opened(bank,token)
    c=connect(bank,token,accountId=source['id'])
    assert post(bank,token,'checking-close-preview',{'id':source['id']}).status_code==409
    assert post(bank,other,'bill-sync-preview',{'connectionIds':[c['id']]}).status_code==404
    assert not ok(bank,other,'bill-connections')['connections']
    approve(bank,token,'bill-connection-stop',{'id':c['id'],'revision':c['revision'],'reason':'계좌 해지를 위해 중지'})
    assert approve(bank,token,'checking-close',{'id':source['id']})['status']=='해지 완료'


def test_simulated_sync_only_registers_then_automatic_payment_once_and_original_receipt(bank):
    token,admin=login(bank),login(bank,'admin');source=opened(bank,token);move(bank,token,source['id'],100000)
    c=connect(bank,token,accountId=source['id'],automatic=True,monthlyLimit=45000)
    result=synchronize(bank,token,c);assert result['count']==result['autoReserved']==1
    bill=ok(bank,token,'bill-list')['bills'][0]
    assert bill['status']=='예약 중' and bill['reservationKind']=='automatic' and bill['accountId']==source['id']
    assert ok(bank,token,'checking-detail',{'id':source['id']})['account']['balance']==100000
    forecast=ok(bank,token,'financial-summary',{'horizon':30})['projection']
    ok(bank,admin,'clock',{'days':due_days(bank,token,bill)})
    paid=ok(bank,token,'bill-list')['bills'][0];receipt=ok(bank,token,'bill-receipt',{'id':bill['id']})
    assert paid['status']=='납부 완료' and receipt['sourceAccount']['id']==source['id'] and receipt['autoPayConsent']['monthlyLimit']==45000
    assert receipt['sourceId']==result['sourceId'] and receipt['billingMonth']==bill['billingMonth']
    assert ok(bank,token,'checking-detail',{'id':source['id']})['account']['balance']==55000
    assert ok(bank,token,'checking-list')['totalBalance']==forecast['projectedCheckingTotal']
    repeated=synchronize(bank,token,c,month=bill['billingMonth']);assert repeated['count']==0 and repeated['alreadyImported']
    assert len(ok(bank,token,'ledger-search',{'kind':'bill'})['transactions'])==1


@pytest.mark.parametrize('automatic,limit',[(False,100000),(True,44000)])
def test_disabled_or_over_limit_new_bill_is_unpaid_and_never_scheduled(bank,automatic,limit):
    token,admin=login(bank),login(bank,'admin');c=connect(bank,token,automatic=automatic,monthlyLimit=limit)
    result=synchronize(bank,token,c);bill=ok(bank,token,'bill-list')['bills'][0]
    assert result['autoReserved']==0 and bill['status']=='미납'
    assert '꺼짐' in bill['autoPayHoldReason'] if not automatic else '한도 초과' in bill['autoPayHoldReason']
    ok(bank,admin,'clock',{'days':due_days(bank,token,bill)+1})
    assert ok(bank,token,'state')['balance']==3850000
    receipt=approve(bank,token,'bill-pay',{'id':bill['id'],'accountId':MAIN})
    assert receipt['autoPayConsent'] is None and receipt['reservationKind']=='manual'


def test_failed_automatic_payment_is_not_retried_by_resync_or_later_funds(bank):
    token,admin=login(bank),login(bank,'admin');source=opened(bank,token);move(bank,token,source['id'],1000)
    c=connect(bank,token,accountId=source['id'],automatic=True);synchronize(bank,token,c)
    bill=ok(bank,token,'bill-list')['bills'][0];ok(bank,admin,'clock',{'days':due_days(bank,token,bill)})
    assert ok(bank,token,'bill-list')['bills'][0]['status']=='납부 실패'
    move(bank,token,source['id'],50000);synchronize(bank,token,c,month=bill['billingMonth']);ok(bank,admin,'clock',{'days':1})
    assert ok(bank,token,'bill-list')['bills'][0]['status']=='납부 실패' and ok(bank,token,'checking-detail',{'id':source['id']})['account']['balance']==51000
    approve(bank,token,'bill-pay',{'id':bill['id'],'accountId':source['id']})
    assert ok(bank,token,'checking-detail',{'id':source['id']})['account']['balance']==6000


@pytest.mark.parametrize('stop',[False,True])
def test_automatic_consent_revocation_cancels_pending_auto_reservations_without_money(bank,stop):
    token=login(bank);c=connect(bank,token,automatic=True);synchronize(bank,token,c)
    bill=ok(bank,token,'bill-list')['bills'][0]
    if stop:result=approve(bank,token,'bill-connection-stop',{'id':c['id'],'revision':c['revision'],'reason':'동의 철회'})
    else:
        data={k:c[k] for k in ('id','revision','alias','accountId','automatic','monthlyLimit')};data.update(automatic=False,reason='자동 납부 끄기')
        result=approve(bank,token,'bill-connection-update',data)
    assert result['cancelledBillIds']==[bill['id']]
    current=ok(bank,token,'bill-list')['bills'][0]
    assert current['status']=='미납' and current['scheduledDate'] is None and current['attempts'][-1]['autoPayConsent']['connectionId']==c['id']
    assert ok(bank,token,'state')['balance']==3850000


def test_manual_reservation_is_not_cancelled_by_automatic_consent_revocation(bank):
    token=login(bank);c=connect(bank,token,automatic=True);synchronize(bank,token,c);bill=ok(bank,token,'bill-list')['bills'][0]
    approve(bank,token,'bill-stop',{'id':bill['id']})
    approve(bank,token,'bill-pay',{'id':bill['id'],'accountId':MAIN,'scheduledDate':bill['dueDate']})
    result=approve(bank,token,'bill-connection-stop',{'id':c['id'],'revision':c['revision'],'reason':'자동 연결만 중지'})
    current=ok(bank,token,'bill-list')['bills'][0]
    assert not result['cancelledBillIds'] and current['status']=='예약 중' and current['reservationKind']=='manual' and current['autoPayConsent'] is None


def test_account_and_limit_change_keeps_previously_approved_auto_bill_contract(bank):
    token=login(bank);first,second=opened(bank,token),opened(bank,token,'다음 청구 출금')
    c=connect(bank,token,accountId=first['id'],automatic=True);synchronize(bank,token,c)
    update(bank,token,c,accountId=second['id'],monthlyLimit=1000)
    bill=ok(bank,token,'bill-list')['bills'][0]
    assert bill['accountId']==first['id'] and bill['autoPayConsent']['monthlyLimit']==100000
    assert post(bank,token,'checking-close-preview',{'id':first['id']}).status_code==409


def test_new_pending_auto_bill_after_stop_preview_requires_reconfirmation(bank):
    token=login(bank);c=connect(bank,token,automatic=True)
    p=ok(bank,token,'bill-connection-stop-preview',{'id':c['id'],'revision':c['revision'],'reason':'목록 확인 후 해지'})
    synchronize(bank,token,c)
    assert post(bank,token,'bill-connection-stop-confirm',{'id':p['id']}).status_code==409
    assert ok(bank,token,'bill-connections')['connections'][0]['status']=='연결 중'


def test_csv_original_bom_crlf_multiline_row_and_owner_scope_preserved_exactly(bank):
    token,other=login(bank),login(bank,'personal','personal-2');c=connect(bank,token)
    payload,raw=csv_payload(bank,token)
    out=io.StringIO(newline='');writer=csv.writer(out,lineterminator='\r\n');writer.writerow(['기관코드','고객번호','청구월','금액','납기일','메모'])
    source=list(csv.reader(io.StringIO(raw.decode('utf-8-sig'),newline='')))[1:];source[0][5]='합성\n메모';writer.writerow([])
    for r in source:writer.writerow(r)
    raw=out.getvalue().encode('utf-8-sig');payload,_=csv_payload(bank,token,raw=raw)
    p=ok(bank,token,'bill-csv-preview',payload)
    assert not ok(bank,token,'bill-list')['bills'] and p['source']['sourceId']==hashlib.sha256(raw).hexdigest()
    assert p['bills'][0]['sourceLineStart']==3
    assert p['bills'][0]['sourceLineEnd']==4
    result=ok(bank,token,'bill-csv-confirm',{'id':p['id']});stored=ok(bank,token,'bill-source-read',{'sourceId':result['sourceId']})
    assert base64.b64decode(stored['content'])==raw
    assert post(bank,other,'bill-source-read',{'sourceId':result['sourceId']}).status_code==404
    assert approve(bank,token,'bill-csv',payload)['count']==0


def test_same_invoice_across_different_source_bytes_not_registered_or_reserved_twice(bank):
    token=login(bank);connect(bank,token,automatic=True)
    p,raw=csv_payload(bank,token);one=approve(bank,token,'bill-csv',p)
    second,_=csv_payload(bank,token,raw=raw.replace(b'\r\n',b'\n'))
    two=approve(bank,token,'bill-csv',second)
    assert one['sourceId']!=two['sourceId'] and two['count']==0 and two['duplicateCount']==1 and two['autoReserved']==0
    assert len(ok(bank,token,'bill-list')['bills'])==1


def test_reconnect_does_not_duplicate_same_customer_month_invoice(bank):
    token=login(bank);c=connect(bank,token);synchronize(bank,token,c)
    approve(bank,token,'bill-connection-stop',{'id':c['id'],'revision':c['revision'],'reason':'연결 재검토'})
    resumed=connect(bank,token);synchronize(bank,token,resumed)
    assert len(ok(bank,token,'bill-list')['bills'])==1


@pytest.mark.parametrize('amount',['0','-1','1.5','1e3','true','=SUM(A1)','01','100,000,001','9'*5000])
def test_invalid_csv_amount_never_imports_partial_data(bank,amount):
    token=login(bank);connect(bank,token);payload,raw=csv_payload(bank,token)
    text=raw.decode('utf-8-sig');rows=list(csv.reader(io.StringIO(text,newline='')));rows[1][3]=amount
    out=io.StringIO(newline='');csv.writer(out).writerows(rows);bad,_=csv_payload(bank,token,raw=out.getvalue().encode('utf-8-sig'))
    assert post(bank,token,'bill-csv-preview',bad).status_code==400
    assert not ok(bank,token,'bill-list')['bills']


def test_csv_amount_at_allowed_maximum(bank):
    token=login(bank);connect(bank,token)
    _,raw=csv_payload(bank,token)
    payload,_=csv_payload(bank,token,raw=raw.replace(b'45,000',b'100,000,000'))
    preview=ok(bank,token,'bill-csv-preview',payload)
    assert preview['total']==100000000


def test_corrected_csv_preserves_original_and_requires_new_payment_approval(bank):
    token=login(bank)
    other=login(bank,'personal','personal-2')
    admin=login(bank,'admin')
    connect(bank,token,automatic=True)
    original,raw=csv_payload(bank,token)
    receipt=approve(bank,token,'bill-csv',original)
    old,=ok(bank,token,'bill-list')['bills']
    template=ok(bank,token,'bill-correction-template',{'id':old['id']})
    template_bytes=base64.b64decode(template['content'])
    assert b'DEMO-1001' in template_bytes and '합성 메모'.encode() not in template_bytes
    assert post(bank,other,'bill-correction-template',{'id':old['id']}).status_code==404
    replacement,updated=csv_payload(bank,token,raw=template_bytes.replace(b',45000,',b',46000,'))
    data={**replacement,'filename':'정정 청구서.csv','id':old['id'],'revision':old['revision'],'reason':'납부 금액 정정'}
    assert old['status']=='예약 중'
    assert post(bank,other,'bill-correction-preview',data).status_code==404
    assert post(bank,token,'bill-csv-preview',replacement).status_code==409
    preview=ok(bank,token,'bill-correction-preview',data)
    duplicate_preview=ok(bank,token,'bill-correction-preview',data)
    assert preview['previous']['amount']==45000 and preview['replacement']['amount']==46000
    assert preview['impact']['unpaidBefore']==45000 and preview['impact']['unpaidAfter']==46000
    assert preview['impact']['scheduledOutflowRemoved']==45000 and preview['impact']['scheduledAccount']['id']==MAIN
    assert ok(bank,token,'bill-list')['bills']==[old]
    result=ok(bank,token,'bill-correction-confirm',{'id':preview['id']})
    assert result['cancelledReservation']
    assert post(bank,token,'bill-correction-confirm',{'id':duplicate_preview['id']}).status_code==409
    new,=ok(bank,token,'bill-list')['bills']
    assert (new['amount'],new['status'],new['scheduledDate'],new['revision'])==(46000,'미납',None,old['revision']+1)
    assert new['memo']==old['memo']
    assert new['corrections'][0]['sourceId']==receipt['sourceId']
    assert new['corrections'][0]['autoPayConsent']==old['autoPayConsent']
    assert ok(bank,token,'state')['balance']==3850000
    for source_id,content in ((receipt['sourceId'],raw),(new['sourceId'],updated)):
        assert base64.b64decode(ok(bank,token,'bill-source-read',{'sourceId':source_id})['content'])==content
    replay=ok(bank,token,'bill-csv-preview',{**original,'filename':'이전 원본 재제출.csv'})
    assert replay['alreadyImported'] and replay['newCount']==replay['autoReservedCount']==0
    assert replay['source']['filename']==original['filename']
    repeated=ok(bank,token,'bill-csv-confirm',{'id':replay['id']})
    assert repeated['duplicateIds']==[new['id']]
    assert ok(bank,token,'bill-list')['bills']==[new]
    days=due_days(bank,token,old)
    assert days>0
    ok(bank,admin,'clock',{'days':days+1})
    overdue,=ok(bank,token,'bill-list')['bills']
    for field in ('id','status','amount','scheduledDate','revision','sourceId','attempts'):
        assert overdue[field]==new[field]
    assert ok(bank,token,'state')['balance']==3850000
    assert post(bank,token,'bill-receipt',{'id':new['id']}).status_code==409
    approve(bank,token,'bill-pay',{'id':new['id'],'accountId':MAIN})
    paid_receipt=ok(bank,token,'bill-receipt',{'id':new['id']})
    assert paid_receipt['amount']==46000 and paid_receipt['sourceId']==new['sourceId']
    assert paid_receipt['correctionSummary']=={'count':1,'previousAmount':45000,'previousDueDate':old['dueDate'],
        'previousSourceId':receipt['sourceId'],'appliedDueDate':new['dueDate']}
    paid,=ok(bank,token,'bill-list')['bills']
    assert post(bank,token,'bill-correction-preview',{**data,'revision':paid['revision']}).status_code==409


def test_correction_rejects_payment_preview_from_previous_revision(bank):
    token=login(bank)
    connect(bank,token)
    original,raw=csv_payload(bank,token)
    approve(bank,token,'bill-csv',original)
    invoice,=ok(bank,token,'bill-list')['bills']
    payment=ok(bank,token,'bill-pay-preview',{'id':invoice['id'],'accountId':MAIN})
    updated,_=csv_payload(bank,token,raw=raw.replace(b'45,000',b'46,000'))
    approve(bank,token,'bill-correction',{**updated,'id':invoice['id'],'revision':invoice['revision'],'reason':'금액 검토'})
    assert post(bank,token,'bill-pay-confirm',{'id':payment['id']}).status_code==409
    assert ok(bank,token,'state')['balance']==3850000


def test_correction_requires_a_fresh_preview_when_total_unpaid_changes(bank):
    token=login(bank)
    connect(bank,token)
    original,raw=csv_payload(bank,token)
    approve(bank,token,'bill-csv',original)
    invoice,=ok(bank,token,'bill-list')['bills']
    other=approve(bank,token,'bill-import',{})['created'][0]
    replacement,_=csv_payload(bank,token,raw=raw.replace(b'45,000',b'46,000'))
    data={**replacement,'id':invoice['id'],'revision':invoice['revision'],'reason':'금액 정정'}
    stale=ok(bank,token,'bill-correction-preview',data)
    approve(bank,token,'bill-pay',{'id':other,'accountId':MAIN})
    rejected=post(bank,token,'bill-correction-confirm',{'id':stale['id']})
    assert rejected.status_code==409 and '미납 합계' in rejected.text
    listing=ok(bank,token,'bill-list')
    assert next(b for b in listing['bills'] if b['id']==invoice['id'])==invoice
    fresh=ok(bank,token,'bill-correction-preview',data)
    assert fresh['impact']['unpaidBefore']==listing['unpaidTotal']
    corrected=ok(bank,token,'bill-correction-confirm',{'id':fresh['id']})
    assert corrected['revision']==invoice['revision']+1


def test_concurrent_corrections_save_only_one_source_and_revision(bank):
    token = login(bank)
    connect(bank, token, automatic=True)
    original, raw = csv_payload(bank, token)
    approve(bank, token, 'bill-csv', original)
    invoice, = ok(bank, token, 'bill-list')['bills']
    previews = []
    for amount in (46000, 47000):
        replacement, _ = csv_payload(bank, token, raw=raw.replace(b'45,000', str(amount).encode()))
        previews.append(ok(bank, token, 'bill-correction-preview', {
            **replacement, 'id': invoice['id'], 'revision': invoice['revision'], 'reason': '동시 정정 검토',
        }))
    barrier = Barrier(2, timeout=5)

    def confirm(preview):
        barrier.wait()
        return post(bank, token, 'bill-correction-confirm', {'id': preview['id']})

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(confirm, previews))
    assert sorted(response.status_code for response in results) == [200, 409]
    winner, = [proposal for proposal, response in zip(previews, results) if response.status_code == 200]
    saved, = ok(bank, token, 'bill-list')['bills']
    assert saved['revision'] == invoice['revision'] + 1
    assert saved['amount'] == winner['replacement']['amount']
    assert saved['sourceId'] == winner['source']['sourceId']
    assert len(saved['corrections']) == 1 and saved['status'] == '미납'
    assert len(ok(bank, token, 'bill-connections')['sources']) == 2
    assert ok(bank, token, 'state')['balance'] == 3850000


def test_unknown_customer_conflict_duplicate_month_and_invalid_csv_headers_rejected(bank):
    token=login(bank);connect(bank,token);p,raw=csv_payload(bank,token);rows=list(csv.reader(io.StringIO(raw.decode('utf-8-sig'),newline='')))
    for change in ['unknown','duplicate','header']:
        altered=[row[:] for row in rows]
        if change=='unknown':altered[1][1]='DEMO-OTHER'
        elif change=='duplicate':altered.append(altered[1][:])
        else:altered[0][1]='기관코드'
        out=io.StringIO(newline='');csv.writer(out).writerows(altered);bad,_=csv_payload(bank,token,raw=out.getvalue().encode('utf-8-sig'))
        assert post(bank,token,'bill-csv-preview',bad).status_code in {400,404}
        assert not ok(bank,token,'bill-list')['bills']
    approve(bank,token,'bill-csv',p)
    changed,_=csv_payload(bank,token,raw=raw.replace(b'45,000',b'46,000'))
    assert post(bank,token,'bill-csv-preview',changed).status_code==409
    assert ok(bank,token,'bill-list')['bills'][0]['amount']==45000


def test_csv_template_and_source_are_owned_and_no_automatic_external_fetch(bank):
    token=login(bank);c=connect(bank,token)
    template=ok(bank,token,'bill-csv-template');raw=base64.b64decode(template['content'])
    assert raw.startswith(b'\xef\xbb\xbf') and hashlib.sha256(raw).hexdigest()==template['sha256']
    assert 'DEMO-1001' in raw.decode('utf-8-sig')
    assert not ok(bank,token,'bill-list')['bills']
    assert approve(bank,token,'bill-csv',{'filename':template['filename'],'content':template['content']})['count']==1


@pytest.mark.parametrize('role',['business','staff','admin'])
def test_bill_connections_and_sources_customer_only(bank,role):
    token=login(bank,role)
    assert post(bank,token,'bill-connections').status_code==403
    assert post(bank,token,'bill-csv-template').status_code==403
    assert post(bank,token,'bill-source-read',{'sourceId':'a'*64}).status_code==403


def test_changed_connection_or_clock_invalidates_unconfirmed_import(bank):
    token,admin=login(bank),login(bank,'admin');c=connect(bank,token,automatic=True)
    p=ok(bank,token,'bill-sync-preview',{'connectionIds':[c['id']]})
    update(bank,token,c,automatic=False)
    assert post(bank,token,'bill-sync-confirm',{'id':p['id']}).status_code==409
    p=ok(bank,token,'bill-sync-preview',{'connectionIds':[c['id']]});ok(bank,admin,'clock',{'days':1})
    assert post(bank,token,'bill-sync-confirm',{'id':p['id']}).status_code==409
    assert not ok(bank,token,'bill-list')['bills']


def test_bad_encoding_oversize_malformed_csv_and_invalid_dates_leave_no_rows(bank):
    token=login(bank);connect(bank,token);p,original=csv_payload(bank,token)
    rows=list(csv.reader(io.StringIO(original.decode('utf-8-sig'),newline='')))
    invalid=[]
    invalid.append(b'\xff\xfe');invalid.append(b'a'*65537)
    invalid.append(original+b'"unclosed')
    for field,value in [(2,'2026-13'),(4,'2026-02-30')]:
        changed=[r[:] for r in rows];changed[1][field]=value;out=io.StringIO(newline='');csv.writer(out).writerows(changed);invalid.append(out.getvalue().encode('utf-8-sig'))
    out=io.StringIO(newline='');csv.writer(out).writerows([rows[0]]+[rows[1]]*31);invalid.append(out.getvalue().encode('utf-8-sig'))
    for raw in invalid:
        bad,_=csv_payload(bank,token,raw=raw);assert post(bank,token,'bill-csv-preview',bad).status_code in {400,422}
    assert post(bank,token,'bill-csv-preview',{**p,'filename':'../합성.csv'}).status_code==400
    assert not ok(bank,token,'bill-list')['bills']


def test_overdue_csv_is_not_automatically_paid_or_scheduled(bank):
    token=login(bank);connect(bank,token,automatic=True);p,raw=csv_payload(bank,token)
    rows=list(csv.reader(io.StringIO(raw.decode('utf-8-sig'),newline='')));rows[1][4]=ok(bank,token,'state')['clockDate']
    out=io.StringIO(newline='');csv.writer(out).writerows(rows);payload,_=csv_payload(bank,token,raw=out.getvalue().encode('utf-8-sig'))
    result=approve(bank,token,'bill-csv',payload);bill=ok(bank,token,'bill-list')['bills'][0]
    assert result['autoReserved']==0 and bill['status']=='미납' and '도래' in bill['autoPayHoldReason']
    assert ok(bank,token,'state')['balance']==3850000


def test_total_invoice_limit_is_exact_for_legacy_examples_and_connected_import(bank):
    token=login(bank);c=connect(bank,token);today=ok(bank,token,'state')['clockDate']
    with transaction(bank.app.state.engine) as s:
        for index in range(119):
            s.add(BillInvoice(id='limit-'+str(index),owner='customer-1',reference='LIMIT-'+str(index),amount=1,revision=1,body={'name':'한도 합성','dueDate':today,'status':'미납','createdAt':today+'T00:00:00Z','attempts':[]}))
    assert post(bank,token,'bill-import-preview').status_code==409
    assert synchronize(bank,token,c)['count']==1
    assert len(ok(bank,token,'bill-list')['bills'])==120


def test_full_64kb_csv_is_accepted_without_transport_truncation_and_bytes_preserved(bank):
    token=login(bank);connect(bank,token);_,raw=csv_payload(bank,token)
    raw+=b'\n'*(65536-len(raw));payload,_=csv_payload(bank,token,raw=raw)
    result=approve(bank,token,'bill-csv',payload)
    source=ok(bank,token,'bill-source-read',{'sourceId':result['sourceId']})
    assert source['bytes']==65536 and base64.b64decode(source['content'])==raw


def test_all_original_source_summaries_are_accessible_without_raw_blob_or_other_owner_data(bank):
    token,other=login(bank),login(bank,'personal','personal-2');connect(bank,token)
    first,raw=csv_payload(bank,token);approve(bank,token,'bill-csv',first)
    second,_=csv_payload(bank,token,raw=raw.replace(b'\r\n',b'\n'));approve(bank,token,'bill-csv',second)
    sources=ok(bank,token,'bill-connections')['sources']
    assert len(sources)==2 and {r['newCount'] for r in sources}=={0,1}
    assert sum(r['duplicateCount'] for r in sources)==1 and all('content' not in r for r in sources)
    assert not ok(bank,other,'bill-connections')['sources']
    assert all(ok(bank,token,'bill-source-read',{'sourceId':r['sourceId']})['sourceId']==r['sourceId'] for r in sources)
