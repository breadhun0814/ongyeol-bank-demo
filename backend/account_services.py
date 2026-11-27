"""Demo account information and owner-scoped instant-transfer controls."""
import hashlib
import re
from datetime import datetime

from .domain import SEOUL,require,stamp,won
from .models import AccountPreference,Payee,Transfer
from .recurring import clock_date

DEFAULT_LIMITS={'perTransfer':100000000,'daily':100000000,'revision':0}


def number(owner):return 'OG-DEMO-'+hashlib.sha256(owner.encode()).hexdigest()[:10].upper()


def limits(bank):
    row=bank.s.get(AccountPreference,bank.owner)
    return {**DEFAULT_LIMITS,**((row.body if row else {}).get('transferLimits',{}))}


def daily_used(bank):
    today=clock_date(bank).isoformat()
    total=0
    for row in bank.rows(Transfer):
        body=row.body
        actual_day=datetime.fromisoformat(body['at'].replace('Z','+00:00')).astimezone(SEOUL).date().isoformat()
        if body.get('transferType','instant')=='instant' and body.get('mockDate',actual_day)==today:
            total+=row.amount
    return total


def overview(bank):
    from .preferences import view
    pref=view(bank)
    current=limits(bank)
    used=daily_used(bank)
    return {'accountId':'DEMO-CHECKING','demoAccountNumber':number(bank.owner),'accountAlias':pref['accountAlias'],
            'ownerName':bank.user.name,'balance':bank.account().balance,'version':bank.account().version,
            'clockDate':clock_date(bank).isoformat(),'limits':current,'instantTransferredToday':used,
            'instantRemainingToday':max(0,current['daily']-used),'limitChanges':pref.get('transferLimitChanges',[]),
            'notice':'한도는 가상 즉시 이체에 적용합니다. 예약·반복 이체는 기존 예약 조건을 따릅니다. 이전 종류 구분이 없는 기록은 은행 기록일로 집계합니다. OG-DEMO 번호는 실제 계좌번호가 아닙니다.'}


def check_transfer(bank,amount):
    current=limits(bank)
    require(amount<=current['perTransfer'],'가상 즉시 이체의 1회 한도를 초과했습니다.',409)
    require(daily_used(bank)+amount<=current['daily'],'모의 날짜의 가상 즉시 이체 남은 한도가 부족합니다.',409)


def prepare_transfer(bank,data):
    from .checking import default_id, owned, view
    check_transfer(bank,data['amount'])
    result=dict(data)
    result['sourceAccountId'] = data.get('sourceAccountId') or default_id(bank)
    owned(bank, result['sourceAccountId'])
    result['sourceAccount'] = view(bank, result['sourceAccountId'])
    result['transferLimitSnapshot']={**limits(bank),'remainingBefore':max(0,limits(bank)['daily']-daily_used(bank))}
    if data.get('payeeId'):
        payee=bank.s.get(Payee,data['payeeId'])
        require(payee and payee.owner==bank.owner,'이 고객의 저장한 받는 분을 찾을 수 없습니다.',404)
        require(payee.name==data['recipient'],'저장한 받는 분과 입력한 이름이 다릅니다. 다시 선택해 주세요.',409)
        from .retail_services import INTERNAL_NUMBER
        require(not INTERNAL_NUMBER.fullmatch(payee.body.get('accountNumber','').upper()),
                '온결은행 시연 계좌번호로 이체하려면 내부 이체를 사용해 주세요.',409)
        result['payeeSnapshot']={'id':payee.id,'name':payee.name,'revision':payee.body.get('revision',1),
                                 **{k:payee.body.get(k,'') for k in ['bankName','accountNumber','alias']}}
    return result


def confirm_transfer(bank,data):
    check_transfer(bank,data['amount'])
    saved=data.get('payeeSnapshot')
    if saved:
        payee=bank.s.get(Payee,saved['id'])
        require(payee and payee.owner==bank.owner and payee.body.get('revision',1)==saved['revision'],'저장한 받는 분 정보가 바뀌었습니다. 다시 미리보기해 주세요.',409)


