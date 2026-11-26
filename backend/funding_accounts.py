"""Customer-approved defaults for future work; existing contracts remain pinned."""
from .checking import PRIMARY, view as account_view, owned as account_owned, touch
from .domain import require, stamp
from .models import AccountPreference
from .preferences import view as preferences

SERVICES={'card':'카드 결제','savings':'새 예적금 가입','schedule':'새 1회 예약 이체','recurring':'새 반복 이체'}
NOTICE='연결 변경만으로 돈을 옮기지 않습니다. 카드 결제는 다음 결제부터, 나머지는 새로 등록하는 업무부터 적용합니다. 기존 예적금의 납입/지급·기존 예약/반복 이체·과거 카드 취소 환급은 승인 당시 계좌를 유지합니다.'


def defaults(bank,owner=None):
    saved=preferences(bank,owner).get('paymentAccounts',{})
    return {service:saved.get(service) or PRIMARY for service in SERVICES}


def source_id(bank,service,owner=None):
    return defaults(bank,owner)[service]


def settings(bank):
    pref=preferences(bank)
    return {'services':[{'service':key,'label':label,'account':account_view(bank,source_id(bank,key))} for key,label in SERVICES.items()],
            'revision':pref.get('paymentAccountsRevision',0),'changes':list(reversed(pref.get('paymentAccountChanges',[]))),'notice':NOTICE}


def route(bank,path,data):
    if path=='funding-settings':return settings(bank)
    pref=preferences(bank)
    require(pref.get('paymentAccountsRevision',0)==data['revision'],'다른 화면에서 출금 계좌 연결이 바뀌었습니다. 다시 확인해 주세요.',409)
    require(len(pref.get('paymentAccountChanges',[]))<200,'시연 출금 계좌 연결 이력 한도에 도달했습니다.',409)
    previous=source_id(bank,data['service'])
    require(previous!=data['accountId'],'이미 연결한 출금 계좌입니다.',409)
    return bank.preview(path,{**data,'previousAccount':account_view(bank,previous),'sourceAccount':account_view(bank,data['accountId']),
                              'serviceLabel':SERVICES[data['service']],'accountVersion':bank.account().version,'notice':NOTICE})


def confirm(bank,data):
    pref=preferences(bank)
    require(pref.get('paymentAccountsRevision',0)==data['revision'] and bank.account().version==data['accountVersion'],
            '출금 계좌 연결이나 원장 상태가 바뀌었습니다. 다시 확인해 주세요.',409)
    account_owned(bank,data['accountId'])
    require(source_id(bank,data['service'])==data['previousAccount']['id'],'기존 연결이 바뀌었습니다. 다시 확인해 주세요.',409)
    changes=pref.get('paymentAccountChanges',[])
    require(len(changes)<200,'시연 출금 계좌 연결 이력 한도에 도달했습니다.',409)
    event={'service':data['service'],'serviceLabel':SERVICES[data['service']],'before':data['previousAccount'],'after':account_view(bank,data['accountId']),
           'reason':data['reason'],'at':stamp(),'by':bank.user.id,'revision':data['revision']+1}
    body={**pref,'paymentAccounts':{**defaults(bank),data['service']:data['accountId']},'paymentAccountsRevision':data['revision']+1,
          'paymentAccountChanges':[*changes,event]}
    row=bank.s.get(AccountPreference,bank.owner)
    if row:row.body=body
    else:bank.s.add(AccountPreference(owner=bank.owner,body=body))
    touch(bank)
    bank.notify(bank.owner,SERVICES[data['service']]+' 출금 계좌 연결 변경 · '+event['after']['name'])
    return {'changed':True,**event,'notice':NOTICE}
