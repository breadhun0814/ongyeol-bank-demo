/* Bounded actual local AI session; synthetic authoritative facts, not accuracy evaluation. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {createHash,randomUUID}=require('node:crypto'),{spawnSync}=require('node:child_process');
const root=path.resolve(process.argv[2]),output=path.resolve(process.argv[3]),minutes=Number(process.argv[4]||45);
assert(!process.env.BANK_URL&&!fs.existsSync(output)&&minutes>=1&&minutes<=60);process.chdir(root);process.env.BANK_TEST_AI_MODE='local';
const {startTestServer}=require(path.join(root,'scripts/test-server.cjs')),{fingerprint}=require(path.join(root,'scripts/source-fingerprint.cjs'));
const directory=fs.mkdtempSync(path.join(os.tmpdir(),'ongyeol-local-ai-session-')),original=path.join(directory,'합성 상담 원장.sqlite'),restored=path.join(directory,'복원 상담 원장.sqlite');
const report={passed:false,status:'starting',startedAt:new Date().toISOString(),requestedMinutes:minutes,sourceFingerprint:fingerprint(root),scope:'same Windows PC; existing actual qwen3:4b and embedding model; isolated synthetic authoritative catalogue/RAG/session plus six monthly product phrasing variants and goal-pocket read boundary checks; newly installed Python/Node directories; not independent answer accuracy, production load, new training or physical-PC validation',cycles:[],restarts:[],requests:0};
const save=()=>fs.writeFileSync(output,JSON.stringify(report,null,2)+'\n');save();let server,database=original,originalHash;
const hash=p=>createHash('sha256').update(fs.readFileSync(p)).digest('hex');
async function post(name,data={},token){const r=await fetch(server.url+'/api/'+name,{method:'POST',headers:{'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{})},body:JSON.stringify(data),signal:AbortSignal.timeout(90000)});const b=await r.json();report.requests++;assert.equal(r.status,200,name+': '+JSON.stringify(b));return b;}
async function approve(name,data,t){const p=await post(name+'-preview',data,t);return post(name+'-confirm',{id:p.id},t);}
function cli(args){const r=spawnSync(process.env.BANK_PYTHON,[path.join(root,'scripts/runtime-backup.py'),...args],{cwd:root,env:{...process.env,PYTHONIOENCODING:'utf-8'},encoding:'utf8',windowsHide:true,timeout:60000});assert.equal(r.status,0,r.stdout+r.stderr);return JSON.parse(r.stdout);}
async function main(){
 try{
  server=await startTestServer({database});
  const t=(await post('login',{role:'personal',password:'demo-bank'})).token,admin=(await post('login',{role:'admin',password:'demo-bank'})).token,other=(await post('login',{role:'personal',username:'personal-2',password:'demo-bank'})).token;
  const model=await post('ai-status',{},t);assert(model.ready&&model.embeddingReady);report.model={name:model.chatModel,digest:model.chatDigest,embedding:model.embeddingModel,embeddingDigest:model.embeddingDigest};
  const today=(await post('state',{},t)).clockDate;
  const originalDeposit=await approve('savings-open',{productId:'DEMO-FIXED-6',amount:100000},t);
  await approve('product-revision',{family:'savings',productId:'DEMO-FIXED-6',registryRevision:0,effectiveDate:today,availableForNew:true,reason:'연속 상담의 신규 조건 합성 확인',savings:{annualBps:450,earlyBps:50,minimum:10000,maximum:10000000}},admin);
  await approve('card-product',{productId:'CHECK-DAILY'},t);
  await approve('product-revision',{family:'card',productId:'CHECK-DAILY',registryRevision:1,effectiveDate:today,availableForNew:true,reason:'연속 상담의 기존/신규 카드 합성 확인',card:{rateBps:500,monthlyCap:10000,minimumPayment:1000,categories:['food','living']}},admin);
  let expectedBalance=3750000;
  async function ask(text){const b=await post('ai-chat',{text,requestId:randomUUID()},t);assert.equal(b.ai.mode,'local',JSON.stringify(b));assert.equal(b.ai.modelDigest,model.chatDigest);assert.notEqual(b.status,'failed');return b;}
  async function maintenance(relocate){
   const pending=await ask('홍길동에게 100원 이체');assert.equal(pending.status,'awaiting');assert.equal(pending.proposal.amount,100);
   assert.equal((await post('state',{},t)).balance,expectedBalance);
   await server.close();
   if(relocate){const archive=path.join(directory,'synthetic-runtime.zip');originalHash=hash(original);assert(cli(['create','--database',original,'--output',archive,'--confirm-stopped']).verified);assert(cli(['verify','--input',archive]).verified);assert(cli(['restore','--input',archive,'--database',restored]).restored);assert.equal(hash(original),originalHash);database=restored;}
   server=await startTestServer({database});const status=await post('ai-status',{},t);assert.equal(status.chatDigest,model.chatDigest);assert(status.ready&&status.embeddingReady);
   const done=await post('ai-resume',{workflowId:pending.id,approved:true},t);assert.equal(done.status,'done');assert.deepEqual(await post('ai-resume',{workflowId:pending.id,approved:true},t),done);expectedBalance-=100;
   assert.equal((await post('state',{},t)).balance,expectedBalance);
   report.restarts.push({at:new Date().toISOString(),offlineRelocation:relocate,pendingLocalApprovalExecutedOnce:true});save();
  }
  const monthlyQuestions=['여행 목표로 매달 20만 원씩 모으려고 해. 6개월 적금 상품을 추천해줘','매달 20만 원 모으기 좋은 6개월 적금 상품 뭐가 있어?','목표저축 말고 매달 20만 원씩 모을 6개월 적금 상품 추천해줘','매달 20만 원 모으려고 하는데 6개월 적금 알려줘','매달 20만 원 모을 6개월 적금 찾아줘','여행 목표로 매달 20만 원 모을 6개월 적금 보여줘'];
  const started=Date.now(),duration=minutes*60000,phases=new Set();report.status='running';report.activeStartedAt=new Date(started).toISOString();save();
  while(Date.now()-started<duration){
   const cycleStarted=Date.now();
   const savings=await ask('온결 차곡 예금에 10만 원을 맡기면 금리와 이자가 얼마야?');
   assert.equal(savings.products[0].version,2);assert.equal(savings.products[0].annualBps,450);
   const expected=await post('product-calculate',{productId:'DEMO-FIXED-6',amount:100000},t);assert.equal(savings.productCalculations[0].baseInterest,expected.baseInterest);
   const own=await ask('내 카드로 식비 10만 원 결제하면 할인 혜택 알려줘');assert.equal(own.cardProducts[0].version,1);assert.equal(own.cardBenefitQuotes[0].discountAmount,2000);
   const offered=await ask('온결 데일리 체크 식비 10만 원 결제 혜택 알려줘');assert.equal(offered.cardProducts[0].version,2);assert.equal(offered.cardBenefitQuotes[0].discountAmount,5000);
   const policy=await ask('이체 출금 수취 약관');assert.equal(policy.status,'done');assert.equal(policy.ai.retrieval.method,'hybrid');assert.equal(policy.ai.retrieval.fallback,null);assert(policy.citations.some(id=>id.startsWith('TRANSFER-04-v')));
   const monthlyQuestion=monthlyQuestions[report.cycles.length%monthlyQuestions.length],monthly=await ask(monthlyQuestion);assert.equal(monthly.status,'done');assert(monthly.products?.length);assert(monthly.products.every(p=>p.kind==='installment'&&p.months===6));assert(monthly.productCalculations.every(c=>c.amount===200000));assert(!monthly.operation);
   const pocket=await post('ai-chat',{text:'목표저축 이자가 얼마야',requestId:randomUUID()},t);assert.equal(pocket.ai.mode,'rules');assert(!pocket.products?.length);assert.match(pocket.text,/이자 없는 가상 보관함/);
   assert.equal((await post('state',{},t)).balance,expectedBalance);assert.equal((await post('state',{},other)).balance,3850000);
   assert.equal((await post('savings-account-detail',{id:originalDeposit.id},t)).account.contract.version,1);
   report.cycles.push({at:new Date().toISOString(),elapsedMs:Date.now()-cycleStarted,savingsNewVersion:2,savingsBps:450,interest:expected.baseInterest,existingContractVersion:1,ownCardVersion:1,ownCardDiscount:2000,newCardVersion:2,newCardDiscount:5000,policyCitations:policy.citations,policyRetrieval:policy.ai.retrieval,modelDigest:savings.ai.modelDigest,balance:expectedBalance,monthlyQuestion,monthlyProductAmount:200000,monthlyProductMonths:6,goalPocketInterestReadPreserved:true,queries:[savings,own,offered,policy,monthly,pocket]});
   const elapsed=Date.now()-started;
   if(elapsed>=duration/3&&!phases.has('restart')){await maintenance(false);phases.add('restart');}
   if(elapsed>=duration*2/3&&!phases.has('restore')){await maintenance(true);phases.add('restore');}
   report.activeElapsedMs=Date.now()-started;save();console.log(JSON.stringify({at:new Date().toISOString(),cycles:report.cycles.length,requests:report.requests,restarts:report.restarts.length}));
   const next=Math.min(started+duration,cycleStarted+120000);
   while(Date.now()<next)await new Promise(resolve=>setTimeout(resolve,Math.min(30000,next-Date.now())));
  }
  if(!phases.has('restart'))await maintenance(false);if(!phases.has('restore'))await maintenance(true);
  report.activeElapsedMs=Date.now()-started;assert(report.activeElapsedMs>=duration);assert.equal(report.restarts.length,2);
  if(originalHash)assert.equal(hash(original),originalHash);
  report.finishedSourceFingerprint=fingerprint(root);assert.deepEqual(report.finishedSourceFingerprint,report.sourceFingerprint);
  report.status='passed';report.passed=true;report.finishedAt=new Date().toISOString();save();console.log('PASS: '+minutes+'분 실제 로컬 AI 연속 상담 · '+report.cycles.length+'회차 · '+report.requests+'요청 · 은행 서버 2회 재시작/복원 · 독립 정확도 점수 아님');
 }catch(e){report.status='failed';report.error=e.stack||String(e);report.finishedAt=new Date().toISOString();save();throw e;}
 finally{
  await server?.close();
  for(const db of [original,restored]){const cacheRoot=path.resolve(root,'ai-cache'),cache=path.join(cacheRoot,createHash('sha256').update(path.resolve(db)).digest('hex').slice(0,16));assert.equal(path.dirname(cache),cacheRoot);assert(/^[a-f0-9]{16}$/.test(path.basename(cache)));fs.rmSync(cache,{recursive:true,force:true,maxRetries:10,retryDelay:100});}
  assert.equal(path.dirname(path.resolve(directory)),path.resolve(os.tmpdir()));assert(path.basename(directory).startsWith('ongyeol-local-ai-session-'));fs.rmSync(directory,{recursive:true,force:true,maxRetries:10,retryDelay:100});
 }
}
main().catch(e=>{console.error(e);process.exitCode=1;});
