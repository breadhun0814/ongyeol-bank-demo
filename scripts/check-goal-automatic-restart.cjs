/* Owned runtime: pending approval, immutable plan/events, real restart and offline restore. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const os=require('node:os');
const {createHash}=require('node:crypto');
const {spawnSync}=require('node:child_process');
const {startTestServer}=require('./test-server.cjs');

async function main(){
 assert(!process.env.BANK_URL,'This check owns a temporary database.');
 const root=path.resolve(__dirname,'..'),directory=fs.mkdtempSync(path.join(os.tmpdir(),'ongyeol-goal-auto-'));
 const original=path.join(directory,'원본 목표.sqlite'),restored=path.join(directory,'복원 목표.sqlite'),archive=path.join(directory,'goal-runtime.zip');
 const python=process.env.BANK_PYTHON||path.join(root,'.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python');
 const hash=file=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');let server;
 function cli(args){const r=spawnSync(python,['scripts/runtime-backup.py',...args],{cwd:root,env:{...process.env,PYTHONIOENCODING:'utf-8'},encoding:'utf8',windowsHide:true});assert.equal(r.status,0,r.stdout+r.stderr);return JSON.parse(r.stdout);}
 async function post(name,data={},token,status=200){const r=await fetch(server.url+'/api/'+name,{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify(data)});const b=await r.json();assert.equal(r.status,status,JSON.stringify(b));return b;}
 async function approve(name,data,token){const p=await post(name+'-preview',data,token);const result=await post(name+'-confirm',{id:p.id},token);assert.deepEqual(await post(name+'-confirm',{id:p.id},token),result);return result;}
 try{
  server=await startTestServer({database:original});
  const login=async(role,username)=>(await post('login',{role,password:'demo-bank',...(username?{username}:{})})).token;
  const t=await login('personal'),other=await login('personal','personal-2'),admin=await login('admin');
  const initial=(await post('state',{},t)).clockDate,offset=days=>{const d=new Date(initial+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+days);return d.toISOString().slice(0,10);};
  const extra=await approve('checking-open',{name:'여행 자동 통장'},t);
  await approve('own-move',{fromAccountId:'DEMO-CHECKING',toAccountId:extra.id,amount:100000},t);
  const g=await approve('goal-open',{name:'여행 자금',target:25000,targetDate:offset(300)},t);
  const proposal=await post('goal-auto-preview',{id:g.id,revision:0,accountId:extra.id,amount:10000,firstDate:offset(1),remainingRuns:3,reason:'복원 합성 조건'},t);
  const created=await post('goal-auto-confirm',{id:proposal.id},t);
  await post('clock',{days:1},admin);
  const before=await post('goal-detail',{id:g.id},t);assert.equal(before.goal.balance,10000);
  const pending=await post('ai-chat',{text:'여행 자금 자동모으기 중지해줘',requestId:'goal-stop-before-restart'},t);
  assert.equal(pending.status,'awaiting');assert.equal(pending.ai.mode,'rules');
  await server.close();server=await startTestServer({database:original});
  assert.deepEqual(await post('goal-detail',{id:g.id},t),before);
  assert.deepEqual(await post('goal-auto-confirm',{id:proposal.id},t),created);
  await server.close();const originalHash=hash(original);
  assert(cli(['create','--database',original,'--output',archive,'--confirm-stopped']).verified);
  assert(cli(['verify','--input',archive]).verified);
  assert(cli(['restore','--input',archive,'--database',restored]).restored);assert.equal(hash(original),originalHash);
  server=await startTestServer({database:restored});
  assert.deepEqual(await post('goal-detail',{id:g.id},t),before);
  await post('goal-auto-history',{id:g.id},other,404);
  const stopped=await post('ai-resume',{workflowId:pending.id,approved:true},t);assert.equal(stopped.status,'done');
  assert.deepEqual(await post('ai-resume',{workflowId:pending.id,approved:true},t),stopped);
  const stopDetails=await post('goal-detail',{id:g.id},t);assert.equal(stopDetails.goal.automatic.status,'중지');
  const resumed=await post('ai-chat',{text:`여행 자동 통장에서 여행 자금에 매달 1만 원씩 ${offset(2)}부터 2회 자동모으기 등록해줘`,requestId:'goal-after-restore'},t);
  assert.equal(resumed.status,'awaiting');assert.equal(resumed.ai.mode,'rules');
  await server.close();server=await startTestServer({database:restored});
  const done=await post('ai-resume',{workflowId:resumed.id,approved:true},t);assert.equal(done.status,'done');
  assert.deepEqual(await post('ai-resume',{workflowId:resumed.id,approved:true},t),done);
  const forecast=(await post('financial-summary',{horizon:90},t)).projection;
  await post('clock',{days:90},admin);
  const final=await post('goal-detail',{id:g.id},t);
  assert.equal(final.goal.balance,25000);assert.equal(final.goal.automatic.status,'목표 달성 종료');
  assert.deepEqual(final.history.map(e=>e.amount).sort((a,b)=>a-b),[5000,10000,10000]);
  assert(final.history.every(e=>e.automatic&&e.accountId===extra.id));
  assert.equal((await post('checking-list',{},t)).totalBalance,forecast.projectedCheckingTotal);
  assert.equal((await post('state',{},t)).portfolio.totalAssets,3850000);
  assert.equal((await post('state',{},other)).portfolio.totalAssets,3850000);
  assert.equal((await post('goal-list',{},other)).goals.length,0);
  assert.equal(final.automaticHistory.items.filter(e=>e.kind==='등록'||e.kind==='변경').length,2);
  assert.equal(final.automaticHistory.items.filter(e=>e.kind==='실행').length,3);
  assert.equal(final.automaticHistory.items.filter(e=>e.kind==='중지').length,1);
  assert.equal(hash(original),originalHash);
  const report={passed:true,scope:'same Windows PC; isolated synthetic runtime; deterministic chat path, no model inference',restarts:3,
   offlineUnicodeRestore:true,originalDatabaseSHA256Preserved:true,pendingStopAndRegistrationApprovalRestored:true,
   approvalReplaysIdempotent:true,sourceAccountPreserved:true,otherCustomerUnchanged:true,
   goalHeld:final.goal.balance,runAmounts:[10000,10000,5000],events:final.automaticHistory.items.length,forecastMatchesActual:true};
  fs.mkdirSync('test-results',{recursive:true});fs.writeFileSync('test-results/goal-automatic-restart-results.json',JSON.stringify(report,null,2)+'\n');
  console.log('PASS: 매달 자동모으기 선택 계좌·회차·승인/실행 이력·AI 중지/재등록 대기 승인, 실제 3회 재시작·CLI 백업/새 한글 경로 복원·중복 확정·원본 해시·고객 분리·예정 잔액');
 }finally{
  await server?.close();
  for(const db of [original,restored]){const cacheRoot=path.resolve(root,'ai-cache'),target=path.join(cacheRoot,createHash('sha256').update(path.resolve(db)).digest('hex').slice(0,16));assert.equal(path.dirname(target),cacheRoot);assert(/^[a-f0-9]{16}$/.test(path.basename(target)));fs.rmSync(target,{recursive:true,force:true,maxRetries:10,retryDelay:100});}
  assert.equal(path.dirname(path.resolve(directory)),path.resolve(os.tmpdir()));assert(path.basename(directory).startsWith('ongyeol-goal-auto-'));fs.rmSync(directory,{recursive:true,force:true,maxRetries:10,retryDelay:100});
 }
}
main().catch(e=>{console.error(e);process.exitCode=1;});
