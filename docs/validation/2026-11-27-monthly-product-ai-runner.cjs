const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const root=path.resolve(process.argv[2]),output=path.resolve(process.argv[3]);assert(!fs.existsSync(output));process.chdir(root);process.env.BANK_TEST_AI_MODE='local';
const {startTestServer}=require(path.join(root,'scripts/test-server.cjs')),{fingerprint}=require(path.join(root,'scripts/source-fingerprint.cjs'));
const report={passed:false,sourceFingerprint:fingerprint(root),startedAt:new Date().toISOString(),scope:'actual existing local Qwen; synthetic regression scenarios, not independent accuracy; product read versus explicit goal actions',cases:[]};const save=()=>fs.writeFileSync(output,JSON.stringify(report,null,2)+'\n');save();let server;
(async()=>{try{
 server=await startTestServer();async function post(n,d={},t){const r=await fetch(server.url+'/api/'+n,{method:'POST',headers:{'Content-Type':'application/json',...(t?{Authorization:'Bearer '+t}:{})},body:JSON.stringify(d)});const b=await r.json();assert.equal(r.status,200,JSON.stringify(b));return b;}
 const t=(await post('login',{role:'personal',password:'demo-bank'})).token,status=await post('ai-status',{},t);assert(status.ready);report.modelDigest=status.chatDigest;
 const ask=text=>post('ai-chat',{text,requestId:crypto.randomUUID()},t);
 for(const text of ['여행 목표로 매달 20만 원씩 모으려고 해. 6개월 적금 상품을 추천해줘','매달 20만 원 모으기 좋은 6개월 적금 상품 뭐가 있어?','목표저축 말고 매달 20만 원씩 모을 6개월 적금 상품 추천해줘','매달 20만 원 모으려고 하는데 6개월 적금 알려줘','매달 20만 원 모을 6개월 적금 찾아줘','여행 목표로 매달 20만 원 모을 6개월 적금 보여줘']){
  const b=await ask(text);report.cases.push({text,response:b});save();assert.equal(b.ai.mode,'local');assert.equal(b.status,'done');assert(b.products?.length);assert(b.products.every(p=>p.kind==='installment'&&p.months===6));assert(b.productCalculations.every(q=>q.amount===200000));assert(!b.operation);assert.equal((await post('state',{},t)).balance,3850000);
 }
 const interest=await ask('목표저축 이자가 얼마야');assert.equal(interest.ai.mode,'rules');assert(!interest.products?.length);assert.match(interest.text,/이자 없는 가상 보관함/);
 const initial=(await post('state',{},t)).clockDate,offset=days=>{const d=new Date(initial+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+days);return d.toISOString().slice(0,10);};
 const p=await post('goal-open-preview',{name:'여행 자금',target:100000,targetDate:offset(180)},t);const g=await post('goal-open-confirm',{id:p.id},t);
 const pending=await ask(`연결 계좌에서 여행 자금에 매달 1만 원씩 ${offset(1)}부터 2회 자동모으기 등록해줘`);assert.equal(pending.ai.mode,'rules');assert.equal(pending.status,'awaiting');assert.equal(pending.operation,'goal-auto-confirm');
 await post('ai-resume',{workflowId:pending.id,approved:false},t);assert.equal((await post('goal-detail',{id:g.id},t)).goal.automatic,null);
 const negated=await ask('연결 계좌에서 여행 자금에 매달 1만 원 자동모으기 하지마');assert.equal(negated.ai.mode,'rules');assert.equal(negated.status,'done');assert(!negated.operation);assert.equal((await post('state',{},t)).balance,3850000);
 report.explicitGoalApprovalAndNegationPreserved=true;report.goalInterestReadPreserved=true;report.finishedSourceFingerprint=fingerprint(root);assert.deepEqual(report.finishedSourceFingerprint,report.sourceFingerprint);report.passed=true;report.finishedAt=new Date().toISOString();save();console.log('PASS: 실제 Qwen의 월/목표 저축 상품 질의 6종·원본 6개월/20만원 조건·무출금, 목표 이자 조회/자동모으기 별도 승인/부정 구분');
}catch(e){report.error=e.stack||String(e);report.finishedAt=new Date().toISOString();save();throw e;}finally{await server?.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
