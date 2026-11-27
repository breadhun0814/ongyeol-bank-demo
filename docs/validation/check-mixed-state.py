from pathlib import Path
from datetime import date, timedelta, datetime, timezone
import json
import argparse
import random
import sys
sys.dont_write_bytecode=True
import tempfile

parser=argparse.ArgumentParser(description="Seeded mixed-state checks on a new temporary synthetic bank database; never uses the user runtime DB.")
parser.add_argument("--project",default=str(Path(__file__).resolve().parents[2]))
parser.add_argument("--output")
args=parser.parse_args()
source=Path(args.project).resolve()
assert (source/"backend/app.py").is_file(),"은행 프로젝트 경로를 지정해 주세요."
output=Path(args.output).resolve() if args.output else source/"test-results/check-mixed-state-results.json"
if output.exists():raise RuntimeError("기존 결과를 덮어쓰지 않습니다. 새 --output 경로를 지정해 주세요.")
output.parent.mkdir(parents=True,exist_ok=True)
fingerprint_path=source/"MANIFEST.json" if (source/"MANIFEST.json").is_file() else source/"test-results/check-all-results.json"
sys.path.insert(0,str(source))
from fastapi.testclient import TestClient
from backend.app import create_app
from backend.ai.provider import AIConfig

rng=random.Random(20261124)
report={"type":"seeded-mixed-state-regression","seed":20261124,"startedAt":datetime.now(timezone.utc).isoformat(),
        "sourceFingerprint":json.loads(fingerprint_path.read_text(encoding="utf-8"))["sourceFingerprint"],
        "modelsUsed":False,"bytecodeDisabled":sys.dont_write_bytecode,"identifierGeneration":"Runtime UUIDs; seed fixes choices, not identifiers or exact final balances.","attempts":0,"confirmations":0,"rejected":0,"duplicateConfirmationsChecked":0,"cashInvariantChecks":0,"assetInvariantChecks":0,"projectionMatches":0,"operations":[]}
