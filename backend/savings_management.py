"""Owned savings contract details; original contracts and ledger entries stay immutable."""
import re

from .domain import require, won
from .models import TermDeposit
from .recurring import clock_date
from .savings import view, quote, installment_date
from .savings_link import account_id as linked_account_id, NOTICE as LINK_NOTICE


def owned(bank, identifier):
    row=bank.s.get(TermDeposit,identifier)
    require(row and row.owner==bank.owner,'이 고객의 예·적금 계좌를 찾을 수 없습니다.',404)
    return row


def details(bank,row):
    body=row.body
    schedule=[]
    if 'payments' in body:
        actual={p['date']:p for p in body['payments']}
        for index in range(body['contract']['months']):
            due=installment_date(body,index).isoformat()
            payment=actual.get(due)
            schedule.append({'occurrence':index+1,'date':due,'plannedAmount':body['monthlyAmount'],
                'amount':payment['amount'] if payment else None,
                'status':payment['status'] if payment else '납입 예정' if body['status']=='운용 중' else '종료로 미실행'})
    next_payment=next((p for p in schedule if p['status']=='납입 예정'),None)
    from .checking import view as account_view,PRIMARY
    source=account_view(bank,linked_account_id(body),allow_closed=True)
    return {'account':view(row),'schedule':schedule,'nextPayment':next_payment,
            'paidOccurrences':sum(p['status']=='납입 완료' for p in schedule),
            'missedOccurrences':sum(p['status']=='잔액 부족' for p in schedule),
            'asOf':clock_date(bank).isoformat(),'currentPayout':quote(row,clock_date(bank)) if body['status']=='운용 중' else body['payout'],
            'fundingAccount':source['name'],'fundingAccountId':source['id'],'sourceAccount':source,'automaticReinvestment':False,
            'originalFundingAccount':body.get('sourceAccount'), 'linkChanges':list(reversed(body.get('linkChanges',[]))), 'linkNotice':LINK_NOTICE,
            'scheduleNotice':'예정 납입은 향후 잔액이 충분하다는 보장이 아닙니다. 잔액 부족 회차는 건너뛰며 자동 재납입하지 않습니다.'}


def route(bank,path,data):
    row=owned(bank,data['id'])
    if path=='savings-account-detail':
        return details(bank,row)
    require(row.revision==data['revision'],'예·적금 계좌가 변경됐습니다. 최신 내용을 다시 확인해 주세요.',409)
    row.body={**row.body,'nickname':data['nickname']}
    row.revision+=1
    return details(bank,row)


def chat(bank,text):
    if bank.role!='personal' or not re.search(r'내\s*(?:가입|예금|적금|예[·/]적금)|가입한\s*(?:상품|예금|적금)|예[·/]적금\s*(?:만기|일정)',text):
        return None
    if re.search('증명서|잔액|원금|가입해|가입신청|해지해|해지 신청',text):
        return None
    if re.search('추천|찾아|상품몰|비교',text):
        return None
    rows=sorted(bank.rows(TermDeposit),key=lambda r:(r.body['openedAt'],r.id),reverse=True)
    if '적금' in text and '예금' not in text and not re.search(r'예[·/]적금',text):
        rows=[row for row in rows if 'payments' in row.body]
    elif '예금' in text and '적금' not in text:
        rows=[row for row in rows if 'payments' not in row.body]
    identifiers=re.findall(r'[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}',text)
    if identifiers:
        require(len(identifiers)==1,'조회할 예·적금 계좌 ID를 하나만 지정해 주세요.')
        rows=[owned(bank,identifiers[0].lower())]
    if not rows:
        return {'text':'현재 로그인한 고객에게 가입한 가상 예·적금이 없습니다.'}
    contracts=[details(bank,row) for row in rows]
    lines=[]
    for d in contracts:
        a=d['account']
        lines.append((a.get('nickname') or a['contract']['name'])+' · '+a['status']+' · 모의 만기 '+a['maturityDate']+' · 현재 납입 원금 '+won(a['principal']))
        if d['nextPayment']:
            lines.append('다음 자동 납입 '+d['nextPayment']['date']+' · '+won(d['nextPayment']['plannedAmount'])+' · 미납 '+str(d['missedOccurrences'])+'회')
    return {'text':'\n'.join(lines)+'\n가상 계약 당시 조건을 조회했습니다. 예정 납입과 예상 이자는 실제 지급 완료 금액이 아닙니다.',
            'savingsContracts':[d['account'] for d in contracts],
            'evidence':bank.evidence([row.id for row in rows],'로그인 고객 · 가입 당시 예·적금 계약·납입 기록')}
