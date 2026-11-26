/* Owned synthetic runtime: source account plans, durable approvals and offline restore. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {createHash,randomUUID}=require('node:crypto'),{spawnSync}=require('node:child_process');
const {startTestServer}=require('./test-server.cjs');
async function main(){
 assert(!process.env.BANK_URL,'This check owns its temporary database and server.');
 const root=path.resolve(__dirname,'..'),directory=fs.mkdtempSync(path.join(os.tmpdir(),'ongyeol-account-routing-'));
 const original=path.join(directory,'이전 출금 계좌.sqlite'),restored=path.join(directory,'새 경로 복원.sqlite'),archive=path.join(directory,'백업.zip');
 const python=process.env.BANK_PYTHON||path.join(root,'.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python');let server;
 const hash=file=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');
 function cli(args){const r=spawnSync(python,['scripts/runtime-backup.py',...args],{cwd:root,env:{...process.env,PYTHONIOENCODING:'utf-8'},encoding:'utf8',windowsHide:true});assert.equal(r.status,0,r.stdout+r.stderr);return JSON.parse(r.stdout);}
 async function post(name,data={},token){const r=await fetch(server.url+'/api/'+name,{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify(data)});const b=await r.json();assert.equal(r.status,200,JSON.stringify(b));return b;}
 async function approve(name,data,token){const p=await post(name+'-preview',data,token),done=await post(name+'-confirm',{id:p.id},token);assert.deepEqual(await post(name+'-confirm',{id:p.id},token),done);return done;}
 try{
  server=await startTestServer({database:original});
  const token=(await post('login',{role:'personal',password:'demo-bank'})).token,other=(await post('login',{role:'personal',username:'personal-2',password:'demo-bank'})).token,admin=(await post('login',{role:'admin',password:'demo-bank'})).token;
  const account=await approve('checking-open',{name:'자동 출금 통장'},token);await approve('own-move',{fromAccountId:'DEMO-CHECKING',toAccountId:account.id,amount:100000},token);
  await post('alert-create',{name:'선택 계좌 확정 출금','kind':'large-outgoing',threshold:1000,sourceKind:'all',accountId:account.id},token);
  const today=(await post('state',{},token)).clockDate,tomorrow=new Date(today+'T12:00:00Z');tomorrow.setUTCDate(tomorrow.getUTCDate()+1);
  await approve('schedule',{recipient:'예약 고객',amount:10000,days:1,sourceAccountId:account.id},token);
  const plan=await approve('recurring',{recipient:'반복 고객',amount:20000,unit:'day',interval:1,firstDate:tomorrow.toISOString().slice(0,10),remainingRuns:2,sourceAccountId:account.id},token);
  const pending=await post('ai-chat',{text:'자동 출금 통장에서 김하늘에게 5천 원 3일 후 예약 이체해줘',requestId:randomUUID()},token);assert.equal(pending.status,'awaiting');assert.equal(pending.ai.mode,'rules');assert.equal(pending.proposal.sourceAccountId,account.id);
  const work=await post('work-create',{name:'출금 계좌를 정한 업무',steps:[{kind:'transfer',recipient:'업무 고객',amount:5000,sourceAccountId:account.id}]},token);
  const workPreview=await post('work-preview',{id:work.id,revision:work.revision},token);
  await server.close();server=await startTestServer({database:original});
  assert.equal((await post('recurring-history',{planId:plan.id},token)).plan.sourceAccountId,account.id);
  const completed=await post('ai-resume',{workflowId:pending.id,approved:true},token);assert.equal(completed.status,'done');assert.deepEqual(await post('ai-resume',{workflowId:pending.id,approved:true},token),completed);
  const workDone=await post('work-confirm',{id:workPreview.id},token);assert.equal(workDone.failed,false);assert.equal(workDone.plan.steps[0].result.sourceAccountId,account.id);
  const template=await post('template-save',{id:work.id,revision:workDone.plan.revision,name:'같은 계좌 양식'},token);
  const forecast=(await post('financial-summary',{horizon:7},token)).projection;assert.equal(forecast.accountProjections.find(a=>a.id===account.id).projectedBalance,40000);
  async function bind(service,accountId){const data=await post('funding-settings',{},token);return approve('funding-change',{service,accountId,revision:data.revision,reason:'재시작 후 계약과 원 환급 계좌 보존'},token);}
  await bind('savings',account.id);
  const savings=await approve('savings-open',{productId:'DEMO-FIXED-1',amount:10000},token);assert.equal(savings.sourceAccountId,account.id);
  await bind('savings','DEMO-CHECKING');await bind('card',account.id);
  const card=await approve('card-payment',{merchant:'복원 합성 결제',amount:2000,category:'other'},token);
  await bind('card','DEMO-CHECKING');const refund=await post('card-cancel-preview',{id:card.id},token);assert.equal(refund.sourceAccountId,account.id);
  await server.close();server=null;
  const originalHash=hash(original);assert.equal(cli(['create','--database',original,'--output',archive,'--confirm-stopped']).verified,true);assert.equal(cli(['verify','--input',archive]).verified,true);cli(['restore','--input',archive,'--database',restored]);
  server=await startTestServer({database:restored});assert.equal((await post('work-list',{},token)).templates.find(t=>t.id===template.id).steps[0].sourceAccountId,account.id);
  assert.equal((await post('funding-settings',{},token)).changes.length,4);
  assert.equal((await post('savings-account-detail',{id:savings.id},token)).account.sourceAccountId,account.id);
  const refunded=await post('card-cancel-confirm',{id:refund.id},token);assert.equal(refunded.sourceAccountId,account.id);assert.deepEqual(await post('card-cancel-confirm',{id:refund.id},token),refunded);
  const closed=await approve('savings-close',{id:savings.id},token);assert.equal(closed.sourceAccountId,account.id);
  assert.deepEqual(await post('ai-resume',{workflowId:pending.id,approved:true},token),completed);
  await post('clock',{days:3},admin);let current=await post('state',{},token);
  assert.equal(current.checking.accounts.find(a=>a.id===account.id).balance,40000);assert.equal(current.balance,3750000);assert.equal(current.transfers.length,5);
  assert.equal(current.checking.totalBalance,forecast.projectedCheckingTotal);assert.equal((await post('state',{},other)).checking.totalBalance,3850000);
  assert((await post('recurring-history',{planId:plan.id},token)).executions.every(e=>e.sourceAccountId===account.id));
  await server.close();server=await startTestServer({database:restored});current=await post('state',{},token);assert.equal(current.transfers.length,5);assert.equal(current.checking.accounts.find(a=>a.id===account.id).balance,40000);assert.equal(hash(original),originalHash);
  const alertEvents=(await post('alert-list',{},token)).events;assert.equal(alertEvents.length,7);assert(alertEvents.every(e=>e.accountId===account.id));assert.equal((await post('alert-list',{},other)).events.length,0);
  const report={passed:true,scope:'same Windows PC; synthetic owned runtime; exact rules source routing, not real model extraction; not another physical PC',restarts:3,offlineUnicodeRestore:true,originalDatabaseByteHashPreserved:true,scheduledAndRecurringSourcePreserved:true,aiPendingApprovalResumedOnce:true,workPendingApprovalResumed:true,templateSourcePreserved:true,savingsFundingPreserved:true,originalCardRefundSourcePreserved:true,fundingSettingsHistoryPreserved:true,selectedAccountAlertsPreserved:true,alertEventCount:7,projectionMatchesExecution:true,otherCustomerUnchanged:true,finalSelectedBalance:40000,finalPrimaryBalance:3750000,transferCount:5};
  fs.mkdirSync(path.join(root,'test-results'),{recursive:true});fs.writeFileSync(path.join(root,'test-results','account-routing-restart-'+Date.now()+'.json'),JSON.stringify(report,null,2)+'\n');
  console.log('PASS: 선택 출금 계좌·예약/반복·확인증·실제 3회 재시작·규칙 AI/업무 승인 1회·오프라인 한글 경로 복원·계좌별 예측·원본/고객 분리');
 }finally{
  await server?.close();const cacheRoot=path.resolve(root,'ai-cache');
  for(const db of [original,restored]){const target=path.resolve(cacheRoot,createHash('sha256').update(path.resolve(db)).digest('hex').slice(0,16));assert.equal(path.dirname(target),cacheRoot);assert(/^[a-f0-9]{16}$/.test(path.basename(target)));fs.rmSync(target,{recursive:true,force:true,maxRetries:10,retryDelay:100});}
  assert.equal(path.dirname(path.resolve(directory)),path.resolve(os.tmpdir()));assert(path.basename(directory).startsWith('ongyeol-account-routing-'));fs.rmSync(directory,{recursive:true,force:true,maxRetries:10,retryDelay:100});
 }
}
main().catch(e=>{console.error(e);process.exitCode=1;});
