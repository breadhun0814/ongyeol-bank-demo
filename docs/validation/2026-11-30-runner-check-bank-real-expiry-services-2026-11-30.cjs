/* Waits real eleven minutes; does not edit clocks/expiry columns or touch user data. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {createHash,randomUUID}=require('node:crypto');
const root=path.resolve(process.argv[2]),output=path.resolve(process.argv[3]);assert(!process.env.BANK_URL&&!fs.existsSync(output));process.chdir(root);
const {startTestServer}=require(path.join(root,'scripts/test-server.cjs')),{fingerprint}=require(path.join(root,'scripts/source-fingerprint.cjs'));
process.env.BANK_TEST_AI_MODE='off';const initial=fingerprint(root);assert.equal(initial.value,'c97c98e7519bf59e2a689609826a190ca5b2416923a0c130f41d78bcd02b1dd0');
const dir=fs.mkdtempSync(path.join(os.tmpdir(),'ongyeol-real-expiry-')),database=path.join(dir,'synthetic.sqlite');let server;
const report={passed:false,startedAt:new Date().toISOString(),sourceFingerprint:initial,scope:'Same PC, synthetic rules workflows, real elapsed wall-clock wait >660 seconds; no forced expiry/clock mutation. Not local model inference, human accuracy or another PC.'};
const save=phase=>{report.phase=phase;fs.writeFileSync(output,JSON.stringify(report,null,2)+'\n');};
async function post(n,d={},t,status=200){const r=await fetch(server.url+'/api/'+n,{method:'POST',headers:{'Content-Type':'application/json',...(t?{Authorization:'Bearer '+t}:{})},body:JSON.stringify(d)});const b=await r.json();assert.equal(r.status,status,n+': '+JSON.stringify(b));return b;}
async function approve(n,d,t){const p=await post(n+'-preview',d,t);return post(n+'-confirm',{id:p.id},t);}
(async()=>{try{
 save('preparing');server=await startTestServer({database});const a=(await post('login',{role:'personal',password:'demo-bank'})).token,b=(await post('login',{role:'personal',username:'personal-2',password:'demo-bank'})).token;
 const target=await approve('checking-open',{name:'만료 검사 새 연결'},a),deposit=await approve('savings-open',{productId:'DEMO-MONTHLY-3',amount:10000},a);
 const reservation=await approve('schedule',{recipient:'합성 받는분',amount:100,days:1},b);
 const d=new Date((await post('state',{},b)).clockDate+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+3);
 const link=await post('ai-chat',{text:'“'+deposit.id+'” 연결 계좌를 “만료 검사 새 연결”로 변경해줘',requestId:randomUUID()},a);
 const edit=await post('ai-chat',{text:'예약 '+reservation.id+' '+d.toISOString().slice(0,10)+'에 200원 연결 계좌에서 출금하도록 변경해줘',requestId:randomUUID()},b);
 assert.equal(link.status,'awaiting');assert.equal(edit.status,'awaiting');
 const before=[(await post('state',{},a)).balance,(await post('state',{},b)).balance],waitStarted=Date.now();report.waitStartedAt=new Date(waitStarted).toISOString();
 while(Date.now()-waitStarted<660000){
  if(fs.existsSync(output+'.stop')){report.interrupted=true;save('interrupted');return;}
  await new Promise(resolve=>setTimeout(resolve,Math.min(15000,660000-(Date.now()-waitStarted))));
  report.waitedSeconds=(Date.now()-waitStarted)/1000;assert.deepEqual(fingerprint(root),initial);save('waiting');
  if(Math.floor(report.waitedSeconds)%30<15)console.log('HEARTBEAT real expiry '+report.waitedSeconds.toFixed(1)+'s');
 }
 report.waitedSeconds=(Date.now()-waitStarted)/1000;assert(report.waitedSeconds>=660);
 for(const [workflow,actor,operation] of [[link,a,'savings-link-confirm'],[edit,b,'schedule-update-confirm']]){
  await post(operation,{id:workflow.proposal.id},actor,409);
  const failed=await post('ai-resume',{workflowId:workflow.id,approved:true},actor);
  assert.equal(failed.status,'failed');assert.equal(failed.failureKind,'refresh-approval');
 }
 assert.equal((await post('savings-account-detail',{id:deposit.id},a)).fundingAccountId,'DEMO-CHECKING');
 assert.equal((await post('schedule-detail',{id:reservation.id},b)).schedule.amount,100);
 const refreshed=[];
 for(const [workflow,actor] of [[link,a],[edit,b]]){
  const fresh=await post('ai-retry',{workflowId:workflow.id},actor);assert.equal(fresh.status,'awaiting');assert.notEqual(fresh.proposal.id,workflow.proposal.id);refreshed.push(fresh);
 }
 assert.deepEqual([(await post('state',{},a)).balance,(await post('state',{},b)).balance],before);
 for(const [workflow,actor] of [[refreshed[0],a],[refreshed[1],b]]){const done=await post('ai-resume',{workflowId:workflow.id,approved:true},actor);assert.equal(done.status,'done');assert.deepEqual(await post('ai-resume',{workflowId:workflow.id,approved:true},actor),done);}
 await server.close();server=await startTestServer({database});
 assert.equal((await post('savings-account-detail',{id:deposit.id},a)).fundingAccountId,target.id);
 assert.equal((await post('schedule-detail',{id:reservation.id},b)).schedule.amount,200);
 assert.deepEqual([(await post('state',{},a)).balance,(await post('state',{},b)).balance],before);
 report.checks={realElevenMinuteWait:true,expiredDirectConfirmRejected:true,failedWorkflowsRequireRefresh:true,retryCreatesSeparateApproval:true,noChangeBeforeNewApproval:true,confirmedOnceAfterRefresh:true,restartRetainsNewConditions:true,cashUnchanged:true};
 report.finishedSourceFingerprint=fingerprint(root);assert.deepEqual(initial,report.finishedSourceFingerprint);report.finishedAt=new Date().toISOString();report.passed=true;save('complete');console.log('PASS: 실제 11분 만료·직접 확정 거절·AI 재확인/별도 재승인·중복 1회·재시작·무출금');
 }catch(error){report.error=error.stack||String(error);report.finishedAt=new Date().toISOString();save('failed');throw error;}
 finally{await server?.close();const cacheRoot=path.resolve(root,'ai-cache'),cache=path.join(cacheRoot,createHash('sha256').update(path.resolve(database)).digest('hex').slice(0,16));assert.equal(path.dirname(cache),cacheRoot);assert(/^[a-f0-9]{16}$/.test(path.basename(cache)));fs.rmSync(cache,{recursive:true,force:true,maxRetries:10,retryDelay:100});assert.equal(path.dirname(dir),path.resolve(os.tmpdir()));assert(path.basename(dir).startsWith('ongyeol-real-expiry-'));fs.rmSync(dir,{recursive:true,force:true,maxRetries:10,retryDelay:100});}
})().catch(error=>{console.error(error);process.exitCode=1;});
