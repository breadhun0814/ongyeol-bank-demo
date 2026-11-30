/* Creates an authentic e229 synthetic runtime, then restores it into the new source. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {createHash,randomUUID}=require('node:crypto'),{spawnSync}=require('node:child_process');
const oldRoot=path.resolve(process.argv[2]),root=path.resolve(process.argv[3]),output=path.resolve(process.argv[4]);assert(!process.env.BANK_URL&&!fs.existsSync(output));
const oldFactory=require(path.join(oldRoot,'scripts/test-server.cjs')).startTestServer,newFactory=require(path.join(root,'scripts/test-server.cjs')).startTestServer;
const fp=r=>require(path.join(r,'scripts/source-fingerprint.cjs')).fingerprint(r),oldFP=fp(oldRoot),newFP=fp(root);
assert.equal(oldFP.value,'25f1d08fb9095244e14657d822aae62342f59d22ea27efa4743655d4e2f05818');assert.equal(newFP.value,'c97c98e7519bf59e2a689609826a190ca5b2416923a0c130f41d78bcd02b1dd0');
const dir=fs.mkdtempSync(path.join(os.tmpdir(),'ongyeol-cross-version-')),source=path.join(dir,'e229.sqlite'),restored=path.join(dir,'current.sqlite'),archive=path.join(dir,'e229-runtime.zip');let server;
process.env.BANK_TEST_AI_MODE='off';const hash=p=>createHash('sha256').update(fs.readFileSync(p)).digest('hex');
const report={passed:false,startedAt:new Date().toISOString(),oldSourceFingerprint:oldFP,sourceFingerprint:newFP,scope:'Real e229 code creates a synthetic DB and rules checkpoint; actual offline CLI backup/new-path restore runs in current source on the same Windows PC. No user DB, another physical PC, real banking or independent AI accuracy.'};
const save=()=>fs.writeFileSync(output,JSON.stringify(report,null,2)+'\n');save();
async function post(n,d={},t,status=200){const r=await fetch(server.url+'/api/'+n,{method:'POST',headers:{'Content-Type':'application/json',...(t?{Authorization:'Bearer '+t}:{})},body:JSON.stringify(d)});const b=await r.json();assert.equal(r.status,status,n+': '+JSON.stringify(b));return b;}
async function approve(n,d,t){const p=await post(n+'-preview',d,t);return post(n+'-confirm',{id:p.id},t);}
function cli(folder,args){const r=spawnSync(process.env.BANK_PYTHON,[path.join(folder,'scripts/runtime-backup.py'),...args],{cwd:folder,encoding:'utf8',env:{...process.env,PYTHONIOENCODING:'utf-8'},windowsHide:true,timeout:60000});assert.equal(r.status,0,r.stdout+r.stderr);return JSON.parse(r.stdout);}
(async()=>{try{
 server=await oldFactory({database:source});const token=(await post('login',{role:'personal',password:'demo-bank'})).token,admin=(await post('login',{role:'admin',password:'demo-bank'})).token;
 const original=await approve('checking-open',{name:'이전 출금 통장'},token),target=await approve('checking-open',{name:'이전 새 연결 통장'},token);
 await approve('own-move',{fromAccountId:'DEMO-CHECKING',toAccountId:original.id,amount:100000},token);
 const deposit=await approve('savings-open',{productId:'DEMO-MONTHLY-3-COMPLETE',amount:10000,sourceAccountId:original.id},token);
 const card=await approve('extra-card-open',{name:'이전 상태 없는 카드',accountId:original.id,limit:1000},token);assert.equal(card.status,undefined);
 const charge=await approve('extra-card-pay',{id:card.id,merchant:'이전 합성 가맹점',amount:250},token);
 const first=await approve('schedule',{recipient:'이전 취소 대상',amount:100,days:2,sourceAccountId:original.id},token),second=await approve('schedule',{recipient:'이전 수정 대상',amount:100,days:2,sourceAccountId:original.id},token);
 const firstCancel=await post('cancel-preview',{scheduleId:first.id},token),secondCancel=await post('cancel-preview',{scheduleId:second.id},token);assert.equal(firstCancel.scheduleRevision,undefined);
 const pending=await post('ai-chat',{text:'홍길동에게 100원 이체',requestId:randomUUID()},token);assert.equal(pending.status,'awaiting');
 await server.close();const originalHash=hash(source);assert(cli(oldRoot,['create','--database',source,'--output',archive,'--confirm-stopped']).verified);
 assert(cli(root,['verify','--input',archive]).verified);assert(cli(root,['restore','--input',archive,'--database',restored]).restored);assert.equal(hash(source),originalHash);
 server=await newFactory({database:restored});const done=await post('ai-resume',{workflowId:pending.id,approved:true},token);assert.equal(done.status,'done');assert.deepEqual(await post('ai-resume',{workflowId:pending.id,approved:true},token),done);
 await post('cancel-confirm',{id:firstCancel.id},token);assert.equal((await post('schedule-detail',{id:first.id},token)).schedule.status,'취소 완료');
 const oldDetail=await post('savings-account-detail',{id:deposit.id},token);assert.equal(oldDetail.fundingAccountId,original.id);assert.equal(oldDetail.linkChanges.length,0);
 await approve('savings-link',{id:deposit.id,revision:oldDetail.account.revision,accountId:target.id,reason:'이전 계약의 미래 연결만 변경'},token);
 const schedule=(await post('schedule-detail',{id:second.id},token)).schedule;assert.equal(schedule.revision,1);
 const date=new Date((await post('state',{},token)).clockDate+'T12:00:00Z');date.setUTCDate(date.getUTCDate()+3);
 await approve('schedule-update',{id:second.id,revision:1,sourceAccountId:target.id,amount:200,scheduledDate:date.toISOString().slice(0,10),reason:'이전 예약 한 건 변경'},token);
 await post('cancel-confirm',{id:secondCancel.id},token,409);
 await approve('extra-card-close',{id:card.id,reason:'상태 필드 없는 이전 카드 해지'},token);await approve('card-cancel',{id:charge.id},token);
 assert.equal((await post('checking-detail',{id:original.id},token)).account.balance,90000);
 await approve('own-move',{fromAccountId:original.id,toAccountId:'DEMO-CHECKING',amount:90000},token);await approve('checking-close',{id:original.id},token);
 await approve('own-move',{fromAccountId:'DEMO-CHECKING',toAccountId:target.id,amount:30000},token);
 const nav=await post('navigation-settings',{},token);assert.equal(nav.favorites.length,0);await post('navigation-favorites',{revision:0,favorites:['schedule','products']},token);
 const projection=(await post('financial-summary',{horizon:90},token)).projection;await post('clock',{days:90},admin);
 assert.deepEqual(Object.fromEntries(projection.accountProjections.map(a=>[a.id,a.projectedBalance])),Object.fromEntries((await post('checking-list',{},token)).accounts.map(a=>[a.id,a.balance])));
 await post('clock',{days:10},admin);await server.close();server=await newFactory({database:restored});
 const final=await post('savings-account-detail',{id:deposit.id},token);assert.equal(final.account.status,'만기 지급');assert.equal(final.account.sourceAccountId,original.id);assert.equal(final.account.payoutAccount.id,target.id);assert.deepEqual(final.account.contract,deposit.contract);
 const result=await post('schedule-detail',{id:second.id},token);assert.equal(result.schedule.status,'처리 완료');assert.equal(result.originalSchedule.amount,100);assert.equal(result.changes.length,1);
 const state=await post('state',{},token);assert.equal(state.card.extraCards.find(c=>c.id===card.id).status,'해지 완료');assert.deepEqual(state.navigation.favorites,['schedule','products']);
 assert.equal(state.portfolio.totalAssets,3850000-100-200+final.account.payout.interest);assert.equal(hash(source),originalHash);assert.deepEqual(fp(oldRoot),oldFP);assert.deepEqual(fp(root),newFP);
 report.originalSyntheticSourceSHA256=originalHash;report.archiveSHA256=hash(archive);report.checks={oldCheckpointResumesOnce:true,oldUnchangedCancelStillWorks:true,oldCancelRejectedAfterEdit:true,statuslessCardClosesAndOriginalRefundWorks:true,oldSavingsAndEntriesStayOriginal:true,newServicingMatchesProjectionAndPayout:true,oldEmptySourceCanClose:true,menuDefaultsAndSavedPreferencesSurviveRestart:true};
 report.finishedSourceFingerprint=fp(root);report.finishedAt=new Date().toISOString();report.passed=true;save();console.log('PASS: 실제 e229 합성 DB/승인 백업→최신 복원·이전 취소 호환/수정 뒤 거절·상태 없는 카드 해지/환급·원 계약/원장·새 연결 납입/만기·다음 재시작');
 }catch(error){report.error=error.stack||String(error);report.finishedAt=new Date().toISOString();save();throw error;}
 finally{
  await server?.close();for(const folder of [oldRoot,root]){const cacheRoot=path.resolve(folder,'ai-cache');for(const db of [source,restored]){const cache=path.join(cacheRoot,createHash('sha256').update(path.resolve(db)).digest('hex').slice(0,16));assert.equal(path.dirname(cache),cacheRoot);assert(/^[a-f0-9]{16}$/.test(path.basename(cache)));fs.rmSync(cache,{recursive:true,force:true,maxRetries:10,retryDelay:100});}}
  assert.equal(path.dirname(dir),path.resolve(os.tmpdir()));assert(path.basename(dir).startsWith('ongyeol-cross-version-'));fs.rmSync(dir,{recursive:true,force:true,maxRetries:10,retryDelay:100});
 }
})().catch(error=>{console.error(error);process.exitCode=1;});
