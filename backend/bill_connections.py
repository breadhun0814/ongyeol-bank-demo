"""Local fictional billers and explicit recurring collection consent; no remote requests."""
from .checking import owned as account_owned,view as account_view,touch
from .domain import require,stamp,uid
from .models import AccountPreference,BillInvoice
from .preferences import view as preferences
from .recurring import clock_date

BILLERS={
 'ELECTRIC':{'name':'온결 가상 전기','category':'전기요금','exampleAmount':45000,'dueDay':7},
 'TELECOM':{'name':'온결 가상 통신','category':'통신요금','exampleAmount':55000,'dueDay':10},
 'HOUSING':{'name':'온결 가상 주거','category':'관리비','exampleAmount':120000,'dueDay':14},
 'WATER':{'name':'온결 가상 수도','category':'수도요금','exampleAmount':18000,'dueDay':12},
}
NOTICE='가상 납부 기관입니다. 실제 기관 조회·지로 전송은 없습니다. 청구서를 직접 확인해 불러온 뒤에만 예약하며, 모의 납기일에 승인한 계좌와 월 한도로 한 번 시도합니다. 연결만으로 출금하거나 청구서를 자동 수신하지 않습니다.'
KEY='billConnectionRegistry'


def registry(bank):return preferences(bank).get(KEY,{'revision':0,'items':[]})


def save(bank,data):
    pref=preferences(bank);row=bank.s.get(AccountPreference,bank.owner);body={**pref,KEY:data}
    if row:row.body=body
    else:bank.s.add(AccountPreference(owner=bank.owner,body=body))


def masked(number):return '*'*max(4,len(number)-4)+number[-4:]


def view(item):
    return {k:v for k,v in item.items() if k!='customerNumber'}|{'customerNumberMasked':masked(item['customerNumber']),'billerName':BILLERS[item['billerId']]['name']}


def find(bank,identifier,active=True):
    row=next((r for r in registry(bank)['items'] if r['id']==identifier),None)
    require(row,'이 고객의 납부 기관 연결을 찾을 수 없습니다.',404)
    require(not active or row['status']=='연결 중','해지한 납부 기관 연결입니다.',409)
    return row


def pending(bank,identifier):
    return [r for r in bank.rows(BillInvoice) if r.body.get('status')=='예약 중' and r.body.get('reservationKind')=='automatic' and (r.body.get('autoPayConsent') or {}).get('connectionId')==identifier]


def reservation_view(row):
    return {'id':row.id,'revision':row.revision,'reference':row.reference,'name':row.body['name'],'amount':row.amount,'scheduledDate':row.body['scheduledDate'],'accountId':row.body['accountId']}


def listing(bank):
    from .bill_sources import source_index
    data=registry(bank)
    return {'directory':[{'id':key,**value} for key,value in BILLERS.items()],
            'connections':[view(r)|{'pendingAutomatic':len(pending(bank,r['id']))} for r in data['items']],
            'registryRevision':data['revision'],'clockDate':clock_date(bank).isoformat(),'notice':NOTICE,'sources':source_index(bank)}


def snapshot(item):return {k:item[k] for k in ('alias','accountId','automatic','monthlyLimit','status')}