def save():output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
with tempfile.TemporaryDirectory(prefix="ongyeol-mixed-state-")as folder:
    temp=Path(folder)
    with TestClient(create_app(str(temp/"bank.sqlite"),ai_config=AIConfig(mode="off"),ai_cache_dir=temp/"ai", local_demo=True), base_url="http://127.0.0.1", client=("127.0.0.1", 50000))as client:
        def api(token,path,data=None,allow_reject=False):
            response=client.post("/api/"+path,json=data or {},headers={"Authorization":"Bearer "+token})
            if allow_reject and response.status_code in {400,409}:
                report["rejected"]+=1
                return None
            assert response.status_code==200,(path,response.status_code,response.text)
            return response.json()
        def login(role,user):
            response=client.post("/api/login",json={"role":role,"username":user,"password":"demo-bank"})
            assert response.status_code==200,response.text
            return response.json()["token"]
        tokens=[login("personal","personal-1"),login("personal","personal-2")]
        admin=login("admin","admin-1")
        for token in tokens:
            api(token,"alert-create",{"name":"합성 잔액 기준","kind":"balance-below","threshold":1000000})
            api(token,"alert-create",{"name":"합성 큰 출금","kind":"large-outgoing","threshold":150000})
        pending=[]
        def confirm(token,path,identifier):
            result=api(token,path,{"id":identifier},True)
            if result is not None:
                report["confirmations"]+=1
                if rng.random()<0.4:
                    assert api(token,path,{"id":identifier})==result
                    report["duplicateConfirmationsChecked"]+=1
            return result
        def mutate(token,preview_path,values):
            preview=api(token,preview_path,values,True)
            if preview is None:return
            operation=preview_path.replace("-preview","-confirm")
            if rng.random()<0.25:
                pending.append((token,operation,preview["id"]))
            else:confirm(token,operation,preview["id"])
        def invariants(token,index):
            state=api(token,"state")
            ledger=api(token,"ledger-search")
            assert state["balance"]==3850000-ledger["debitTotal"]+ledger["creditTotal"],("cash",index,state["balance"],ledger)
            report["cashInvariantChecks"]+=1
            transfers=api(token,"ledger-search",{"kind":"transfer"})
            cards=api(token,"ledger-search",{"kind":"card"})
            interest=sum(row["payout"]["interest"] for row in state["savings"]["deposits"] if row["status"]!="운용 중")
            expected=3850000-transfers["debitTotal"]-cards["debitTotal"]+cards["creditTotal"]+interest
            assert state["savings"]["totalAssets"]==expected,("assets",index,expected,state["savings"])
            assert state["balance"]>=0 and all(row["amount"]>0 for row in ledger["transactions"])
            report["assetInvariantChecks"]+=1
            assert all(row["recipient"].startswith("합성 고객 "+str(index+1)) for row in state["transfers"])
        kinds=["transfer","card-payment","card-cancel","savings-open","savings-close","schedule","recurring","clock","annotation","card-lock","limit","preferences","pending"]
        try:
            for step in range(240):
                owner=rng.randrange(2);token=tokens[owner];kind=rng.choice(kinds);state=api(token,"state")
                report["attempts"]+=1;report["operations"].append({"step":step,"owner":owner+1,"kind":kind})
                if kind=="transfer":mutate(token,"transfer-preview",{"recipient":f"합성 고객 {owner+1} 즉시","amount":rng.randint(1,250000)})
                elif kind=="card-payment":mutate(token,"card-payment-preview",{"merchant":f"합성 상점 {owner+1}","amount":rng.randint(1,150000),"category":rng.choice(["food","transport","shopping","living","other"])})
                elif kind=="card-cancel":
                    options=[row for row in state["card"]["payments"] if row["status"]=="승인 완료"]
                    if options:mutate(token,"card-cancel-preview",{"id":rng.choice(options)["id"]})
                elif kind=="savings-open":mutate(token,"savings-open-preview",{"productId":rng.choice(["DEMO-FIXED-6","DEMO-FIXED-12"]),"amount":rng.randint(10000,300000)})
                elif kind=="savings-close":
                    options=[row for row in state["savings"]["deposits"] if row["status"]=="운용 중"]
                    if options:mutate(token,"savings-close-preview",{"id":rng.choice(options)["id"]})
                elif kind=="schedule":mutate(token,"schedule-preview",{"recipient":f"합성 고객 {owner+1} 예약","amount":rng.choice([1000,50000,5000000]),"days":rng.randint(1,10)})
                elif kind=="recurring":mutate(token,"recurring-preview",{"recipient":f"합성 고객 {owner+1} 반복","amount":rng.randint(1,50000),"unit":rng.choice(["day","week","month"]),"interval":rng.randint(1,3),"firstDate":(date.fromisoformat(state["clockDate"])+timedelta(days=rng.randint(1,10))).isoformat(),"remainingRuns":rng.randint(1,5)})
                elif kind=="clock":
                    horizon=rng.choice([7,30,90]);predictions=[api(t,"financial-summary",{"horizon":horizon})["projection"]["projectedBalance"] for t in tokens]
                    api(admin,"clock",{"days":horizon})
                    for t,expected in zip(tokens,predictions):
                        assert api(t,"state")["balance"]==expected,("projection",step,horizon,expected)
                        report["projectionMatches"]+=1
                elif kind=="annotation" and state["ledger"]["transactions"]:
                    entry=rng.choice(state["ledger"]["transactions"])
                    api(token,"transaction-annotate",{"id":entry["id"],"revision":entry["annotationRevision"],"alias":f"합성 표시 {step}","category":rng.choice(["food","living","other"]) if entry["kind"]=="card" else None})
                elif kind=="card-lock":mutate(token,"card-preview",{})
                elif kind=="limit":mutate(token,"card-limit-preview",{"dailyLimit":rng.choice([10000,100000,1000000])})
                elif kind=="preferences":api(token,"preferences-update",{"accountAlias":"합성 표시 계좌","notifications":rng.choice([True,False])})
                elif kind=="pending" and pending:
                    t,operation,identifier=pending.pop(rng.randrange(len(pending)));confirm(t,operation,identifier)
                for index,t in enumerate(tokens):invariants(t,index)
                if (step+1)%40==0:save();print("PASS mixed operations",step+1,flush=True)
            for t,operation,identifier in pending:confirm(t,operation,identifier)
            for index,t in enumerate(tokens):invariants(t,index)
            report["finalBalances"]=[api(t,"state")["balance"] for t in tokens]
            report["passed"]=True
        except BaseException as error:
            report["passed"]=False;report["failure"]=str(error);save();raise
report["finishedAt"]=datetime.now(timezone.utc).isoformat();save()
print(json.dumps({key:value for key,value in report.items() if key!="operations"},ensure_ascii=False,indent=2))
