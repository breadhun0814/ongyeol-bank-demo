/* Real bank processes and offline CLI backup; owns all synthetic runtime paths. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {createHash,randomUUID}=require('node:crypto'),{spawnSync}=require('node:child_process');
const {startTestServer}=require('./test-server.cjs'),{fingerprint}=require('./source-fingerprint.cjs');
async function main(){
 assert(!process.env.BANK_URL);process.env.BANK_TEST_AI_MODE='off';
 const root=path.resolve(__dirname,'..'),dir=fs.mkdtempSync(path.join(os.tmpdir(),'ongyeol-savings-link-'));
 const source=path.join(dir,'source.sqlite'),restored=path.join(dir,'restored.sqlite'),archive=path.join(dir,'synthetic.ongyeol-runtime.zip');
 const output=path.join(root,'test-results','savings-link-restart-results.json');fs.mkdirSync(path.dirname(output),{recursive:true});
 const report={passed:false,startedAt:new Date().toISOString(),sourceFingerprint:fingerprint(root),scope:'Synthetic database, real process restart/offline backup/new-path restore on this PC. Rules approval, not model accuracy or another physical PC.'};
 const save=()=>fs.writeFileSync(output,JSON.stringify(report,null,2)+'\n');save();let server;
 const hash=p=>createHash('sha256').update(fs.readFileSync(p)).digest('hex');
 async function post(n,d={},t){const r=await fetch(server.url+'/api/'+n,{method:'POST',headers:{'Content-Type':'application/json',...(t?{Authorization:'Bearer '+t}:{})},body:JSON.stringify(d)});const b=await r.json();assert.equal(r.status,200,n+': '+JSON.stringify(b));return b;}
 async function approve(n,d,t){const p=await post(n+'-preview',d,t);return post(n+'-confirm',{id:p.id},t);}
 function cli(args){const python=process.env.BANK_PYTHON||path.join(root,'.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python');const r=spawnSync(python,['scripts/runtime-backup.py',...args],{cwd:root,encoding:'utf8',env:{...process.env,PYTHONIOENCODING:'utf-8'},windowsHide:true,timeout:60000});assert.equal(r.status,0,r.stdout+r.stderr);return JSON.parse(r.stdout);}
 try{
  server=await startTestServer({database:source});const token=(await post('login',{role:'personal',password:'demo-bank'})).token,admin=(await post('login',{role:'admin',password:'demo-bank'})).token;
  const old=await approve('checking-open',{name:'가입 당시 계좌'},token),target=await approve('checking-open',{name:'새 납입 계좌'},token);
  await approve('own-move',{fromAccountId:'DEMO-CHECKING',toAccountId:old.id,amount:10000},token);
  await approve('own-move',{fromAccountId:'DEMO-CHECKING',toAccountId:target.id,amount:30000},token);
  const row=await approve('savings-open',{productId:'DEMO-MONTHLY-3-COMPLETE',amount:10000,sourceAccountId:old.id},token);
  const text='“'+row.id+'” 연결 계좌를 “새 납입 계좌”로 변경해줘';
  const cancelled=await post('ai-chat',{text,requestId:randomUUID()},token);await post('ai-resume',{workflowId:cancelled.id,approved:false},token);
  assert.equal((await post('savings-account-detail',{id:row.id},token)).fundingAccountId,old.id);
  const pending=await post('ai-chat',{text,requestId:randomUUID()},token);assert.equal(pending.status,'awaiting');assert.equal(pending.ai.mode,'rules');
  await server.close();const originalHash=hash(source);assert(cli(['create','--database',source,'--output',archive,'--confirm-stopped']).verified);
  assert(cli(['verify','--input',archive]).verified);assert(cli(['restore','--input',archive,'--database',restored]).restored);assert.equal(hash(source),originalHash);
  server=await startTestServer({database:restored});assert((await post('ai-list',{},token)).workflows.some(w=>w.id===pending.id&&w.status==='awaiting'));
  const done=await post('ai-resume',{workflowId:pending.id,approved:true},token);assert.equal(done.status,'done');assert.deepEqual(await post('ai-resume',{workflowId:pending.id,approved:true},token),done);
  await approve('checking-close',{id:old.id},token);
  const forecast=(await post('financial-summary',{horizon:90},token)).projection;assert(forecast.events.every(e=>e.accountId===target.id));
  await post('clock',{days:90},admin);
  assert.deepEqual(Object.fromEntries(forecast.accountProjections.map(a=>[a.id,a.projectedBalance])),Object.fromEntries((await post('checking-list',{},token)).accounts.map(a=>[a.id,a.balance])));
  await post('clock',{days:10},admin);await server.close();server=await startTestServer({database:restored});
  const final=await post('savings-account-detail',{id:row.id},token);assert.equal(final.account.status,'만기 지급');assert.equal(final.fundingAccountId,target.id);
  assert.equal(final.account.sourceAccountId,old.id);assert.equal(final.account.payoutAccount.id,target.id);assert.equal(final.linkChanges.length,1);assert.equal(final.paidOccurrences,3);
  const originalEntries=(await post('ledger-search',{accountId:old.id},token)).transactions.filter(e=>e.kind==='savings');assert.equal(originalEntries.length,1);assert.equal(originalEntries[0].amount,10000);
  assert.equal(hash(source),originalHash);report.originalSyntheticSourceSHA256=originalHash;
  report.checks={cancelDoesNotChangeLink:true,pendingApprovalRestored:true,confirmOnce:true,oldEmptyAccountCanClose:true,originalEntryPreserved:true,projectionMatchesNewServicing:true,newAccountPaidInstallmentsAndReceivedMaturity:true,secondRestartRetainsHistoryAndContract:true};
  report.finishedSourceFingerprint=fingerprint(root);assert.deepEqual(report.sourceFingerprint,report.finishedSourceFingerprint);report.finishedAt=new Date().toISOString();report.passed=true;save();
  console.log('PASS: 예·적금 대기 연결 변경 실제 백업/새 경로 복원·취소/중복 1회·과거 계좌/원장 보존·새 계좌 납입/만기·예측 일치·다음 재시작');
 }catch(error){report.error=error.stack||String(error);report.finishedAt=new Date().toISOString();save();throw error;}
 finally{
  await server?.close();const cacheRoot=path.resolve(root,'ai-cache');
  for(const db of [source,restored]){const cache=path.join(cacheRoot,createHash('sha256').update(path.resolve(db)).digest('hex').slice(0,16));assert.equal(path.dirname(cache),cacheRoot);assert(/^[a-f0-9]{16}$/.test(path.basename(cache)));fs.rmSync(cache,{recursive:true,force:true,maxRetries:10,retryDelay:100});}
  assert.equal(path.dirname(dir),path.resolve(os.tmpdir()));assert(path.basename(dir).startsWith('ongyeol-savings-link-'));fs.rmSync(dir,{recursive:true,force:true,maxRetries:10,retryDelay:100});
 }
}
main().catch(error=>{console.error(error);process.exitCode=1;});
