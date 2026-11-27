"""Goal pockets hold real demo money, separate from spendable checking balances."""
from datetime import date

from .checking import cash_entry, owned as account_owned, same_state, touch, view as account_view
from .domain import require, stamp, uid, won
from .models import CashEntry, SavingsGoal, GoalAutoPlan
from .goal_automatic import view as automatic_view, suspend
from .recurring import clock_date

NOTICE = "목표저축은 이자 없는 가상 보관함입니다. 모은 금액은 입출금 잔액에서 분리하며, 다시 꺼내면 선택한 계좌로 돌아옵니다. 월 권장액은 안내입니다. 매달 자동모으기는 별도로 조건을 확인하고 승인한 경우에만 실행합니다."


def owned(bank, identifier, allow_closed=False):
    row = bank.s.get(SavingsGoal, identifier)
    require(row and row.owner == bank.owner, "이 고객의 목표저축을 찾을 수 없습니다.", 404)
    require(allow_closed or row.body["status"] != "종료", "종료한 목표저축입니다.", 409)
    return row


def view(bank, row):
    today, end = clock_date(bank), date.fromisoformat(row.body["targetDate"])
    months = max(1, (end.year-today.year)*12 + end.month-today.month + (end.day > today.day))
    remaining = max(0, row.target-row.balance)
    return {"id":row.id, "target":row.target, "balance":row.balance, "revision":row.revision, **row.body,
            "remaining":remaining, "progressPercent":min(100,row.balance*100//row.target),
            "daysRemaining":(end-today).days, "overdue":today>end and remaining>0,
            "suggestedMonthly":(remaining+months-1)//months, "interestBps":0, "automatic":automatic_view(bank.s.get(GoalAutoPlan,row.id))}


def listing(bank):
    rows = [view(bank, row) for row in bank.rows(SavingsGoal)]
    rows.sort(key=lambda r:(r['status']=='종료', r['targetDate'], r['id']))
    return {"goals":rows, "heldTotal":sum(r['balance'] for r in rows), "clockDate":clock_date(bank).isoformat(), "notice":NOTICE}


def validate(bank, data, excluding=None):
    try: end = date.fromisoformat(data['targetDate'])
    except ValueError: require(False, "실제 존재하는 목표일을 선택해 주세요.")
    require(1 <= (end-clock_date(bank)).days <= 3650, "목표일은 모의 날짜 다음 날부터 10년 이내로 정해 주세요.")
    require(not any(r.body['status'] != '종료' and r.body['name'] == data['name'] and r.id != excluding for r in bank.rows(SavingsGoal)), "같은 이름의 진행 중인 목표가 있습니다.", 409)


def route(bank, path, data):
    if path == 'goal-list': return listing(bank)
    if path == 'goal-open-preview':
        validate(bank,data)
        require(sum(r.body['status']!='종료' for r in bank.rows(SavingsGoal)) < 10, "진행 중인 목표는 10개까지입니다.", 409)
        payload = {**data, 'initialBalance':0, 'clockDate':clock_date(bank).isoformat()}
    else:
        row = owned(bank,data['id'], allow_closed=path=='goal-detail')
        if path == 'goal-detail':
            from .goal_automatic import route as auto_route
            return {'automaticHistory':auto_route(bank,'goal-auto-history',{'id':row.id,'beforeSequence':None}), 'goal':view(bank,row), 'history':[{'id':r.id,'amount':r.amount,**r.body} for r in sorted(bank.rows(CashEntry),key=lambda r:(r.body['at'],r.id),reverse=True) if r.body.get('goalId')==row.id], 'notice':NOTICE}
        if path == 'goal-update':
            require(row.revision==data['revision'], "목표가 변경됐습니다. 다시 확인해 주세요.", 409)
            validate(bank,data,row.id)
            require(data['target'] >= row.balance, "모은 금액보다 작은 목표액은 설정할 수 없습니다.")
            before = {k:row.body[k] for k in ('name','targetDate')} | {'target':row.target}
            if before['target'] != data['target'] or before['targetDate'] != data['targetDate']:
                suspend(bank,row,'목표 금액 또는 목표일 변경 · 다시 승인해 주세요.')
            row.target = data['target']
            row.body = {**row.body, **{k:data[k] for k in ('name','targetDate')}, 'status':'달성' if row.balance>=row.target else '진행 중',
                        'changes':[*row.body.get('changes',[]), {'at':stamp(),'before':before,'after':{k:data[k] for k in ('name','target','targetDate')}}][-30:]}
            row.revision += 1
            touch(bank)
            return view(bank,row)
        payload = {'goal':view(bank,row), 'goalRevision':row.revision}
        if path == 'goal-close-preview':
            require(not (plan:=bank.s.get(GoalAutoPlan,row.id)) or plan.body['status']!='진행 중', '매달 자동모으기를 중지한 뒤 목표를 종료해 주세요.',409)
            require(row.balance==0, "모은 돈을 계좌로 꺼낸 뒤 목표를 종료해 주세요.", 409)
        else:
            account = account_owned(bank,data['accountId'])
            if data['direction']=='deposit':
                require(account.balance>=data['amount'], "출금 계좌의 잔액이 부족합니다.",409)
                require(row.balance+data['amount']<=row.target, "목표까지 남은 금액 이하로 모아 주세요.",409)
            else: require(row.balance>=data['amount'], "목표저축에 모은 금액이 부족합니다.",409)
            payload.update(**{k:v for k,v in data.items() if k!='id'}, sourceAccount=account_view(bank,data['accountId']),
                           goalBalanceAfter=row.balance+(data['amount'] if data['direction']=='deposit' else -data['amount']),
                           accountBalanceAfter=account.balance+(-data['amount'] if data['direction']=='deposit' else data['amount']))
    return bank.preview(path,{**payload,'accountVersion':bank.account().version,'notice':NOTICE})


def confirm(bank, path, data):
    same_state(bank,data)
    if path=='goal-open-confirm':
        validate(bank,data)
        require(sum(r.body['status']!='종료' for r in bank.rows(SavingsGoal)) < 10, "진행 중인 목표 수를 확인해 주세요.",409)
        row = SavingsGoal(id=uid(),owner=bank.owner,balance=0,target=data['target'],revision=1,
                          body={'name':data['name'],'targetDate':data['targetDate'],'status':'진행 중','createdAt':stamp(),'changes':[]})
        bank.s.add(row)
        touch(bank)
        return view(bank,row)
    row = owned(bank,data['goal']['id'])
    require(row.revision==data['goalRevision'], "목표저축 상태가 바뀌었습니다. 다시 확인해 주세요.",409)
    if path=='goal-close-confirm':
        require(not (plan:=bank.s.get(GoalAutoPlan,row.id)) or plan.body['status']!='진행 중', '매달 자동모으기를 중지한 뒤 목표를 종료해 주세요.',409)
        require(row.balance==0, "목표저축 잔액을 먼저 꺼내 주세요.",409)
        row.body={**row.body,'status':'종료','closedAt':stamp()}
        row.revision+=1
        touch(bank)
        return view(bank,row)
    account = account_owned(bank,data['accountId'])
    deposit = data['direction']=='deposit'
    require((account.balance>=data['amount'] and row.balance+data['amount']<=row.target) if deposit else row.balance>=data['amount'], "계좌 잔액과 목표저축 금액을 다시 확인해 주세요.",409)
    before = row.balance
    account.balance += -data['amount'] if deposit else data['amount']
    row.balance += data['amount'] if deposit else -data['amount']
    touch(bank,account)
    row.revision+=1
    achieved = row.balance>=row.target
    first = achieved and not row.body.get('achievedAt')
    row.body={**row.body,'status':'달성' if achieved else '진행 중',**({'achievedAt':stamp()} if first else {})}
    entry=cash_entry(bank,data['accountId'],data['amount'],'debit' if deposit else 'credit','goal',
                     row.body['name']+(' · 모으기' if deposit else ' · 꺼내기'),uid(),goalId=row.id,
                     goalBefore=before,goalAfter=row.balance,accountSnapshot=data['sourceAccount'])
    if achieved: suspend(bank,row,'목표 금액을 모두 모았습니다.','목표 달성 종료')
    if first: bank.notify(bank.owner,row.body['name']+' 목표저축 달성 · '+won(row.target))
    return {'goal':view(bank,row),'account':account_view(bank,data['accountId']),'entryId':entry.id,'amount':data['amount'],'direction':data['direction']}
