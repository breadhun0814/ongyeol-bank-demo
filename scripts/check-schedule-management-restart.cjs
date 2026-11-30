/* One edited reservation survives real process/CLI restore; no existing runtime is used. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {createHash,randomUUID}=require('node:crypto'),{spawnSync}=require('node:child_process');
const {startTestServer}=require('./test-server.cjs'),{fingerprint}=require('./source-fingerprint.cjs');
async function main(){
 assert(!process.env.BANK_URL);process.env.BANK_TEST_AI_MODE='off';
 const root=path.resolve(__dirname,'..'),dir=fs.mkdtempSync(path.join(os.tmpdir(),'ongyeol-schedule-management-'));
 const source=path.join(dir,'source.sqlite'),restored=path.join(dir,'restored.sqlite'),archive=path.join(dir,'synthetic.ongyeol-runtime.zip');
 const output=path.join(root,'test-results','schedule-management-restart-results.json');fs.mkdirSync(path.dirname(output),{recursive:true});
 const report={passed:false,startedAt:new Date().toISOString(),sourceFingerprint:fingerprint(root),scope:'Owned synthetic database, actual bank processes/offline CLI/new-path restore on the same PC; rules workflow, not model accuracy or a new physical PC.'};
 const save=()=>fs.writeFileSync(output,JSON.stringify(report,null,2)+'\n');save();let server;
 const hash=p=>createHash('sha256').update(fs.readFileSync(p)).digest('hex');
 async function post(n,d={},t,status=200){const r=await fetch(server.url+'/api/'+n,{method:'POST',headers:{'Content-Type':'application/json',...(t?{Authorization:'Bearer '+t}:{})},body:JSON.stringify(d)});const b=await r.json();assert.equal(r.status,status,n+': '+JSON.stringify(b));return b;}
 async function approve(n,d,t){const p=await post(n+'-preview',d,t);return post(n+'-confirm',{id:p.id},t);}
 async function due(t,days){const d=new Date((await post('state',{},t)).clockDate+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+days);return d.toISOString().slice(0,10);}
 function cli(args){const python=process.env.BANK_PYTHON||path.join(root,'.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python');const r=spawnSync(python,['scripts/runtime-backup.py',...args],{cwd:root,encoding:'utf8',env:{...process.env,PYTHONIOENCODING:'utf-8'},windowsHide:true,timeout:60000});assert.equal(r.status,0,r.stdout+r.stderr);return JSON.parse(r.stdout);}
 try{
  server=await startTestServer({database:source});const token=(await post('login',{role:'personal',password:'demo-bank'})).token,admin=(await post('login',{role:'admin',password:'demo-bank'})).token;
  const receiver=(await post('login',{role:'personal',username:'personal-2',password:'demo-bank'})).token;
  const old=await approve('checking-open',{name:'이전 예약 계좌'},token),target=await approve('checking-open',{name:'새 예약 계좌'},token);
  await approve('own-move',{fromAccountId:'DEMO-CHECKING',toAccountId:target.id,amount:1000},token);
  const row=await approve('schedule',{recipient:'합성 받는분',amount:100,days:1,sourceAccountId:old.id},token);
  const cancellation=await post('cancel-preview',{scheduleId:row.id},token);
  await post('ai-chat',{text:'내 예약 목록 보여줘',requestId:randomUUID()},token);
  const pending=await post('ai-chat',{text:'예약 1번 '+await due(token,3)+'에 250원 새 예약 계좌에서 출금하도록 변경해줘',requestId:randomUUID()},token);
  assert.equal(pending.status,'awaiting');assert.equal(pending.operation,'schedule-update-confirm');
  await server.close();const originalHash=hash(source);assert(cli(['create','--database',source,'--output',archive,'--confirm-stopped']).verified);
  assert(cli(['verify','--input',archive]).verified);assert(cli(['restore','--input',archive,'--database',restored]).restored);assert.equal(hash(source),originalHash);
  server=await startTestServer({database:restored});const done=await post('ai-resume',{workflowId:pending.id,approved:true},token);
  assert.equal(done.status,'done');assert.deepEqual(await post('ai-resume',{workflowId:pending.id,approved:true},token),done);
  await post('cancel-confirm',{id:cancellation.id},token,409);await approve('checking-close',{id:old.id},token);
  const number=(await post('account-overview',{},receiver)).demoAccountNumber;
  const group=await approve('internal-schedule',{accountNumber:number,sourceAccountId:'DEMO-CHECKING',amount:100,firstDate:await due(token,2),runs:3},token);
  const internalId=group.ids[0],before=(await post('schedule-detail',{id:internalId},token)).schedule;
  await approve('schedule-update',{id:internalId,revision:before.revision,sourceAccountId:'DEMO-CHECKING',amount:200,scheduledDate:await due(token,1),reason:'내부 회차 한 건만 수정'},token);
  const forecast=(await post('financial-summary',{horizon:7},token)).projection;
  await server.close();server=await startTestServer({database:restored});await post('clock',{days:7},admin);
  assert.deepEqual(Object.fromEntries(forecast.accountProjections.map(a=>[a.id,a.projectedBalance])),Object.fromEntries((await post('checking-list',{},token)).accounts.map(a=>[a.id,a.balance])));
  const final=await post('schedule-detail',{id:row.id},token);assert.equal(final.schedule.status,'처리 완료');assert.equal(final.originalSchedule.amount,100);assert.equal(final.changes.length,1);
  assert.equal((await post('receipt',{id:final.transferId},token)).amount,250);assert.equal((await post('checking-detail',{id:target.id},token)).account.balance,750);
  assert.equal((await post('state',{},receiver)).balance,3850200);
  assert.equal((await post('schedule-detail',{id:internalId},token)).changes.length,1);
  for(const id of group.ids.slice(1))assert.equal((await post('schedule-detail',{id},token)).schedule.status,'예약 중');
  assert.equal(hash(source),originalHash);report.originalSyntheticSourceSHA256=originalHash;
  report.checks={numberedOwnedListRestored:true,pendingEditRestored:true,confirmOnce:true,staleCancelRejected:true,oldAccountAndOriginalSnapshotPreserved:true,onlyEditedInternalOccurrenceChanged:true,newDateAndAccountExecuted:true,projectionMatchesRestartedExecution:true};
  report.finishedSourceFingerprint=fingerprint(root);assert.deepEqual(report.sourceFingerprint,report.finishedSourceFingerprint);report.finishedAt=new Date().toISOString();report.passed=true;save();console.log('PASS: 예약 수정 대기 승인 실제 백업/복원·번호 목록·옛 취소 거절·다른 내부 회차 보존·두 번째 재시작 실행/예측/원본 일치');
 }catch(error){report.error=error.stack||String(error);report.finishedAt=new Date().toISOString();save();throw error;}
 finally{
  await server?.close();const cacheRoot=path.resolve(root,'ai-cache');
  for(const db of [source,restored]){const cache=path.join(cacheRoot,createHash('sha256').update(path.resolve(db)).digest('hex').slice(0,16));assert.equal(path.dirname(cache),cacheRoot);assert(/^[a-f0-9]{16}$/.test(path.basename(cache)));fs.rmSync(cache,{recursive:true,force:true,maxRetries:10,retryDelay:100});}
  assert.equal(path.dirname(dir),path.resolve(os.tmpdir()));assert(path.basename(dir).startsWith('ongyeol-schedule-management-'));fs.rmSync(dir,{recursive:true,force:true,maxRetries:10,retryDelay:100});
 }
}
main().catch(error=>{console.error(error);process.exitCode=1;});
