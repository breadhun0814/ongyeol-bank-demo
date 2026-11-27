"""Owner/account-scoped in-app alerts for committed synthetic balance changes."""
from sqlalchemy import select
from .domain import require,stamp,uid,won
from .models import NotificationEvent,NotificationRule
from .checking import PRIMARY,owned as account_owned,view as account_view,touch


def target(body):return body.get('accountId') or PRIMARY


def view(row):return {'id':row.id,'revision':row.revision,**row.body,'accountId':target(row.body)}


def state(bank):
    rules=[row for row in bank.rows(NotificationRule) if not row.body.get('deleted')]
    events=list(bank.s.scalars(select(NotificationEvent).where(NotificationEvent.owner==bank.owner).order_by(NotificationEvent.sequence.desc()).limit(51)))
    return {'rules':[view(row)|{'account':account_view(bank,target(row.body),allow_closed=True)} for row in rules],
            'events':[{'sequence':row.sequence,'ruleId':row.rule_id,**row.body,'accountId':target(row.body)} for row in events[:50]],'olderEventsOmitted':len(events)>50}


def config(bank,data,previous=None):
    identifier=data.get('accountId') or target(previous or {})
    account_owned(bank,identifier)
    return {key:data[key] for key in ('name','kind','threshold','sourceKind','enabled')}|{'accountId':identifier}


def snapshot(body):return {key:body[key] for key in ('name','kind','threshold','sourceKind','enabled')}|{'accountId':target(body)}


def route(bank,path,data):
    if path=='alert-list':return state(bank)
    if path=='alert-create':
        require(sum(not row.body.get('deleted') for row in bank.rows(NotificationRule))<10,'맞춤 알림은 10개까지 저장할 수 있습니다.')
        row=NotificationRule(id=uid(),owner=bank.owner,revision=1,body={**config(bank,data),'createdAt':stamp(),'changes':[]});bank.s.add(row);touch(bank)
        return view(row)
    row=bank.s.get(NotificationRule,data['id']);require(row and row.owner==bank.owner and not row.body.get('deleted'),'이 고객의 맞춤 알림을 찾을 수 없습니다.',404)
    require(row.revision==data['revision'],'다른 화면에서 알림을 변경했습니다. 다시 조회해 주세요.',409)
    before=snapshot(row.body)
    after=config(bank,data,row.body) if path=='alert-update' else {'deleted':True,'enabled':False}
    row.body={**row.body,**after,'changes':[*row.body.get('changes',[]),{'at':stamp(),'before':before,'after':after}][-30:]};row.revision+=1;touch(bank)
    return view(row)


def pending_for_close(bank,identifier):
    return [row for row in bank.rows(NotificationRule) if row.body['enabled'] and not row.body.get('deleted') and target(row.body)==identifier]


def disable_for_closed(bank,identifier):
    ids=[]
    for row in pending_for_close(bank,identifier):
        before=snapshot(row.body)
        row.body={**row.body,'enabled':False,'changes':[*row.body.get('changes',[]),{'at':stamp(),'action':'입출금계좌 해지로 중지','before':before,'after':{'enabled':False,'accountId':identifier}}][-30:]};row.revision+=1;ids.append(row.id)
    return ids


def evaluate(bank,owner,kind,amount,before,after,source_key,account_id=PRIMARY):
    from .preferences import view as preferences
    enabled=preferences(bank,owner)['notifications']
    for row in bank.rows(NotificationRule,owner):
        rule=row.body
        if not rule['enabled'] or rule.get('deleted') or target(rule)!=account_id:continue
        threshold = rule["threshold"]
        if rule["kind"] == "balance-below":
            hit = before >= threshold > after
            detail = "잔액이 "+won(threshold)+" 미만이 되었습니다. 현재 "+won(after)
        elif rule["kind"] == "internal-incoming":
            hit = kind == "internal-transfer" and after > before and amount >= threshold
            detail = "기준 "+won(threshold)+" 이상의 내부 이체 입금 "+won(amount)+"을 기록했습니다."
        else:
            hit = after < before and amount >= threshold and rule["sourceKind"] in {"all", kind}
            detail = "기준 "+won(threshold)+" 이상의 출금 "+won(amount)+"을 기록했습니다."
        if not hit:continue
        if bank.s.scalar(select(NotificationEvent).where(NotificationEvent.rule_id==row.id,NotificationEvent.source_key==source_key)):continue
        account=account_view(bank,account_id,owner=owner)
        text='맞춤 알림 · '+rule['name']+' · '+account['name']+' · '+detail
        bank.s.add(NotificationEvent(owner=owner,rule_id=row.id,source_key=source_key,body={'at':stamp(),'name':rule['name'],'ruleRevision':row.revision,
           'kind':rule['kind'],'sourceKind':kind,'threshold':rule['threshold'],'amount':amount,'balanceBefore':before,'balanceAfter':after,
           'accountId':account_id,'account':account,'noticeCreated':enabled,'text':text}))
        if enabled:bank.notify(owner,text)
