const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const root=path.resolve(process.argv[2]),output=path.resolve(process.argv[3]);assert(!fs.existsSync(output)&&!process.env.BANK_URL);process.chdir(root);
const {startTestServer}=require(path.join(root,'scripts/test-server.cjs')),{fingerprint}=require(path.join(root,'scripts/source-fingerprint.cjs'));
const report={passed:false,startedAt:new Date().toISOString(),sourceFingerprint:fingerprint(root),scope:'Same-PC owned synthetic customer2 workflow; user1 remains unchanged while admin advances both owners clock/refunds. Not real users, real banking or model inference.'};
assert.equal(report.sourceFingerprint.value,'c97c98e7519bf59e2a689609826a190ca5b2416923a0c130f41d78bcd02b1dd0');const save=()=>fs.writeFileSync(output,JSON.stringify(report,null,2)+'\n');save();
(async()=>{let server;try{
 server=await startTestServer();async function post(n,d={},t,status=200){const r=await fetch(server.url+'/api/'+n,{method:'POST',headers:{'Content-Type':'application/json',...(t?{Authorization:'Bearer '+t}:{})},body:JSON.stringify(d)});const b=await r.json();assert.equal(r.status,status,n+': '+JSON.stringify(b));return b;}
 const a=(await post('login',{role:'personal',password:'demo-bank'})).token,b=(await post('login',{role:'personal',username:'personal-2',password:'demo-bank'})).token,admin=(await post('login',{role:'admin',password:'demo-bank'})).token;
 const beforeA=await post('state',{},a),beforeB=await post('state',{},b);
 async function approve(n,d,t=b){const p=await post(n+'-preview',d,t),done=await post(n+'-confirm',{id:p.id},t);assert.deepEqual(await post(n+'-confirm',{id:p.id},t),done);return done;}
 const target=await approve('checking-open',{name:'고객2 새 연결'});await approve('own-move',{fromAccountId:'DEMO-CHECKING',toAccountId:target.id,amount:30000});
 const deposit=await approve('savings-open',{productId:'DEMO-MONTHLY-3-COMPLETE',amount:10000});await approve('savings-link',{id:deposit.id,revision:deposit.revision,accountId:target.id,reason:'고객2 미래 연결'});
 const reservation=await approve('schedule',{recipient:'고객2 합성 받는분',amount:100,days:1}),cancel=await post('cancel-preview',{scheduleId:reservation.id},b);
 const date=new Date(beforeB.clockDate+'T12:00:00Z');date.setUTCDate(date.getUTCDate()+3);
 await approve('schedule-update',{id:reservation.id,revision:1,sourceAccountId:target.id,amount:200,scheduledDate:date.toISOString().slice(0,10),reason:'고객2 예약 변경'});await post('cancel-confirm',{id:cancel.id},b,409);
 const card=await approve('extra-card-open',{name:'고객2 추가카드',accountId:'DEMO-CHECKING',limit:1000}),charge=await approve('extra-card-pay',{id:card.id,merchant:'고객2 합성 결제',amount:250});
 await approve('extra-card-close',{id:card.id,reason:'고객2 카드 해지'});const ticket=await approve('card-dispute',{id:charge.id,reason:'고객2 결제 검토'});
 await post('reply',{id:ticket.id,reply:'고객2 원 결제 계좌 환급 검토',disputeOutcome:'결제 이상 의심'},admin);await approve('dispute-refund',{id:ticket.id},admin);
 await post('navigation-favorites',{revision:0,favorites:['products','schedule']},b);
 const forecast=(await post('financial-summary',{horizon:90},b)).projection;await post('clock',{days:90},admin);
 assert.deepEqual(Object.fromEntries(forecast.accountProjections.map(x=>[x.id,x.projectedBalance])),Object.fromEntries((await post('checking-list',{},b)).accounts.map(x=>[x.id,x.balance])));
 await post('clock',{days:10},admin);const finalA=await post('state',{},a),finalB=await post('state',{},b),paid=await post('savings-account-detail',{id:deposit.id},b);
 assert.equal(paid.account.payoutAccount.id,target.id);assert.equal(paid.paidOccurrences,3);assert.equal(finalB.portfolio.totalAssets,beforeB.portfolio.totalAssets-200+paid.account.payout.interest);
 assert.equal(finalB.card.extraCards.find(x=>x.id===card.id).status,'해지 완료');assert.deepEqual(finalB.navigation.favorites,['products','schedule']);
 assert.equal(finalA.balance,beforeA.balance);assert.deepEqual(finalA.portfolio,beforeA.portfolio);assert.equal(finalA.card.extraCards.length,0);assert.equal(finalA.savings.deposits.length,0);assert.equal(finalA.navigation.favorites.length,0);
 await post('savings-account-detail',{id:deposit.id},a,404);await post('schedule-detail',{id:reservation.id},a,404);
 report.checks={customer2FutureLinkAndMaturity:true,customer2ScheduleAndStaleCancel:true,adminRefundToCustomer2OriginalAccountOnce:true,customer1CashAssetsCardsContractsAndPreferencesUnchanged:true,foreignDetailsRejected:true,projectionMatches:true};report.finishedSourceFingerprint=fingerprint(root);assert.deepEqual(report.sourceFingerprint,report.finishedSourceFingerprint);report.finishedAt=new Date().toISOString();report.passed=true;save();console.log('PASS: 고객2 연결/납입/만기·예약 수정·해지 카드 관리자 원 계좌 환급·즐겨찾기·고객1 자산/기록 분리·예측 일치');
 }catch(error){report.error=error.stack||String(error);report.finishedAt=new Date().toISOString();save();throw error;}
 finally{await server?.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
