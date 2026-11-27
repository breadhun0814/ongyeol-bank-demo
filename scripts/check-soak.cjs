/* Bounded synthetic stability test; deliberately separate from the quick suite. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const {createHash,randomUUID}=require('node:crypto');
const {spawnSync}=require('node:child_process');
const {startTestServer}=require('./test-server.cjs');
const {fingerprint:sourceFingerprint}=require('./source-fingerprint.cjs');

async function main(){
 assert(!process.env.BANK_URL,'장시간 검사는 별도 임시 원장만 사용합니다.');
 assert(!process.env.BANK_TEST_AI_MODE||process.env.BANK_TEST_AI_MODE==='off','이 검사는 모델 미사용 규칙 경로입니다.');
 const args=process.argv.slice(2),option=(name,fallback)=>{const index=args.indexOf(name);return index<0?fallback:args[index+1];};
 const minutes=Number(option('--minutes','2')),interval=Number(option('--interval-ms','2000'));
 const mixedAdvice=args.includes('--mixed-advice');
 const retail=args.includes('--retail'),everyday=args.includes('--everyday');
 const internal=args.includes('--internal');
 const goalAutomatic=args.includes('--goal-automatic');assert(!goalAutomatic||everyday,'--goal-automatic은 --everyday와 함께 사용합니다.');
 assert(Number.isFinite(minutes)&&minutes>=.1&&minutes<=180,'--minutes는 0.1~180');
 assert(Number.isInteger(interval)&&interval>=100&&interval<=10000,'--interval-ms는 100~10000');
 const root=path.resolve(__dirname,'..'),output=path.resolve(option('--output','test-results/soak-results.json'));
 assert(!fs.existsSync(output),'기존 검사 결과를 덮어쓰지 않습니다. 새 --output을 지정해 주세요.');
 fs.mkdirSync(path.dirname(output),{recursive:true});
 const directory=fs.mkdtempSync(path.join(os.tmpdir(),'ongyeol-soak-')),initial=path.join(directory,'원본.sqlite'),relocated=path.join(directory,'복원.sqlite');
 let database=initial,server,sourceSnapshot,tick=0,activeStarted,reportCreated=false;
 const ownedDatabases=[initial,relocated],cacheRoot=path.join(root,'ai-cache');
 const cache=db=>path.join(cacheRoot,createHash('sha256').update(path.resolve(db)).digest('hex').slice(0,16));
 const python=process.env.BANK_PYTHON||path.join(root,'.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python');
 const digest=file=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');
 function fingerprint(){const value=sourceFingerprint(root);return {fileCount:value.fileCount,sha256:value.value};}
 const report={startedAt:new Date().toISOString(),requestedMinutes:minutes,intervalMs:interval,scope:'same Windows PC; synthetic isolated runtime; rules fallback; not production load or model accuracy',sourceFingerprint:fingerprint(),status:'running',requests:0,expectedRejections:0,iterations:0,restarts:[],checks:{duplicateTransfers:0,staleApprovals:0,cardRoundtrips:0,corporateBatches:0,projectionClockMatches:0,otherCustomerChecks:0},snapshots:[]};
 report.adviceVariant=mixedAdvice?'mixed-past-current':'explicit-table';report.checks.pastAdviceRejections=0;
 report.everyday=everyday;report.checks.selectedAccountTransfers=0;report.checks.goalRoundtrips=0;report.checks.billSourceReplays=0;report.checks.accountProjectionMatches=0;
 report.retail=retail;report.checks.retailDiscountRoundtrips=0;report.checks.retailMemoTransfers=0;
 report.internal=internal;report.checks.internalTransfers=0;
 report.goalAutomatic=goalAutomatic;report.checks.goalAutomaticCalendarReads=0;report.checks.ambiguousMailRejections=0;
 const samples=new Map();
 function stats(){return Object.fromEntries([...samples].map(([name,values])=>{const sorted=[...values].sort((a,b)=>a-b),percentile=p=>Math.round(sorted[Math.min(sorted.length-1,Math.ceil(sorted.length*p)-1)]*100)/100;return [name,{count:values.length,p50Ms:percentile(.5),p95Ms:percentile(.95),p99Ms:percentile(.99),maxMs:percentile(1)}];}));}
 function save(){
  report.updatedAt=new Date().toISOString();
  report.iterations=tick;
  report.activeTestElapsedMs=activeStarted===undefined?0:Date.now()-activeStarted;
  report.latency=stats();
  const serialized=JSON.stringify(report,null,2)+'\n';
  if(!reportCreated){fs.writeFileSync(output,serialized,{flag:'wx'});reportCreated=true;return;}
  const staging=output+'.'+randomUUID()+'.tmp';
  try{
   fs.writeFileSync(staging,serialized,{flag:'wx'});
   fs.renameSync(staging,output);
  }finally{
   if(fs.existsSync(staging))fs.unlinkSync(staging);
  }
 }
 async function post(name,data={},token='',expected=200){const start=performance.now();const response=await fetch(server.url+'/api/'+name,{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify(data),signal:AbortSignal.timeout(45000)});const body=await response.json();report.requests++;if(expected!==200)report.expectedRejections++;const elapsed=performance.now()-start;if(!samples.has(name))samples.set(name,[]);samples.get(name).push(elapsed);assert.equal(response.status,expected,name+': '+JSON.stringify(body));return body;}
 function cli(args){const result=spawnSync(python,['scripts/runtime-backup.py',...args],{cwd:root,env:{...process.env,PYTHONIOENCODING:'utf-8'},encoding:'utf-8',windowsHide:true,timeout:60000});assert.equal(result.status,0,result.stdout+result.stderr);return JSON.parse(result.stdout);}
 try{
  save();
  server=await startTestServer({database});
  const login=async(role,username)=>(await post('login',{role,password:'demo-bank',...(username?{username}:{})})).token;
  const personal=await login('personal'),other=await login('personal','personal-2'),business=await login('business'),admin=await login('admin'),staff=await login('staff');
  let internalAccount, internalBalance=0, internalAlert;
  if(internal){
   const target=await post('checking-open-preview',{name:'합성 내부 입금'},other);
   internalAccount=await post('checking-open-confirm',{id:target.id},other);
   internalAlert=await post('alert-create',{name:'합성 입금 알림',accountId:internalAccount.id,kind:'internal-incoming',threshold:3},other);
  }
  const today=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
  const first=new Date((await post('state',{},personal)).clockDate+'T12:00:00Z');first.setUTCDate(first.getUTCDate()+1);
  const recurring=await post('recurring-preview',{recipient:'장시간 반복',amount:10,unit:'month',interval:1,firstDate:first.toISOString().slice(0,10),remainingRuns:6},personal);await post('recurring-confirm',{id:recurring.id},personal);
  const fixed=await post('savings-open-preview',{productId:'DEMO-FIXED-6',amount:10000},personal);await post('savings-open-confirm',{id:fixed.id},personal);
  let retailPayee,retailDeposit;
  if(retail){
   const card=await post('card-product-preview',{productId:'CHECK-DAILY'},personal);await post('card-product-confirm',{id:card.id},personal);
   const limits=await post('transfer-limit-preview',{perTransfer:200000,daily:1000000},personal);await post('transfer-limit-confirm',{id:limits.id},personal);
   retailPayee=await post('payee-create',{name:'장시간 받는분',bankName:'가상은행',accountNumber:'DEMO-SOAK-001',memo:'합성 회비'},personal);
   await post('product-favorite',{productId:'DEMO-MONTHLY-12-START',saved:true},personal);
   const installment=await post('savings-open-preview',{productId:'DEMO-MONTHLY-3-COMPLETE',amount:10000},personal);retailDeposit=await post('savings-open-confirm',{id:installment.id},personal);
  }
  let everydaySource,everydayGoal,everydayConnection,everydayBill,everydayOriginal,expectedSelectedBalance,automaticGoal;
  async function approve(name,data){const p=await post(name+'-preview',data,personal),done=await post(name+'-confirm',{id:p.id},personal);assert.deepEqual(await post(name+'-confirm',{id:p.id},personal),done);return done;}
  if(everyday){
   everydaySource=await approve('checking-open',{name:'장시간 생활비 통장'});await approve('own-move',{fromAccountId:'DEMO-CHECKING',toAccountId:everydaySource.id,amount:1000000});expectedSelectedBalance=1000000;
   await post('alert-create',{name:'장시간 선택 계좌 출금',kind:'large-outgoing',threshold:1,sourceKind:'all',accountId:everydaySource.id},personal);
   const clock=(await post('state',{},personal)).clockDate,end=new Date(clock+'T12:00:00Z');end.setUTCDate(end.getUTCDate()+330);
   everydayGoal=await approve('goal-open',{name:'장시간 목표 보관',target:10000,targetDate:end.toISOString().slice(0,10)});
   if(goalAutomatic){
    automaticGoal=await approve('goal-open',{name:'장시간 매달 자동모으기',target:600,targetDate:end.toISOString().slice(0,10)});
    await approve('goal-auto',{id:automaticGoal.id,revision:0,accountId:everydaySource.id,amount:100,firstDate:first.toISOString().slice(0,10),remainingRuns:6,reason:'합성 장시간 선택 계좌 승인'});
   }
   everydayConnection=(await approve('bill-connection-open',{billerId:'ELECTRIC',customerNumber:'SOAK-1001',alias:'장시간 가상 전기',accountId:everydaySource.id,automatic:true,monthlyLimit:45000,registryRevision:0,reason:'합성 장시간 자동 납부 동의'})).connection;
   const imported=await approve('bill-sync',{connectionIds:[everydayConnection.id]});everydayBill=(await post('bill-list',{},personal)).bills.find(b=>b.sourceId===imported.sourceId);assert(everydayBill);
   everydayOriginal=await post('bill-source-read',{sourceId:imported.sourceId},personal);assert.equal(createHash('sha256').update(Buffer.from(everydayOriginal.content,'base64')).digest('hex'),everydayOriginal.sourceId);
   assert.equal((await post('alert-list',{},personal)).events.length,0,'registration must not debit');
  }
  const workflow=await post('ai-chat',{text:'홍길동에게 100원 이체',requestId:'soak-pending-approval'},personal);assert.equal(workflow.status,'awaiting');
  async function advance(days){const forecast=await post('financial-summary',{horizon:days},personal);await post('clock',{days},admin);const actualState=await post('state',{},personal);assert.equal(actualState.balance,forecast.projection.projectedBalance);if(goalAutomatic)assert.equal(actualState.portfolio.goalHeld,forecast.projection.projectedGoalHeldTotal);report.checks.projectionClockMatches++;if(everyday){const actual=await post('checking-list',{},personal);assert.equal(actual.totalBalance,forecast.projection.projectedCheckingTotal);for(const predicted of forecast.projection.accountProjections)assert.equal(actual.accounts.find(a=>a.id===predicted.id).balance,predicted.projectedBalance);report.checks.accountProjectionMatches++;expectedSelectedBalance=actual.accounts.find(a=>a.id===everydaySource.id).balance;}}
  async function maintenance(label,copy=false){await advance(90);const before=await post('state',{},personal),started=Date.now();await server.close();if(copy){const archive=path.join(directory,'synthetic.ongyeol-runtime.zip');sourceSnapshot=digest(database);const created=cli(['create','--database',database,'--output',archive,'--confirm-stopped']);assert(created.verified&&created.hasAICache);assert(cli(['restore','--input',archive,'--database',relocated]).restored);database=relocated;report.runtimeRelocated=true;}server=await startTestServer({database});const after=await post('state',{},personal);assert.equal(after.balance,before.balance);
   if(everyday){assert.deepEqual(after.checking,before.checking);const original=await post('bill-source-read',{sourceId:everydayOriginal.sourceId},personal);assert.equal(original.content,everydayOriginal.content);assert.equal(original.sourceId,everydayOriginal.sourceId);assert((await post('bill-connections',{},personal)).sources.some(row=>row.sourceId===original.sourceId));assert.equal((await post('goal-detail',{id:everydayGoal.id},personal)).goal.balance,0);assert((await post('alert-list',{},personal)).events.every(e=>e.accountId===everydaySource.id));}
   if(goalAutomatic){const goal=await post('goal-detail',{id:automaticGoal.id},personal);assert.equal(goal.goal.balance,before.portfolio.goalHeld);assert(goal.history.every(e=>e.automatic&&e.accountId===everydaySource.id));assert.equal(new Set(goal.history.map(e=>e.configId+':'+e.occurrence)).size,goal.history.length);}
   if(internal)assert.equal((await post('checking-detail',{id:internalAccount.id},other)).account.balance,internalBalance);
   assert.deepEqual(after.transfers,before.transfers);assert((await post('ai-list',{},personal)).workflows.some(item=>item.id===workflow.id));report.restarts.push({label,elapsedMs:Date.now()-started,at:new Date().toISOString()});save();}
  const started=Date.now(),duration=minutes*60000,phases=new Set();let snapshotAt=started;
  activeStarted=started;
  report.activeTestStartedAt=new Date(started).toISOString();
  save();
  while(Date.now()-started<duration){
   const tickStarted=Date.now();
   const [ledger,summary,isolated]=await Promise.all([post('ledger-search',{kind:'all'},personal),post('financial-summary',{horizon:7},personal),post('state',{},other),post('state',{},business),post('state',{},staff)]);
   assert(ledger.total>=0&&Number.isInteger(summary.projection.projectedBalance));assert.equal(isolated.balance,3850000);assert.equal(isolated.transfers.length,0);report.checks.otherCustomerChecks++;
   if(internal&&tick%10===0){
    const amount=3,before=(await post('state',{},personal)).balance;
    const p=await post('internal-transfer-preview',{accountNumber:internalAccount.number,amount},personal);
    assert.equal((await post('checking-detail',{id:internalAccount.id},other)).account.balance,internalBalance);
    await post('internal-transfer-confirm',{id:p.id},other,409);
    const [first,repeat]=await Promise.all([post('internal-transfer-confirm',{id:p.id},personal),post('internal-transfer-confirm',{id:p.id},personal)]);
    assert.deepEqual(first,repeat);
    internalBalance+=amount;
    assert.equal((await post('state',{},personal)).balance,before-amount);
    const receipt=await post('chat',{text:'최근 내부 이체 입금 확인증 보여줘'},other);
    assert.equal((await post('transaction-details',{id:receipt.incomingReceiptId},other)).groupId,first.id);
    assert.equal((await post('checking-detail',{id:internalAccount.id},other)).account.balance,internalBalance);
    const events=(await post('alert-list',{},other)).events;
    assert.equal(events.filter(event=>event.ruleId===internalAlert.id).length,Math.min(50,report.checks.internalTransfers+1));
    report.checks.internalTransfers++;
   }
   if(tick%10===0){const before=(await post('state',{},personal)).balance,amount=1+tick%9;const p=await post('transfer-preview',{recipient:'장시간 합성 '+tick,amount},personal);const [a,b]=await Promise.all([post('transfer-confirm',{id:p.id},personal),post('transfer-confirm',{id:p.id},personal)]);assert.deepEqual(a,b);assert.equal((await post('state',{},personal)).balance,before-amount);report.checks.duplicateTransfers++;}
   if(tick%30===0){const before=(await post('state',{},personal)).balance,p=await post('card-payment-preview',{merchant:'장시간 합성 상점',amount:7,category:'other'},personal),payment=await post('card-payment-confirm',{id:p.id},personal),cancel=await post('card-cancel-preview',{id:payment.id},personal);const [a,b]=await Promise.all([post('card-cancel-confirm',{id:cancel.id},personal),post('card-cancel-confirm',{id:cancel.id},personal)]);assert.deepEqual(a,b);assert.equal((await post('state',{},personal)).balance,before);report.checks.cardRoundtrips++;}
   if(retail&&tick%75===0){
    const before=await post('state',{},personal),quote=await post('product-calculate',{productId:'DEMO-MONTHLY-12-START',amount:1000,earlyDays:30},personal);assert.equal(quote.totalPrincipal,12000);
    const detail=await post('savings-account-detail',{id:retailDeposit.id},personal);assert.equal(detail.schedule.length,3);
    const favorite=await post('product-catalog',{favoritesOnly:true},personal);assert.equal(favorite.total,1);assert.equal(favorite.products[0].id,'DEMO-MONTHLY-12-START');
    const p=await post('card-payment-preview',{merchant:'장시간 할인 식당',amount:10000,category:'food'},personal);assert.equal(p.discountAmount,Math.min(200,before.card.benefits.productDiscountRemaining));
    const paid=await post('card-payment-confirm',{id:p.id},personal);assert.equal((await post('state',{},personal)).balance,before.balance-paid.netAmount);
    const refund=await post('card-cancel-preview',{id:paid.id},personal);const [a,b]=await Promise.all([post('card-cancel-confirm',{id:refund.id},personal),post('card-cancel-confirm',{id:refund.id},personal)]);assert.deepEqual(a,b);assert.equal((await post('state',{},personal)).balance,before.balance);report.checks.retailDiscountRoundtrips++;
    const transfer=await post('transfer-preview',{recipient:retailPayee.name,amount:2,payeeId:retailPayee.id,memo:'합성 회비'},personal);const sent=await post('transfer-confirm',{id:transfer.id},personal);assert.equal((await post('receipt',{id:sent.id},personal)).memo,'합성 회비');report.checks.retailMemoTransfers++;
    assert.equal((await post('account-overview',{},personal)).limits.perTransfer,200000);await post('transfer-preview',{recipient:'한도 초과 거절',amount:200001},personal,409);
   }
   if(tick%50===0){
    const invoiceIds=['A','B'].map(suffix=>'INV-SOAK'+tick+suffix),payer='장시간 합성 기업';
    for(const invoiceId of invoiceIds){const p=await post('invoice-preview',{invoiceId,customer:payer,amount:500,due:'2030-12-31'},business);await post('invoice-confirm',{id:p.id},business);}
    if(mixedAdvice){const old=await post('advice-analyze',{text:invoiceIds[0]+' 기배분액 499원\n'+invoiceIds[1]+' 누적배분액 499원'},business);assert.equal(old.canApply,false);report.checks.pastAdviceRejections++;}
    const source=mixedAdvice?invoiceIds[0]+' 기존: 배분액 499원 / 이번 배분액 100원\n'+invoiceIds[1]+' 누적배분액 499원 / 이번 배분액 50원':'청구서 번호\t배분액(원)\n'+invoiceIds[0]+'\t100\n'+invoiceIds[1]+'\t50',analysis=await post('advice-analyze',{text:source},business);assert(analysis.canApply);assert.deepEqual(analysis.suggestions.map(row=>row.amount),[100,50]);report.adviceParserVersion=analysis.parserVersion;
    const p=await post('deposit-preview',{payer,amount:200,receivedDate:today,remittanceAdvice:source,reviewedAdviceLines:invoiceIds[0]+'=100\n'+invoiceIds[1]+'=50',adviceSourceSHA256:analysis.sourceSHA256},business),deposit=await post('deposit-confirm',{id:p.id},business),batch=await post('advice-match-preview',{id:deposit.id},business);
    const [a,b]=await Promise.all([post('batch-match-confirm',{id:batch.id},business),post('batch-match-confirm',{id:batch.id},business)]);assert.deepEqual(a,b);const state=await post('state',{},business),saved=state.deposits.find(row=>row.id===deposit.id);assert.equal(saved.available,50);assert.equal(saved.adviceReview.selected.length,2);report.checks.corporateBatches++;
   }
   if(everyday&&tick%100===0){
    const before=await post('checking-detail',{id:everydaySource.id},personal),p=await post('transfer-preview',{recipient:'장시간 선택 출금 '+tick,amount:3,sourceAccountId:everydaySource.id},personal),sent=await post('transfer-confirm',{id:p.id},personal);assert.deepEqual(await post('transfer-confirm',{id:p.id},personal),sent);expectedSelectedBalance-=3;assert.equal((await post('checking-detail',{id:everydaySource.id},personal)).account.balance,expectedSelectedBalance);assert.equal(before.account.balance-3,expectedSelectedBalance);report.checks.selectedAccountTransfers++;
    await approve('goal-move',{id:everydayGoal.id,accountId:everydaySource.id,amount:1,direction:'deposit'});await approve('goal-move',{id:everydayGoal.id,accountId:everydaySource.id,amount:1,direction:'withdraw'});assert.equal((await post('checking-detail',{id:everydaySource.id},personal)).account.balance,expectedSelectedBalance);assert.equal((await post('goal-detail',{id:everydayGoal.id},personal)).goal.balance,0);report.checks.goalRoundtrips++;
    const repeated=await approve('bill-sync',{connectionIds:[everydayConnection.id],month:everydayBill.billingMonth});assert.equal(repeated.count,0);assert(repeated.alreadyImported);const listing=await post('bill-connections',{},personal);assert.equal(listing.sources.length,1);assert.equal((await post('bill-source-read',{sourceId:everydayOriginal.sourceId},personal)).content,everydayOriginal.content);report.checks.billSourceReplays++;
    const events=(await post('alert-list',{},personal)).events;assert(events.length>0&&events.every(e=>e.accountId===everydaySource.id));assert((await post('alert-list',{},other)).events.every(e=>internal&&e.accountId===internalAccount.id));assert.equal((await post('bill-connections',{},other)).sources.length,0);
    if(goalAutomatic){
     const calendar=await post('financial-calendar',{},personal);assert.equal(calendar.days.reduce((n,d)=>n+d.count,0),calendar.count);assert.equal(calendar.days.reduce((n,d)=>n+d.outgoingTotal,0),calendar.outgoingTotal);
     const goal=await post('goal-detail',{id:automaticGoal.id},personal),connections=(await post('checking-detail',{id:everydaySource.id},personal)).connections;
     assert.equal(connections.groups.some(g=>g.code==='goal-auto'),goal.goal.automatic.status==='진행 중');
     assert(goal.automaticHistory.items.filter(e=>e.kind==='실행').every(e=>e.plan.accountId===everydaySource.id));report.checks.goalAutomaticCalendarReads++;
     const content=Buffer.from('Content-Type: text/plain\r\nContent-Transfer-Encoding: x-unknown\r\n\r\nINV-SYNTHETIC 99999 KRW').toString('base64');
     const rejected=await post('advice-mail',{payload:content},business,400);assert.match(rejected.error,/본문 구조나 형식이 모호/);report.checks.ambiguousMailRejections++;
    }
   }
   if(tick%100===0){const a=await post('transfer-preview',{recipient:'동시 변경 앞선 승인',amount:1},personal),stale=await post('transfer-preview',{recipient:'동시 변경 거절',amount:2},personal);await post('transfer-confirm',{id:a.id},personal);await post('transfer-confirm',{id:stale.id},personal,409);await post('financial-summary',{},business,403);report.checks.staleApprovals++;}
   const elapsed=Date.now()-started;
   for(const [fraction,label,copy] of [[.25,'quarter restart',false],[.5,'offline backup and relocation',true],[.75,'restored runtime restart',false]])if(elapsed>=duration*fraction&&!phases.has(label)){await maintenance(label,copy);phases.add(label);}
   tick++;
   if(Date.now()-snapshotAt>=60000){report.snapshots.push({at:new Date().toISOString(),iterations:tick,requests:report.requests,expectedRejections:report.expectedRejections});save();console.log(JSON.stringify(report.snapshots.at(-1)));snapshotAt=Date.now();}
   await new Promise(resolve=>setTimeout(resolve,Math.max(0,Math.min(interval-(Date.now()-tickStarted),started+duration-Date.now()))));
  }
  const before=(await post('state',{},personal)).balance,stale=await post('ai-resume',{workflowId:workflow.id,approved:true},personal);assert.equal(stale.status,'failed');assert.equal(stale.failureKind,'refresh-approval');assert.equal((await post('state',{},personal)).balance,before);
  const renewed=await post('ai-retry',{workflowId:workflow.id},personal);assert.equal(renewed.status,'awaiting');const confirmed=await post('ai-resume',{workflowId:workflow.id,approved:true},personal);assert.equal(confirmed.status,'done');assert.deepEqual(await post('ai-resume',{workflowId:workflow.id,approved:true},personal),confirmed);assert.equal((await post('state',{},personal)).balance,before-100);report.renewedApprovalAfterLongWait=true;
  if(everyday){const bills=(await post('bill-list',{},personal)).bills;assert.equal(bills.length,1);assert.equal(bills[0].status,'납부 완료');const receipt=await post('bill-receipt',{id:everydayBill.id},personal);assert.equal(receipt.sourceAccount.id,everydaySource.id);assert.equal(receipt.sourceId,everydayOriginal.sourceId);assert.equal(receipt.autoPayConsent.monthlyLimit,45000);report.everydayEvidence={billPaidOnce:true,originalBytesPreserved:true,goalHeldBalance:0,selectedAccountAlertScope:true,selectedAccountBalance:expectedSelectedBalance,sourceId:everydayOriginal.sourceId};}
  if(goalAutomatic){const goal=await post('goal-detail',{id:automaticGoal.id},personal);assert.equal(goal.goal.balance,600);assert.equal(goal.goal.automatic.status,'목표 달성 종료');assert.equal(goal.history.length,6);assert(goal.history.every(e=>e.amount===100&&e.accountId===everydaySource.id));report.goalAutomaticEvidence={heldBalance:600,runs:6,sourceAccountPreserved:true,noDuplicateOccurrences:true,forecastMatchesActual:true,historyRestored:true};}
  if(sourceSnapshot)assert.equal(digest(initial),sourceSnapshot);
  report.finishedSourceFingerprint=fingerprint();
  assert.deepEqual(report.finishedSourceFingerprint,report.sourceFingerprint,'검사 시작 뒤 소스가 바뀌었습니다. 이 결과를 새 소스의 검증으로 쓰지 마세요.');
  report.status='passed';report.passed=true;report.finishedAt=new Date().toISOString();save();console.log('PASS: '+minutes+'분 합성 혼합 업무 · '+report.requests+'요청 · '+report.restarts.length+'회 재시작/복원 · '+output);
 }catch(error){report.status='failed';report.passed=false;report.error=error.stack||String(error);report.finishedAt=new Date().toISOString();if(reportCreated)save();throw error;}
 finally{
  await server?.close();
  for(const db of ownedDatabases){const target=path.resolve(cache(db));assert.equal(path.dirname(target),path.resolve(cacheRoot));assert(/^[a-f0-9]{16}$/.test(path.basename(target)));fs.rmSync(target,{recursive:true,force:true,maxRetries:10,retryDelay:100});}
  assert.equal(path.dirname(path.resolve(directory)),path.resolve(os.tmpdir()));assert(path.basename(directory).startsWith('ongyeol-soak-'));
  fs.rmSync(directory,{recursive:true,force:true,maxRetries:10,retryDelay:100});
 }
}
main().catch(error=>{console.error(error);process.exitCode=1;});
