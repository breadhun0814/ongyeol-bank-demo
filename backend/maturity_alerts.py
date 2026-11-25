"""Once-per-contract app reminders driven only by the demo calendar."""
from datetime import date, timedelta
from sqlalchemy import select

from .domain import require, stamp, uid
from .models import AccountPreference, MaturityReminder, TermDeposit
from .preferences import view as preferences
from .recurring import clock_date


def settings(bank, owner=None):
    return {'enabled':True,'leadDays':[7,1],**preferences(bank,owner).get('maturityReminders',{})}


def evaluate(bank, target=None, owner=None):
    target = target or clock_date(bank)
    rows = list(bank.s.scalars(select(TermDeposit).where(TermDeposit.owner==owner))) if owner else list(bank.s.scalars(select(TermDeposit)))
    existing = {(r.deposit_id,r.lead_days) for r in bank.s.scalars(select(MaturityReminder))}
    for row in rows:
        if row.body['status']!='운용 중': continue
        config=settings(bank,row.owner)
        if not config['enabled']: continue
        maturity=date.fromisoformat(row.body['maturityDate'])
        for lead in sorted(config['leadDays'],reverse=True):
            alert_date=maturity-timedelta(days=lead)
            if (row.id,lead) in existing or alert_date>target or alert_date<date.fromisoformat(row.body['openedDate']): continue
            body={'name':row.body['contract']['name'],'maturityDate':maturity.isoformat(),'alertDate':alert_date.isoformat(),
                  'leadDays':lead,'at':stamp(),'suppressed':not preferences(bank,row.owner)['notifications'],
                  'notice':'모의 날짜 기준 · 앱 알림 · 자동 재예치하지 않음'}
            bank.s.add(MaturityReminder(id=uid(),owner=row.owner,deposit_id=row.id,lead_days=lead,body=body))
            existing.add((row.id,lead))
            bank.notify(row.owner,body['name']+' 만기 '+str(lead)+'일 전 · '+body['maturityDate']+' · 모의 날짜 기준')


def listing(bank):
    today=clock_date(bank)
    upcoming=[{'id':r.id,'name':r.body['contract']['name'],'nickname':r.body.get('nickname',''),
               'maturityDate':r.body['maturityDate'],'daysRemaining':(date.fromisoformat(r.body['maturityDate'])-today).days,
               'principal':r.principal,'estimatedInterest':r.body['estimatedInterest']} for r in bank.rows(TermDeposit) if r.body['status']=='운용 중']
    upcoming.sort(key=lambda r:(r['maturityDate'],r['id']))
    events=[{'id':r.id,'depositId':r.deposit_id,**r.body} for r in bank.rows(MaturityReminder)]
    events.sort(key=lambda r:(r['alertDate'],r['id']),reverse=True)
    return {'settings':settings(bank),'appNotificationsEnabled':preferences(bank)['notifications'],'upcoming':upcoming,
            'events':events,'clockDate':today.isoformat(),'notice':'모의 날짜를 진행할 때 앱 알림을 생성합니다. 브라우저를 닫은 동안의 실제 시계 예약·문자·푸시는 아닙니다. 날짜를 크게 진행하면 그 사이 도달한 알림도 한 번씩 기록합니다.'}


def route(bank,path,data):
    if path=='maturity-list': return listing(bank)
    require(len(set(data['leadDays']))==len(data['leadDays']), "알림 시점을 중복 선택할 수 없습니다.")
    row=bank.s.get(AccountPreference,bank.owner)
    body={**preferences(bank),'maturityReminders':{'enabled':data['enabled'],'leadDays':sorted(data['leadDays'],reverse=True)}}
    if row: row.body=body
    else: bank.s.add(AccountPreference(owner=bank.owner,body=body))
    bank.s.flush()
    evaluate(bank,owner=bank.owner)
    return listing(bank)