def route(bank,path,data):
    if path=='account-overview':return overview(bank)
    current=limits(bank)
    require(data['perTransfer']<=data['daily'],'1회 한도는 하루 한도보다 클 수 없습니다.')
    require(data['daily']>=daily_used(bank),'이미 이체한 금액보다 하루 한도를 낮출 수 없습니다.',409)
    require((data['perTransfer'],data['daily'])!=(current['perTransfer'],current['daily']),'현재 즉시 이체 한도와 같습니다.')
    return bank.preview(path,{**data,'previous':current,'settingsRevision':current['revision'],'accountVersion':bank.account().version,
                              'usedToday':daily_used(bank),'clockDate':clock_date(bank).isoformat(),'scope':'가상 즉시 이체만 적용'})


def confirm(bank,data):
    require(limits(bank)['revision']==data['settingsRevision'] and bank.account().version==data['accountVersion'],'계좌나 이체 설정이 변경됐습니다. 다시 확인해 주세요.',409)
    require(data['clockDate']==clock_date(bank).isoformat(),'모의 날짜가 변경됐습니다. 다시 확인해 주세요.',409)
    row=bank.s.get(AccountPreference,bank.owner)
    previous=row.body if row else {}
    changed={'perTransfer':data['perTransfer'],'daily':data['daily'],'revision':data['settingsRevision']+1}
    history=[*previous.get('transferLimitChanges',[]),{'at':stamp(),'by':bank.user.id,'before':data['previous'],'after':changed}][-20:]
    body={**previous,'transferLimits':changed,'transferLimitChanges':history}
    if row:row.body=body
    else:bank.s.add(AccountPreference(owner=bank.owner,body=body))
    bank.account().version+=1
    bank.notify(bank.owner,'가상 즉시 이체 한도 변경 · 1회 '+won(changed['perTransfer'])+' / 하루 '+won(changed['daily']))
    return {'limits':changed,'changed':True}


def metadata(text):
    if '메모' not in text:return {}
    quoted=re.search(r'메모\s*[:=]?\s*["“]([^"”\n]{1,40})["”]\s*$',text)
    plain=re.search(r'메모\s*[:=]?\s+([^;,\n]{1,40})\s*$',text)
    match=quoted or plain
    require(match,'이체 메모는 마지막에 메모 "회비"처럼 40자 이내로 지정해 주세요.')
    return {'memo':match[1].strip()}


def chat(bank,text):
    if bank.role!='personal':return None
    if not re.search(r'계좌\s*(?:정보|번호|상세)|이체\s*한도|남은\s*즉시|1회.*(?:한도|일일|하루|1일)',text):return None
    if re.search('잔액증명서|적금|예금|외화',text):return None
    changing=bool(re.search('바꿔|변경해|설정해',text))
    if changing:
        once=re.findall(r'1회\s*([1-9][\d,]*\s*(?:만|천)?\s*원)',text)
        daily=re.findall(r'(?:하루|일일|1일)\s*([1-9][\d,]*\s*(?:만|천)?\s*원)',text)
        from .ai.workflow import money_in_text,invalid_money_literal
        amounts=money_in_text(text)
        if len(once)!=1 or len(daily)!=1 or len(amounts)!=2 or invalid_money_literal(text,amounts) or re.search(r'하지\s*마|취소|말고|이면|으면|라면|승인\s*없이',text):
            return {'text':'1회와 하루의 즉시 이체 한도를 각각 정수 원화로 지정해 주세요. 예: “1회 20만 원 하루 50만 원 이체 한도로 변경해줘”. 조건부 요청은 변경하지 않습니다.'}
        per,day=money_in_text(once[0])[0],money_in_text(daily[0])[0]
        if not 0<per<=day<=100000000:return {'text':'1회 한도는 하루 한도 이하, 각각 1원~1억 원 범위로 지정해 주세요.'}
        return {'_limitRequest':{'perTransfer':per,'daily':day},'text':'가상 즉시 이체 한도 변경 내용을 확인해 주세요.'}
    d=overview(bank)
    return {'text':d['accountAlias']+' · 시연 계좌번호 '+d['demoAccountNumber']+' · 가상 잔액 '+won(d['balance'])+'\n즉시 이체 한도: 1회 '+won(d['limits']['perTransfer'])+' / 하루 '+won(d['limits']['daily'])+' · 오늘 남은 한도 '+won(d['instantRemainingToday'])+'\n'+d['notice'],
            'accountOverview':d,'evidence':bank.evidence(['DEMO-CHECKING'],'로그인 고객 · 계좌 상세·가상 즉시 이체 한도·모의 날짜')}
