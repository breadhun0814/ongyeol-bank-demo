/* Same-PC synthetic mixed-use QA. All processes/databases/cache paths are owned here. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {createHash,randomUUID}=require('node:crypto'),{spawnSync}=require('node:child_process');
const root=path.resolve(process.argv[2]),minutes=Number(process.argv[3]),output=path.resolve(process.argv[4]);
assert(minutes>0&&minutes<=180&&!process.env.BANK_URL&&!fs.existsSync(output));process.chdir(root);
const {startTestServer}=require(path.join(root,'scripts/test-server.cjs')),{fingerprint}=require(path.join(root,'scripts/source-fingerprint.cjs'));
process.env.BANK_TEST_AI_MODE='off';
const initial=fingerprint(root);assert.equal(initial.value,'c97c98e7519bf59e2a689609826a190ca5b2416923a0c130f41d78bcd02b1dd0');
const dir=fs.mkdtempSync(path.join(os.tmpdir(),'ongyeol-services-soak-')),databases=[],frozen=[];
let database=path.join(dir,'source.sqlite'),server,token,other,admin,staff;
const started=Date.now(),deadline=started+minutes*60000,latencies=[];
const report={passed:false,startedAt:new Date(started).toISOString(),requestedMinutes:minutes,sourceFingerprint:initial,
 scope:'This Windows PC, synthetic mixed banking API/rules workflow use, owned temporary databases and actual bank restarts/offline CLI restores. Not model inference, independent human accuracy, real banking or another physical PC.',
 requests:0,expectedRejections:0,rounds:[],backups:[],restarts:0,interrupted:false};
const hash=p=>createHash('sha256').update(fs.readFileSync(p)).digest('hex');
function save(phase){report.phase=phase;report.elapsedMinutes=(Date.now()-started)/60000;fs.writeFileSync(output,JSON.stringify(report,null,2)+'\n');}
function cli(args){const r=spawnSync(process.env.BANK_PYTHON,[path.join(root,'scripts/runtime-backup.py'),...args],{cwd:root,env:{...process.env,PYTHONIOENCODING:'utf-8'},encoding:'utf8',windowsHide:true,timeout:60000});assert.equal(r.status,0,r.stdout+r.stderr);return JSON.parse(r.stdout);}
async function start(){if(!databases.includes(database))databases.push(database);server=await startTestServer({database});}
async function post(name,data={},actor=token,status=200){const t=performance.now();const response=await fetch(server.url+'/api/'+name,{method:'POST',headers:{'Content-Type':'application/json',...(actor?{Authorization:'Bearer '+actor}:{})},body:JSON.stringify(data)});const body=await response.json();latencies.push(performance.now()-t);report.requests++;assert.equal(response.status,status,name+': '+JSON.stringify(body));if(status!==200)report.expectedRejections++;return body;}
async function approve(name,data,actor=token){const p=await post(name+'-preview',data,actor);const result=await post(name+'-confirm',{id:p.id},actor);assert.deepEqual(await post(name+'-confirm',{id:p.id},actor),result);return result;}
const state=actor=>post('state',{},actor||token),savings=row=>post('savings-account-detail',{id:row.id}),schedule=row=>post('schedule-detail',{id:row.id});
async function due(days){const d=new Date((await state()).clockDate+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+days);return d.toISOString().slice(0,10);}
async function joint(){return (await state()).portfolio.totalAssets+(await state(other)).portfolio.totalAssets;}
async function balance(id){return (await post('checking-detail',{id})).account.balance;}
async function move(source,target,amount){if(amount)await approve('own-move',{fromAccountId:source,toAccountId:target,amount});}
async function backup(round){
 await server.close();const source=database,digest=hash(source),archive=path.join(dir,'backup-'+round+'.zip'),target=path.join(dir,'restored-'+round+'.sqlite');
 assert(cli(['create','--database',source,'--output',archive,'--confirm-stopped']).verified);assert(cli(['verify','--input',archive]).verified);
 assert(cli(['restore','--input',archive,'--database',target]).restored);assert.equal(hash(source),digest);frozen.push({source,digest});
 database=target;await start();report.restarts++;report.backups.push({round,at:new Date().toISOString(),archiveSHA256:hash(archive),originalSyntheticDBSHA256:digest});
}
async function round(n){
 save('round '+n);assert.deepEqual(fingerprint(root),initial);const before=await joint();
 const old=await approve('checking-open',{name:'모의 이전 '+n}),target=await approve('checking-open',{name:'모의 새 연결 '+n});
 await move('DEMO-CHECKING',old.id,11000);await move('DEMO-CHECKING',target.id,100000);
 const deposit=await approve('savings-open',{productId:'DEMO-MONTHLY-3-COMPLETE',amount:10000,sourceAccountId:old.id});
 const link=await post('ai-chat',{text:'“'+deposit.id+'” 연결 계좌를 “'+target.name+'”로 변경해줘',requestId:randomUUID()});
 assert.equal(link.status,'awaiting');assert.equal(link.ai.mode,'rules');assert.equal((await savings(deposit)).fundingAccountId,old.id);
 const nav=await post('navigation-settings');await post('navigation-favorites',{revision:nav.revision,favorites:['products','schedule','bills']});await post('navigation-visit',{menuId:'products'});
 const linked=await post('ai-resume',{workflowId:link.id,approved:true});assert.equal(linked.status,'done');assert.deepEqual(await post('ai-resume',{workflowId:link.id,approved:true}),linked);
 const card=await approve('extra-card-open',{name:'모의 추가카드 '+n,accountId:old.id,limit:1000});
 const charge=await approve('extra-card-pay',{id:card.id,merchant:'합성 매장',amount:250});
 await approve('extra-card-update',{id:card.id,name:card.name,accountId:target.id,limit:1000,locked:false});
 await approve('extra-card-close',{id:card.id,reason:'실제 사용 종료 시연'});
 await post('extra-card-pay-preview',{id:card.id,merchant:'해지 후 결제',amount:1},token,409);
 const reservation=await approve('schedule',{recipient:'합성 외부 받는분',amount:100,days:2,sourceAccountId:old.id});
 const cancellation=await post('cancel-preview',{scheduleId:reservation.id});
 const oldEdit=await post('schedule-update-preview',{id:reservation.id,revision:1,sourceAccountId:target.id,amount:300,scheduledDate:await due(4),reason:'승인하지 않을 다른 안'});
 const pending=await post('ai-chat',{text:'예약 '+reservation.id+' '+await due(3)+'에 250원 '+target.name+'에서 출금하도록 변경해줘',requestId:randomUUID()});assert.equal(pending.status,'awaiting');
 if(n===1||n%7===0)await backup(n);
 const changed=await post('ai-resume',{workflowId:pending.id,approved:true});assert.equal(changed.status,'done');assert.deepEqual(await post('ai-resume',{workflowId:pending.id,approved:true}),changed);
 await post('schedule-update-confirm',{id:oldEdit.id},token,409);await post('cancel-confirm',{id:cancellation.id},token,409);
 assert.equal((await schedule(reservation)).changes.length,1);
 const dependencies=(await post('checking-detail',{id:old.id})).connections.groups;
 assert(dependencies.some(g=>g.code==='card-refunds'));assert(!dependencies.some(g=>['savings','extra-cards','schedules'].includes(g.code)));
 if(n%2){const ticket=await approve('card-dispute',{id:charge.id,reason:'합성 결제 검토'});await post('reply',{id:ticket.id,reply:'원 결제 계좌로 환급 승인',disputeOutcome:'결제 이상 의심'},staff);await approve('dispute-refund',{id:ticket.id},staff);}
 else await approve('card-cancel',{id:charge.id});
 assert.equal(await balance(old.id),1000);await move(old.id,'DEMO-CHECKING',1000);await approve('checking-close',{id:old.id});
 const recipient=(await post('account-overview',{},other)).demoAccountNumber;
 const internal=await approve('internal-schedule',{accountNumber:recipient,sourceAccountId:'DEMO-CHECKING',amount:100,firstDate:await due(2),runs:3,memo:'고객1만 보는 메모 '+n});
 const first={id:internal.ids[0]},internalBefore=(await schedule(first)).schedule;
 await approve('schedule-update',{id:first.id,revision:internalBefore.revision,sourceAccountId:'DEMO-CHECKING',amount:200,scheduledDate:await due(1),reason:'내부 1회차만 변경'});
 await approve('schedule',{recipient:'잔액 부족 실패 시연',amount:100000000,days:4,sourceAccountId:target.id});
 const goal=await approve('goal-open',{name:'합성 목표 '+n,target:1000,targetDate:await due(180)});
 await approve('goal-move',{id:goal.id,accountId:target.id,amount:333,direction:'deposit'});
 await approve('goal-auto',{id:goal.id,revision:0,accountId:target.id,amount:100,firstDate:await due(1),remainingRuns:2,reason:'혼합 사용 자동모으기'});
 const imported=await approve('bill-import',{}),bills=(await post('bill-list')).bills;
 const bill=bills.find(b=>imported.created.includes(b.id)&&b.amount===45000)||bills.find(b=>imported.created.includes(b.id));assert(bill);
 const receipt=await approve('bill-pay',{id:bill.id,accountId:'DEMO-CHECKING',scheduledDate:null});assert.equal(receipt.amount,bill.amount);
 assert.equal((await post('navigation-settings')).favorites.length,3);
 const forecast=(await post('financial-summary',{horizon:90})).projection;assert.equal(forecast.insufficientCount,1);
 await post('clock',{days:90},admin);
 assert.deepEqual(Object.fromEntries(forecast.accountProjections.map(a=>[a.id,a.projectedBalance])),Object.fromEntries((await post('checking-list')).accounts.map(a=>[a.id,a.balance])));
 await post('clock',{days:10},admin);
 const paid=await savings(deposit);assert.equal(paid.account.status,'만기 지급');assert.equal(paid.account.sourceAccountId,old.id);assert.equal(paid.account.payoutAccount.id,target.id);assert.equal(paid.paidOccurrences,3);
 const result=await schedule(reservation);assert.equal(result.schedule.status,'처리 완료');assert.equal(result.originalSchedule.amount,100);
 for(const id of internal.ids)assert.equal((await schedule({id})).schedule.status,'처리 완료');
 const held=(await post('goal-detail',{id:goal.id})).goal;assert.equal(held.balance,533);
 await approve('goal-move',{id:goal.id,accountId:'DEMO-CHECKING',amount:held.balance,direction:'withdraw'});await approve('goal-close',{id:goal.id});
 await move(target.id,'DEMO-CHECKING',await balance(target.id));await approve('checking-close',{id:target.id});
 const after=await joint();assert.equal(after,before+paid.account.payout.interest-250-bill.amount);
 assert((await state(other)).transfers.every(t=>!String(t.memo||'').includes('고객1만')));
 for(const item of frozen)assert.equal(hash(item.source),item.digest);
 if(n%5===0){await server.close();await start();report.restarts++;assert.equal(await joint(),after);}
 report.rounds.push({round:n,at:new Date().toISOString(),mockDate:(await state()).clockDate,jointBefore:before,jointAfter:after,interest:paid.account.payout.interest,externalOutflow:250,billOutflow:bill.amount,projectionMatched:true,originalSnapshotsPreserved:true});
 save('round '+n+' passed');console.log('PASS round '+n+' · requests '+report.requests+' · restarts '+report.restarts+' · elapsed '+report.elapsedMinutes.toFixed(2)+'m');
}
(async()=>{try{
 await start();token=(await post('login',{role:'personal',password:'demo-bank'},null)).token;
 other=(await post('login',{role:'personal',username:'personal-2',password:'demo-bank'},null)).token;
 admin=(await post('login',{role:'admin',password:'demo-bank'},null)).token;staff=(await post('login',{role:'staff',password:'demo-bank'},null)).token;
 let nextRound=started,heartbeat=0;
 while(Date.now()<deadline){
  if(fs.existsSync(output+'.stop')){report.interrupted=true;break;}
  if(Date.now()>=nextRound){await round(report.rounds.length+1);nextRound+=4*60000;}
  if(Date.now()-heartbeat>=30000){await Promise.all([state(),post('navigation-settings'),post('checking-list',{},other)]);save('heartbeat');console.log('HEARTBEAT '+report.elapsedMinutes.toFixed(2)+'m · rounds '+report.rounds.length+' · requests '+report.requests);heartbeat=Date.now();}
  const delay=Math.min(15000,deadline-Date.now(),Math.max(1,nextRound-Date.now()));if(delay>0)await new Promise(resolve=>setTimeout(resolve,delay));
 }
 report.finishedSourceFingerprint=fingerprint(root);assert.deepEqual(report.finishedSourceFingerprint,initial);
 const sorted=[...latencies].sort((a,b)=>a-b);report.latencyMs={p50:sorted[Math.floor(sorted.length*.5)],p95:sorted[Math.floor(sorted.length*.95)],max:sorted.at(-1)};
 report.finishedAt=new Date().toISOString();report.passed=!report.interrupted&&Date.now()>=deadline&&report.rounds.length>0;save(report.passed?'complete':'interrupted');
 console.log((report.passed?'PASS':'PARTIAL')+' mixed services '+report.elapsedMinutes.toFixed(2)+'m · '+report.rounds.length+' rounds · '+report.requests+' requests · '+report.restarts+' restarts · '+report.backups.length+' offline restores');
 }catch(error){report.error=error.stack||String(error);report.finishedAt=new Date().toISOString();save('failed');throw error;}
 finally{
  await server?.close();const cacheRoot=path.resolve(root,'ai-cache');
  for(const db of databases){const cache=path.join(cacheRoot,createHash('sha256').update(path.resolve(db)).digest('hex').slice(0,16));assert.equal(path.dirname(cache),cacheRoot);assert(/^[a-f0-9]{16}$/.test(path.basename(cache)));fs.rmSync(cache,{recursive:true,force:true,maxRetries:10,retryDelay:100});}
  assert.equal(path.dirname(dir),path.resolve(os.tmpdir()));assert(path.basename(dir).startsWith('ongyeol-services-soak-'));fs.rmSync(dir,{recursive:true,force:true,maxRetries:10,retryDelay:100});
 }
})().catch(error=>{console.error(error);process.exitCode=1;});
