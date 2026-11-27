/* Source-version transition: only synthetic owned runtime, old DB remains byte-identical. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {createHash}=require('node:crypto'),{spawnSync}=require('node:child_process');
const oldRoot=path.resolve(process.argv[2]),root=path.resolve(process.argv[3]),output=path.resolve(process.argv[4]);assert(!process.env.BANK_URL&&!fs.existsSync(output));
const oldServer=require(path.join(oldRoot,'scripts/test-server.cjs')).startTestServer,newServer=require(path.join(root,'scripts/test-server.cjs')).startTestServer;
const oldFingerprint=()=>require(path.join(oldRoot,'scripts/source-fingerprint.cjs')).fingerprint(oldRoot),newFingerprint=()=>require(path.join(root,'scripts/source-fingerprint.cjs')).fingerprint(root);
const report={passed:false,startedAt:new Date().toISOString(),scope:'same Windows PC; separate synthetic old-version runtime; actual old-to-new CLI backup/restore and schema upgrade; original synthetic DB and all user databases/source preserved; deterministic rules approvals, no model inference',oldSourceFingerprint:oldFingerprint(),sourceFingerprint:newFingerprint()};
const directory=fs.mkdtempSync(path.join(os.tmpdir(),'ongyeol-upgrade-goals-')),original=path.join(directory,'이전 합성 원장.sqlite'),restored=path.join(directory,'최신 복원 원장.sqlite'),archive=path.join(directory,'old-runtime.zip');
const hash=p=>createHash('sha256').update(fs.readFileSync(p)).digest('hex'),save=()=>fs.writeFileSync(output,JSON.stringify(report,null,2)+'\n');save();let server;
function cli(folder,args){const r=spawnSync(process.env.BANK_PYTHON,[path.join(folder,'scripts/runtime-backup.py'),...args],{cwd:folder,env:{...process.env,PYTHONIOENCODING:'utf-8'},encoding:'utf8',windowsHide:true});assert.equal(r.status,0,r.stdout+r.stderr);return JSON.parse(r.stdout);}
async function post(name,data={},token){const r=await fetch(server.url+'/api/'+name,{method:'POST',headers:{'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{})},body:JSON.stringify(data)});const b=await r.json();assert.equal(r.status,200,name+': '+JSON.stringify(b));return b;}
async function approve(name,data,token){const p=await post(name+'-preview',data,token);return post(name+'-confirm',{id:p.id},token);}
async function main(){
 try{
  server=await oldServer({database:original});
  const t=(await post('login',{role:'personal',password:'demo-bank'})).token;
  const extra=await approve('checking-open',{name:'이전 버전 생활비'},t);await approve('own-move',{fromAccountId:'DEMO-CHECKING',toAccountId:extra.id,amount:20000},t);
  const initial=(await post('state',{},t)).clockDate,offset=days=>{const d=new Date(initial+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+days);return d.toISOString().slice(0,10);};
  const g=await approve('goal-open',{name:'이전 버전 목표',target:100000,targetDate:offset(180)},t);
  await approve('goal-move',{id:g.id,accountId:extra.id,amount:5000,direction:'deposit'},t);await approve('checking-default',{id:extra.id},t);
  const pending=await post('ai-chat',{text:'이전 버전 목표에 2,000원 모아줘',requestId:'old-goal-before-schema-upgrade'},t);
  const expiryWaitStarted=Date.now();assert.equal(pending.status,'awaiting');assert.equal(pending.operation,'goal-move-confirm');assert.equal(pending.ai.mode,'rules');
  const before=await post('goal-detail',{id:g.id},t);assert.equal(before.goal.balance,5000);assert(!Object.hasOwn(before.goal,'automatic'));
  await server.close();const originalHash=hash(original);
  const backup=cli(oldRoot,['create','--database',original,'--output',archive,'--confirm-stopped']);assert(backup.verified&&backup.hasAICache);
  assert(cli(root,['verify','--input',archive]).verified);assert(cli(root,['restore','--input',archive,'--database',restored]).restored);assert.equal(hash(original),originalHash);
  server=await newServer({database:restored});
  const upgraded=await post('goal-detail',{id:g.id},t);assert.equal(upgraded.goal.balance,5000);assert.equal(upgraded.goal.revision,before.goal.revision);assert.equal(upgraded.goal.automatic,null);assert.deepEqual(upgraded.history,before.history);
  report.expiryWaitStartedAt=new Date(expiryWaitStarted).toISOString();report.requestedWaitMs=660000;report.waitingForRealExpiry=true;save();
  while(Date.now()-expiryWaitStarted<660000){await new Promise(resolve=>setTimeout(resolve,Math.min(30000,660000-(Date.now()-expiryWaitStarted))));report.actualWaitMs=Date.now()-expiryWaitStarted;save();}
  const expired=await post('ai-resume',{workflowId:pending.id,approved:true},t);assert.equal(expired.status,'failed');assert.equal(expired.failureKind,'refresh-approval');
  assert.equal((await post('goal-detail',{id:g.id},t)).goal.balance,5000);assert.equal((await post('checking-detail',{id:extra.id},t)).account.balance,15000);
  const renewed=await post('ai-retry',{workflowId:pending.id},t);assert.equal(renewed.status,'awaiting');assert.equal((await post('goal-detail',{id:g.id},t)).goal.balance,5000);
  report.waitingForRealExpiry=false;report.realExpiryDeniedWithoutDebit=true;report.renewedApprovalRequired=true;save();
  const completed=await post('ai-resume',{workflowId:pending.id,approved:true},t);assert.equal(completed.status,'done');assert.deepEqual(await post('ai-resume',{workflowId:pending.id,approved:true},t),completed);
  assert.equal((await post('goal-detail',{id:g.id},t)).goal.balance,7000);
  assert.equal((await post('checking-detail',{id:extra.id},t)).account.balance,13000);
  await approve('goal-auto',{id:g.id,revision:0,accountId:extra.id,amount:1000,firstDate:offset(1),remainingRuns:3,reason:'이전 목표의 새 자동모으기 승인'},t);
  const admin=(await post('login',{role:'admin',password:'demo-bank'})).token;await post('clock',{days:90},admin);
  const final=await post('goal-detail',{id:g.id},t),state=await post('state',{},t);
  assert.equal(final.goal.balance,10000);assert.equal(final.history.filter(e=>e.automatic).length,3);assert.equal(final.history.filter(e=>!e.automatic).length,2);
  assert.equal(final.automaticHistory.items.length,4);assert.equal(state.portfolio.totalAssets,3850000);assert.equal((await post('checking-detail',{id:extra.id},t)).account.balance,10000);
  assert.equal(hash(original),originalHash);report.oldSourceUnchanged=JSON.stringify(oldFingerprint())===JSON.stringify(report.oldSourceFingerprint);assert(report.oldSourceUnchanged);
  report.finishedSourceFingerprint=newFingerprint();assert.deepEqual(report.finishedSourceFingerprint,report.sourceFingerprint);
  report.checks={oldGoalAndRevisionAndLedgerPreserved:true,oldAuthSessionPreserved:true,oldPendingAIApprovalRestoredAndExecutedOnce:true,newAutomaticPlanOnOldGoal:true,newAutomaticExecutions:3,goalHeld:10000,assetsConserved:true,originalOldDatabaseSHA256Preserved:true};
  report.oldSyntheticDatabaseSHA256=originalHash;report.backupSHA256=hash(archive);report.passed=true;report.finishedAt=new Date().toISOString();save();console.log('PASS: 이전 합성 원장·AI 대기 승인 복원 뒤 실제 11분 경과·승인 만료 거절/무출금·새 승인/중복 1회·새 자동모으기·원본 보존');
 }catch(e){report.error=e.stack||String(e);report.finishedAt=new Date().toISOString();save();throw e;}
 finally{
  await server?.close();
  for(const base of [oldRoot,root])for(const db of [original,restored]){const cacheRoot=path.resolve(base,'ai-cache'),cache=path.join(cacheRoot,createHash('sha256').update(path.resolve(db)).digest('hex').slice(0,16));assert.equal(path.dirname(cache),cacheRoot);assert(/^[a-f0-9]{16}$/.test(path.basename(cache)));fs.rmSync(cache,{recursive:true,force:true,maxRetries:10,retryDelay:100});}
  assert.equal(path.dirname(path.resolve(directory)),path.resolve(os.tmpdir()));assert(path.basename(directory).startsWith('ongyeol-upgrade-goals-'));fs.rmSync(directory,{recursive:true,force:true,maxRetries:10,retryDelay:100});
 }
}
main().catch(e=>{console.error(e);process.exitCode=1;});
