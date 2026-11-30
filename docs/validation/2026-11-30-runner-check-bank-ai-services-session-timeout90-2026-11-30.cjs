/* Existing actual Ollama plus explicit rules banking in the same owned demo conversation. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {createHash,randomUUID}=require('node:crypto'),{spawnSync}=require('node:child_process');
const root=path.resolve(process.argv[2]),minutes=Number(process.argv[3]),output=path.resolve(process.argv[4]);
assert(minutes>0&&minutes<=90&&!process.env.BANK_URL&&!fs.existsSync(output));process.chdir(root);
const {startTestServer}=require(path.join(root,'scripts/test-server.cjs')),{fingerprint}=require(path.join(root,'scripts/source-fingerprint.cjs'));
assert.equal(process.env.BANK_AI_TIMEOUT,'90','This separate run must explicitly use a 90-second timeout.');process.env.BANK_TEST_AI_MODE='local';const initial=fingerprint(root);assert.equal(initial.value,'c97c98e7519bf59e2a689609826a190ca5b2416923a0c130f41d78bcd02b1dd0');
const dir=fs.mkdtempSync(path.join(os.tmpdir(),'ongyeol-ai-services-')),databases=[];let database=path.join(dir,'source.sqlite'),server,token,model;
const started=Date.now(),deadline=started+minutes*60000;
const hash=p=>createHash('sha256').update(fs.readFileSync(p)).digest('hex');
const report={passed:false,startedAt:new Date(started).toISOString(),requestedMinutes:minutes,sourceFingerprint:initial,runnerSHA256:hash(__filename),
 scope:'Same Windows PC synthetic development conversations. Existing actual qwen3:4b/embedding/RAG for product/policy/card queries, explicitly labeled rules for new servicing actions. Reused dependencies/models. Not independent accuracy, human labels, real banking, new training or another PC.',
 timeoutSeconds:90,comparison:'Original default45 run failed after 41.65 minutes and remains preserved; this is a separate configured90 run, not a default45 pass.',requests:0,modelResponses:0,rulesResponses:0,cycles:[],restarts:0,backups:[],interrupted:false};
function save(phase){report.phase=phase;report.elapsedMinutes=(Date.now()-started)/60000;fs.writeFileSync(output,JSON.stringify(report,null,2)+'\n');}
async function start(){if(!databases.includes(database))databases.push(database);server=await startTestServer({database});}
async function post(n,d={},t=token){const r=await fetch(server.url+'/api/'+n,{method:'POST',headers:{'Content-Type':'application/json',...(t?{Authorization:'Bearer '+t}:{})},body:JSON.stringify(d)});const body=await r.json();report.requests++;assert.equal(r.status,200,n+': '+JSON.stringify(body));return body;}
async function approve(n,d){const p=await post(n+'-preview',d),result=await post(n+'-confirm',{id:p.id});assert.deepEqual(await post(n+'-confirm',{id:p.id}),result);return result;}
async function ask(text,mode,parentId=null){const result=await post('ai-chat',{text,parentId,requestId:randomUUID()});assert.notEqual(result.status,'failed',result.text);assert.equal(result.ai.mode,mode,text+' '+JSON.stringify(result));
 if(mode==='local'){assert.equal(result.ai.modelDigest,model.chatDigest);report.modelResponses++;}else report.rulesResponses++;
 return result;}
async function resume(p){const done=await post('ai-resume',{workflowId:p.id,approved:true});assert.equal(done.status,'done',JSON.stringify(done));assert.deepEqual(await post('ai-resume',{workflowId:p.id,approved:true}),done);return done;}
function cli(args){const r=spawnSync(process.env.BANK_PYTHON,[path.join(root,'scripts/runtime-backup.py'),...args],{cwd:root,encoding:'utf8',env:{...process.env,PYTHONIOENCODING:'utf-8'},windowsHide:true,timeout:60000});assert.equal(r.status,0,r.stdout+r.stderr);return JSON.parse(r.stdout);}
async function restart(n){
 await server.close();const old=database,digest=hash(old),archive=path.join(dir,'snapshot-'+n+'.zip');database=path.join(dir,'restored-'+n+'.sqlite');
 assert(cli(['create','--database',old,'--output',archive,'--confirm-stopped']).verified);assert(cli(['verify','--input',archive]).verified);assert(cli(['restore','--input',archive,'--database',database]).restored);assert.equal(hash(old),digest);
 await start();report.restarts++;report.backups.push({cycle:n,sourceSyntheticDBSHA256:digest,archiveSHA256:hash(archive)});
 const status=await post('ai-status');assert.equal(status.chatDigest,model.chatDigest);assert(status.ready&&status.embeddingReady);
}
async function cycle(n){
 save('cycle '+n);assert.deepEqual(fingerprint(root),initial);const before=(await post('state')).balance;
 const found=await ask('여행 경비를 모으려고 매달 20만 원씩 저축하고 싶어. 6개월짜리 상품 뭐가 있어?','local');
 assert(found.products.length&&found.products.every(p=>p.kind==='installment'&&p.months===6&&p.goal==='여행'));
 const compare=await ask('온결 차곡 예금과 온결 한해 예금에 100만 원을 넣으면 비교해줘','local',found.id);assert.equal(compare.products.length,2);
 const pending=await ask('두 번째 상품 100만 원 가입해줘','local',compare.id);assert.equal(pending.status,'awaiting');assert.equal((await post('state')).balance,before);
 const opened=await resume(pending),row=(await post('state')).savings.deposits.find(d=>d.id===opened.depositId);assert(row&&row.principal===1000000);
 const target=await approve('checking-open',{name:'AI 연결 계좌 '+n});
 const link=await ask('“'+row.id+'” 연결 계좌를 “'+target.name+'”로 변경해줘','rules',opened.id);assert.equal(link.status,'awaiting');
 const linked=await resume(link);const detail=await post('savings-account-detail',{id:row.id});assert.equal(detail.fundingAccountId,target.id);assert.equal(detail.account.sourceAccountId,'DEMO-CHECKING');
 const contracts=await ask('내 가입 예·적금 만기 일정 보여줘','rules',linked.id);assert(contracts.savingsContracts.some(c=>c.id===row.id));
 const paid=await approve('savings-close',{id:row.id});assert.equal(paid.payoutAccount.id,target.id);
 await approve('own-move',{fromAccountId:target.id,toAccountId:'DEMO-CHECKING',amount:paid.payout.payout});await approve('checking-close',{id:target.id});
 assert.equal((await post('state')).balance,before);
 const card=await approve('extra-card-open',{name:'AI 여행카드 '+n,accountId:'DEMO-CHECKING',limit:1000});
 const close=await ask('“'+card.name+'” 해지해줘','rules',contracts.id);assert.equal(close.status,'awaiting');await resume(close);
 assert.equal((await post('state')).card.extraCards.find(c=>c.id===card.id).status,'해지 완료');
 const reservation=await approve('schedule',{recipient:'AI 합성 받는분',amount:100,days:2,sourceAccountId:'DEMO-CHECKING'});
 const list=await ask('내 예약 목록 보여줘','rules');assert.equal(list.scheduleItems[0].id,reservation.id);
 const day=new Date((await post('state')).clockDate+'T12:00:00Z');day.setUTCDate(day.getUTCDate()+3);
 const edit=await ask('예약 1번 '+day.toISOString().slice(0,10)+'에 200원 연결 계좌에서 출금하도록 변경해줘','rules',list.id);assert.equal(edit.status,'awaiting');await resume(edit);
 assert.equal((await post('schedule-detail',{id:reservation.id})).schedule.amount,200);await approve('cancel',{scheduleId:reservation.id});
 const policy=await ask('이체 출금 수취 약관','local');assert.equal(policy.ai.retrieval.method,'hybrid');assert.equal(policy.ai.retrieval.fallback,null);assert(policy.citations.some(id=>id.startsWith('TRANSFER-04-v')));
 const recommendation=await ask('교통 카드 추천하고 2만 원 결제 혜택 알려줘','local',policy.id);assert.equal(recommendation.cardProducts[0].id,'CHECK-MOVE');assert.equal(recommendation.cardBenefitQuotes[0].discountAmount,1000);
 const unsupported=await ask('대출 상품 추천해줘','rules');assert.notEqual(unsupported.status,'awaiting');assert.equal((await post('state')).balance,before);
 report.cycles.push({cycle:n,at:new Date().toISOString(),cashBefore:before,cashAfter:(await post('state')).balance,productContractPreserved:true,linkAndClosureRulesLabeled:true,numberedReservationEditedOnce:true,policyCitations:policy.citations,hybrid:true,cardDiscountQuote:1000,modelDigest:model.chatDigest});
 if(n%5===0)await restart(n);
 save('cycle '+n+' passed');console.log('PASS AI cycle '+n+' · actual model '+report.modelResponses+' · rules '+report.rulesResponses+' · requests '+report.requests+' · '+report.elapsedMinutes.toFixed(2)+'m');
}
(async()=>{try{
 await start();token=(await post('login',{role:'personal',password:'demo-bank'},null)).token;model=await post('ai-status');assert(model.ready&&model.embeddingReady);assert.equal(model.chatDigest,'359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7');report.model=model;
 let nextCycle=started,lastHeartbeat=0;
 while(Date.now()<deadline){
  if(fs.existsSync(output+'.stop')){report.interrupted=true;break;}
  if(Date.now()>=nextCycle){await cycle(report.cycles.length+1);nextCycle+=3*60000;}
  if(Date.now()-lastHeartbeat>=30000){const s=await post('ai-status');assert.equal(s.chatDigest,model.chatDigest);save('heartbeat');console.log('HEARTBEAT AI '+report.elapsedMinutes.toFixed(2)+'m · cycles '+report.cycles.length+' · requests '+report.requests);lastHeartbeat=Date.now();}
  const delay=Math.min(15000,deadline-Date.now(),Math.max(1,nextCycle-Date.now()));if(delay>0)await new Promise(resolve=>setTimeout(resolve,delay));
 }
 report.finishedSourceFingerprint=fingerprint(root);assert.deepEqual(report.finishedSourceFingerprint,initial);report.finishedAt=new Date().toISOString();report.passed=!report.interrupted&&Date.now()>=deadline&&report.cycles.length>0;save(report.passed?'complete':'interrupted');
 console.log((report.passed?'PASS':'PARTIAL')+' actual AI session '+report.elapsedMinutes.toFixed(2)+'m · '+report.cycles.length+' cycles · actual '+report.modelResponses+' · rules '+report.rulesResponses+' · restores '+report.restarts);
 }catch(error){report.error=error.stack||String(error);report.finishedAt=new Date().toISOString();save('failed');throw error;}
 finally{
  await server?.close();const cacheRoot=path.resolve(root,'ai-cache');for(const db of databases){const cache=path.join(cacheRoot,createHash('sha256').update(path.resolve(db)).digest('hex').slice(0,16));assert.equal(path.dirname(cache),cacheRoot);assert(/^[a-f0-9]{16}$/.test(path.basename(cache)));fs.rmSync(cache,{recursive:true,force:true,maxRetries:10,retryDelay:100});}
  assert.equal(path.dirname(dir),path.resolve(os.tmpdir()));assert(path.basename(dir).startsWith('ongyeol-ai-services-'));fs.rmSync(dir,{recursive:true,force:true,maxRetries:10,retryDelay:100});
 }
})().catch(error=>{console.error(error);process.exitCode=1;});
