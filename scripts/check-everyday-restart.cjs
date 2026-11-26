/* Real restarts and offline restore of a synthetic owned multi-account runtime. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const os=require('node:os');
const {createHash}=require('node:crypto');
const {spawnSync}=require('node:child_process');
const {startTestServer}=require('./test-server.cjs');
async function main(){
 assert(!process.env.BANK_URL,'This check owns its server and temporary database.');
 const root=path.resolve(__dirname,'..'),directory=fs.mkdtempSync(path.join(os.tmpdir(),'ongyeol-everyday-restart-'));
 const original=path.join(directory,'이전 원장.sqlite'),restored=path.join(directory,'복원 계좌 원장.sqlite'),archive=path.join(directory,'runtime.zip');
 const cacheRoot=path.join(root,'ai-cache'),python=process.env.BANK_PYTHON||path.join(root,'.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python');
 const hash=file=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');let server;
 function cli(args){const r=spawnSync(python,['scripts/runtime-backup.py',...args],{cwd:root,env:{...process.env,PYTHONIOENCODING:'utf-8'},encoding:'utf8',windowsHide:true});assert.equal(r.status,0,r.stdout+r.stderr);return JSON.parse(r.stdout);}
 async function post(name,data={},token){const r=await fetch(server.url+'/api/'+name,{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify(data)});const b=await r.json();assert.equal(r.status,200,JSON.stringify(b));return b;}
 async function approve(name,data,token){const p=await post(name+'-preview',data,token);const result=await post(name+'-confirm',{id:p.id},token);assert.deepEqual(await post(name+'-confirm',{id:p.id},token),result);return result;}
 try{
  server=await startTestServer({database:original});
  const personal=(await post('login',{role:'personal',password:'demo-bank'})).token,other=(await post('login',{role:'personal',username:'personal-2',password:'demo-bank'})).token,admin=(await post('login',{role:'admin',password:'demo-bank'})).token;
  const extra=await approve('checking-open',{name:'생활비 통장'},personal);
  await approve('own-move',{fromAccountId:'DEMO-CHECKING',toAccountId:extra.id,amount:300000},personal);
  await approve('bill-import',{},personal);const bills=(await post('bill-list',{},personal)).bills;
  const electric=bills.find(b=>b.name==='가상 전기요금'),telecom=bills.find(b=>b.name==='가상 통신요금');
  const receipt=await approve('bill-pay',{id:electric.id,accountId:'DEMO-CHECKING'},personal);
  const initial=(await post('state',{},personal)).clockDate,tomorrow=new Date(initial+'T12:00:00Z');tomorrow.setUTCDate(tomorrow.getUTCDate()+1);
  await approve('bill-pay',{id:telecom.id,accountId:extra.id,scheduledDate:tomorrow.toISOString().slice(0,10)},personal);
  const target=new Date(initial+'T12:00:00Z');target.setUTCDate(target.getUTCDate()+180);
  const goal=await approve('goal-open',{name:'여행 자금',target:100000,targetDate:target.toISOString().slice(0,10)},personal);
  await approve('goal-move',{id:goal.id,accountId:extra.id,amount:20000,direction:'deposit'},personal);
  const deposit=await approve('savings-open',{productId:'DEMO-FIXED-1',amount:100000},personal);
  const productRevision=await approve('product-revision',{family:'savings',productId:'DEMO-FIXED-1',registryRevision:0,
   effectiveDate:tomorrow.toISOString().slice(0,10),availableForNew:true,reason:'복원 뒤 신규 금리 예약 확인',
   savings:{annualBps:500,earlyBps:50,minimum:10000,maximum:5000000}},admin);
  const pending=await post('ai-chat',{text:'연결 계좌에서 생활비 통장으로 100원 옮겨줘',requestId:'everyday-restored-approval'},personal);assert.equal(pending.status,'awaiting');
  const before=await post('state',{},personal);assert.equal(before.portfolio.totalAssets,3805000);
  await server.close();const originalHash=hash(original);
  assert(cli(['create','--database',original,'--output',archive,'--confirm-stopped']).verified);
  assert(cli(['verify','--input',archive]).verified);
  assert(cli(['restore','--input',archive,'--database',restored]).restored);assert.equal(hash(original),originalHash);
  server=await startTestServer({database:restored});
  assert.deepEqual(await post('bill-receipt',{id:electric.id},personal),receipt);
  assert.equal((await post('goal-detail',{id:goal.id},personal)).goal.balance,20000);
  assert.equal((await post('product-detail',{productId:'DEMO-FIXED-1'},personal)).product.version,1);
  assert.equal((await post('product-admin-detail',{family:'savings',productId:'DEMO-FIXED-1'},admin)).history[0].id,productRevision.id);
  assert.equal((await post('state',{},personal)).portfolio.totalAssets,3805000);
  const done=await post('ai-resume',{workflowId:pending.id,approved:true},personal);assert.equal(done.status,'done');
  await server.close();server=await startTestServer({database:restored});
  assert.deepEqual(await post('ai-resume',{workflowId:pending.id,approved:true},personal),done);
  const maturityDays=Math.round((new Date(deposit.maturityDate)-new Date(initial))/86400000);
  await post('clock',{days:maturityDays-1},admin);
  assert.equal((await post('bill-list',{},personal)).bills.find(b=>b.id===telecom.id).status,'납부 완료');
  assert.equal((await post('state',{},personal)).portfolio.totalAssets,3750000);
  assert.equal((await post('maturity-list',{},personal)).events.length,2);
  assert.equal((await post('product-detail',{productId:'DEMO-FIXED-1'},personal)).product.annualBps,500);
  await server.close();server=await startTestServer({database:restored});
  for(let i=0;i<3;i++)await post('state',{},personal);
  assert.equal((await post('maturity-list',{},personal)).events.length,2);
  await post('clock',{days:2},admin);
  const final=await post('state',{},personal),paid=final.savings.deposits.find(d=>d.id===deposit.id);
  assert.equal(paid.contract.version,1);assert.equal(paid.contract.annualBps,230);
  assert.equal(final.portfolio.totalAssets,3750000+paid.payout.interest);
  assert.equal((await post('state',{},other)).portfolio.totalAssets,3850000);
  const ledger=await post('ledger-search',{},personal);assert.equal(ledger.transactions.filter(t=>t.kind==='bill').length,2);
  assert.equal(ledger.transactions.filter(t=>t.kind==='own').length,4);
  assert.equal(hash(original),originalHash);
  const report={passed:true,scope:'same Windows PC; synthetic owned runtime; rules tool routes; no real model inference',restarts:3,offlineUnicodeRestore:true,originalDatabaseByteHashPreserved:true,multiAccountBalancesPreserved:true,goalHeld:final.portfolio.goalHeld,billReceiptsPreserved:true,scheduledPaymentExecutedOnce:true,maturityEvents:2,restoredAIApprovalIdempotent:true,otherCustomerUnchanged:true,productRevisionPreserved:true,oldDepositContractPreserved:true,totalAssets:final.portfolio.totalAssets};
  fs.mkdirSync(path.join(root,'test-results'),{recursive:true});fs.writeFileSync(path.join(root,'test-results','everyday-restart-'+Date.now()+'.json'),JSON.stringify(report,null,2)+'\n');
  console.log('PASS: 복수 계좌·납부 확인증·예약 납부·목표 보관액·만기 알림 1회·AI 대기 승인, 실제 3회 재시작·CLI 백업/한글 새 경로 복원·원본 해시·고객 분리');
 }finally{
  await server?.close();
  for(const db of [original,restored]){const target=path.resolve(cacheRoot,createHash('sha256').update(path.resolve(db)).digest('hex').slice(0,16));assert.equal(path.dirname(target),path.resolve(cacheRoot));assert(/^[a-f0-9]{16}$/.test(path.basename(target)));fs.rmSync(target,{recursive:true,force:true,maxRetries:10,retryDelay:100});}
  assert.equal(path.dirname(path.resolve(directory)),path.resolve(os.tmpdir()));assert(path.basename(directory).startsWith('ongyeol-everyday-restart-'));fs.rmSync(directory,{recursive:true,force:true,maxRetries:10,retryDelay:100});
 }
}
main().catch(e=>{console.error(e);process.exitCode=1;});
