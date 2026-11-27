"""Deterministic synthetic compositions: projection versus actual plus asset conservation."""
import argparse, json, os, random, subprocess, sys, tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

parser=argparse.ArgumentParser();parser.add_argument('--root',required=True);parser.add_argument('--output',required=True)
args=parser.parse_args();root=Path(args.root).resolve();output=Path(args.output).resolve();assert not output.exists()
sys.path[:0]=[str(root),str(root/'tests')];os.environ['BANK_AI_MODE']='off'
from fastapi.testclient import TestClient
from backend.app import create_app
from backend.ai.provider import AIConfig
from backend.db import transaction
from backend.models import Meta
from test_api import login,ok,post
from test_checking import MAIN,approve,opened,move
from test_recurring import register

def fingerprint():
    return json.loads(subprocess.check_output(['node','-e',"console.log(JSON.stringify(require('./scripts/source-fingerprint.cjs').fingerprint(process.cwd())))"],cwd=root,text=True))
report={'passed':False,'startedAt':datetime.now(timezone.utc).isoformat(),'sourceFingerprint':fingerprint(),
        'scope':'same Windows PC; newly installed isolated Python dependencies; deterministic synthetic development compositions, not independent financial/model evaluation or production load',
        'seed':20261127,'scenarios':[]}
def save(): output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
save()
rng=random.Random(report['seed'])
try:
    for index in range(16):
        with tempfile.TemporaryDirectory(prefix='ongyeol-composed-') as folder:
            app=create_app(str(Path(folder)/'bank.sqlite'),ai_config=AIConfig(mode='off'),ai_cache_dir=Path(folder)/'cache', local_demo=True)
            with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
                anchor=['2027-01-30','2028-01-30','2026-12-30','2027-02-27'][index%4]
                with transaction(app.state.engine) as s:
                    clock=s.get(Meta,'clock');clock.body={**clock.body,'baseDate':anchor,'day':0}
                t,a,other=login(client),login(client,'admin'),login(client,'personal','personal-2')
                base=date.fromisoformat(anchor);first=(base+timedelta(days=1)).isoformat()
                sources=[MAIN,opened(client,t,'합성 생활비')['id'],opened(client,t,'합성 저축비')['id']]
                for source in sources[1:]:
                    amount=rng.choice([0,5000,10000,30000,50000,70000])
                    if amount:move(client,t,source,amount)
                goals=[]
                for number in range(3):
                    g=approve(client,t,'goal-open',{'name':f'합성 목표 {number}','target':rng.choice([5001,15000,25000,40000]),'targetDate':(base+timedelta(days=300)).isoformat()})
                    approve(client,t,'goal-auto',{'id':g['id'],'revision':0,'accountId':rng.choice(sources),'amount':rng.choice([5000,10000,17000]),'firstDate':first,'remainingRuns':3,'reason':'다중 계좌·일정 합성 검토'})
                    goals.append(g['id'])
                for number in range(3):
                    approve(client,t,'schedule',{'recipient':f'합성 단건 {number}','amount':rng.choice([1000,7000,20000]),'days':rng.choice([1,2]),'sourceAccountId':rng.choice(sources)})
                for number in range(2):
                    register(client,t,recipient=f'합성 반복 {number}',amount=rng.choice([3000,9000,25000]),unit='month',remainingRuns=3,sourceAccountId=rng.choice(sources))
                approve(client,t,'bill-import',{})
                for bill in ok(client,t,'bill-list')['bills'][:2]:
                    approve(client,t,'bill-pay',{'id':bill['id'],'accountId':rng.choice(sources),'scheduledDate':first})
                approve(client,t,'savings-open',{'productId':'DEMO-FIXED-1','amount':10000,'sourceAccountId':MAIN})
                approve(client,t,'savings-open',{'productId':'DEMO-MONTHLY-3-COMPLETE','amount':10000,'sourceAccountId':MAIN})
                forecast=ok(client,t,'financial-summary',{'horizon':90})['projection']
                calendar=ok(client,t,'financial-calendar');last_month=calendar['availableMonths'][-1]
                calendar=ok(client,t,'financial-calendar',{'month':last_month})
                first_days=(date.fromisoformat(calendar['endDate'])-base).days
                assert 0<first_days<=90
                ok(client,a,'clock',{'days':first_days})
                midway=ok(client,t,'state')
                assert midway['checking']['totalBalance']==calendar['projectedCheckingTotal']
                assert midway['portfolio']['goalHeld']==calendar['projectedGoalHeldTotal']
                if first_days<90:ok(client,a,'clock',{'days':90-first_days})
                final=ok(client,t,'state')
                actual={r['id']:r['balance'] for r in final['checking']['accounts']}
                assert actual=={r['id']:r['projectedBalance'] for r in forecast['accountProjections']}
                assert final['portfolio']['goalHeld']==forecast['projectedGoalHeldTotal']
                transferred=sum(r['amount'] for r in final['transfers'])
                bills_paid=sum(r['amount'] for r in ok(client,t,'bill-list')['bills'] if r['status']=='납부 완료')
                interest=sum(r.get('payout',{}).get('interest',0) for r in final['savings']['deposits'])
                assert final['portfolio']['totalAssets']==3850000-transferred-bills_paid+interest
                successful=failed=0
                for identifier in goals:
                    d=ok(client,t,'goal-detail',{'id':identifier})
                    assert 0<=d['goal']['balance']<=d['goal']['target']
                    assert sum(r['amount'] for r in d['history'])==d['goal']['balance']
                    assert len({(r['configId'],r['occurrence']) for r in d['history']})==len(d['history'])
                    successful+=len(d['history'])
                    failed+=sum(r['kind']=='실행' and r['entryId'] is None for r in d['automaticHistory']['items'])
                isolated=ok(client,other,'state');assert isolated['portfolio']['totalAssets']==3850000 and not isolated['goals']['goals']
                report['scenarios'].append({'index':index,'baseDate':anchor,'forecastAndMonthlyCalendarMatchActual':True,'assetsConserved':True,'otherCustomerUnchanged':True,'goalSuccessfulRuns':successful,'goalFailedRuns':failed,'totalAssets':final['portfolio']['totalAssets']})
                save()
                print(f'PASS composed {index+1}/16',flush=True)
    report['finishedSourceFingerprint']=fingerprint();assert report['finishedSourceFingerprint']==report['sourceFingerprint']
    report['passed']=True
except BaseException as e:
    report['error']=repr(e);raise
finally:
    report['finishedAt']=datetime.now(timezone.utc).isoformat();save()