def route(bank,path,data):
    if path=='bill-connections':return listing(bank)
    store=registry(bank);today=clock_date(bank).isoformat()
    if path=='bill-connection-open-preview':
        require(data['registryRevision']==store['revision'],'기관 연결 이력이 바뀌었습니다. 다시 확인해 주세요.',409)
        number=data['customerNumber'].upper()
        previous=next((r for r in store['items'] if r['billerId']==data['billerId'] and r['customerNumber']==number),None)
        require(not previous or previous['status']=='해지','이미 연결한 기관·고객번호입니다.',409)
        require(sum(r['status']=='연결 중' for r in store['items'])<12,'가상 납부 기관은 12개까지 연결할 수 있습니다.',409)
        require(previous or len(store['items'])<24,'시연 기관 연결 보관 한도에 도달했습니다.',409)
        item={'id':previous['id'] if previous else uid(),'billerId':data['billerId'],'customerNumber':number,
              'alias':data['alias'] or BILLERS[data['billerId']]['name'],'accountId':data['accountId'],'automatic':data['automatic'],'monthlyLimit':data['monthlyLimit'],'status':'연결 중'}
        old=view(previous) if previous else None;revision=previous['revision'] if previous else 0;cancel=[]
    else:
        previous=find(bank,data['id']);require(previous['revision']==data['revision'],'납부 기관 연결이 바뀌었습니다. 다시 확인해 주세요.',409)
        old=view(previous);revision=previous['revision']
        if path=='bill-connection-update-preview':
            item={**previous,**{k:data[k] for k in ('alias','accountId','automatic','monthlyLimit')}}
            item['alias']=item['alias'] or BILLERS[item['billerId']]['name']
            require(snapshot(item)!=snapshot(previous),'변경할 기관 연결 조건이 없습니다.')
        else:item={**previous,'status':'해지','automatic':False}
        cancel=[reservation_view(r) for r in pending(bank,previous['id'])] if not item['automatic'] else []
    account=account_view(bank,item['accountId'])
    require(not previous or len(previous.get('history',[]))<50,'기관별 연결 변경 이력 한도에 도달했습니다.',409)
    return bank.preview(path,{'connection':view(item),'internal':item,'previous':old,'previousRevision':revision,'registryRevision':store['revision'],
        'sourceAccount':account,'cancelReservations':cancel,'reason':data['reason'],'clockDate':today,'notice':NOTICE,
        'reservationNotice':'자동 납부를 끄거나 기관을 해지하면 아래 미실행 자동 예약을 취소합니다. 별도 수동 승인 예약은 유지합니다. 계좌/한도만 바꾸면 기존 자동 예약은 당시 조건을 유지합니다.'})


def confirm(bank,path,data):
    store=registry(bank)
    require(store['revision']==data['registryRevision'] and data['clockDate']==clock_date(bank).isoformat(),'기관 연결 이력이나 모의 날짜가 바뀌었습니다. 다시 확인해 주세요.',409)
    item=data['internal'];previous=next((r for r in store['items'] if r['id']==item['id']),None)
    require((previous['revision'] if previous else 0)==data['previousRevision'],'기관 연결 조건이 바뀌었습니다.',409)
    account_owned(bank,item['accountId'])
    current=[reservation_view(r) for r in pending(bank,item['id'])] if not item['automatic'] else []
    require(sorted((r['id'],r['revision']) for r in current)==sorted((r['id'],r['revision']) for r in data['cancelReservations']),
            '자동 예약 상태가 바뀌었습니다. 취소할 대상을 다시 확인해 주세요.',409)
    require(not previous or len(previous.get('history',[]))<50,'기관별 연결 변경 이력 한도에 도달했습니다.',409)
    if not previous or previous['status']=='해지':require(sum(r['status']=='연결 중' for r in store['items'])<12,'연결 가능한 기관 한도에 도달했습니다.',409)
    canceled=[]
    for r in pending(bank,item['id']) if not item['automatic'] else []:
        body=r.body
        r.body={**body,'status':'미납','scheduledDate':None,'reservationKind':None,
                'attempts':[*body.get('attempts',[]),{'date':data['clockDate'],'status':'자동 납부 동의 철회로 예약 취소','accountId':body['accountId'],'scheduledDate':body['scheduledDate'],'autoPayConsent':body.get('autoPayConsent'),'by':bank.user.id}]}
        r.revision+=1;canceled.append(r.id)
    action='연결' if not previous else '재연결' if previous['status']=='해지' else '해지' if item['status']=='해지' else '변경'
    event={'action':action,'at':stamp(),'by':bank.user.id,'reason':data['reason'],'before':snapshot(previous) if previous else None,'after':snapshot(item),
           'beforeAccount':account_view(bank,previous['accountId'],allow_closed=True) if previous else None,'afterAccount':account_view(bank,item['accountId']),'cancelledBillIds':canceled}
    item={**item,'revision':data['previousRevision']+1,'createdAt':previous['createdAt'] if previous else stamp(),
          'history':[*(previous.get('history',[]) if previous else []),event]}
    save(bank,{'revision':store['revision']+1,'items':[*[r for r in store['items'] if r['id']!=item['id']],item]});touch(bank)
    bank.notify(bank.owner,item['alias']+' 가상 납부 기관 '+action+' · 아직 출금하지 않았습니다.')
    return {'connection':view(item),'cancelledBillIds':canceled,'notice':NOTICE}
