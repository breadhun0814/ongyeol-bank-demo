/* Actual local model extraction with a revised catalogue; server facts remain authoritative. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {randomUUID}=require('node:crypto');
process.env.BANK_TEST_AI_MODE='local';
const {startTestServer}=require('./test-server.cjs');
async function main(){
 const server=await startTestServer();
 try{
  async function post(name,data={},token){const r=await fetch(server.url+'/api/'+name,{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify(data)});const result=await r.json();assert.equal(r.status,200,JSON.stringify(result));return result;}
  const admin=(await post('login',{role:'admin',password:'demo-bank'})).token,token=(await post('login',{role:'personal',password:'demo-bank'})).token;
  const status=await post('ai-status',{},token);assert(status.ready,'The real local model must be available.');
  const today=(await post('state',{},token)).clockDate;
  async function approve(name,data,auth=token){const p=await post(name+'-preview',data,auth);return post(name+'-confirm',{id:p.id},auth);}
  async function ask(text){return post('ai-chat',{text,requestId:randomUUID()},token);}
  const original=await approve('savings-open',{productId:'DEMO-FIXED-6',amount:100000});
  await approve('product-revision',{family:'savings',productId:'DEMO-FIXED-6',registryRevision:0,effectiveDate:today,availableForNew:true,reason:'실제 로컬 AI 신규 조건 확인',savings:{annualBps:450,earlyBps:50,minimum:10000,maximum:10000000}},admin);
  const answer=await ask('온결 차곡 예금에 10만 원을 맡기면 금리와 이자가 얼마야?');assert.equal(answer.ai.mode,'local');
  assert.equal(answer.products[0].version,2);assert.equal(answer.products[0].annualBps,450);assert(answer.productCalculations[0].baseInterest>0);
  const pending=await ask('온결 차곡 예금 10만 원 가입해줘');assert.equal(pending.status,'awaiting');assert.equal(pending.proposal.contract.version,2);
  assert.equal((await post('state',{},token)).balance,3750000);
  const done=await post('ai-resume',{workflowId:pending.id,approved:true},token);assert.equal(done.status,'done');assert.deepEqual(await post('ai-resume',{workflowId:pending.id,approved:true},token),done);
  assert.equal((await post('savings-account-detail',{id:original.id},token)).account.contract.version,1);
  await approve('card-product',{productId:'CHECK-DAILY'});
  await approve('product-revision',{family:'card',productId:'CHECK-DAILY',registryRevision:1,effectiveDate:today,availableForNew:true,reason:'카드 신규/기존 조건 구분',card:{rateBps:500,monthlyCap:10000,minimumPayment:1000,categories:['food','living']}},admin);
  const current=await ask('내 카드로 식비 10만 원 결제하면 할인 혜택 알려줘');assert.equal(current.ai.mode,'local');assert.equal(current.cardBenefitQuotes[0].discountAmount,2000);assert.equal(current.cardProducts[0].version,1);
  const catalog=await ask('온결 데일리 체크 식비 10만 원 결제 혜택 알려줘');assert.equal(catalog.ai.mode,'local');assert.equal(catalog.cardBenefitQuotes[0].discountAmount,5000);assert.equal(catalog.cardProducts[0].version,2);
  const result={passed:true,scope:'same PC; synthetic data; actual existing Ollama extraction; server catalogue/interest/discount and explicit approval; no independent accuracy score',model:status.chatModel,modelDigest:status.chatDigest,
   revisedSavingsVersion:2,revisedSavingsBps:450,originalSavingsVersion:1,existingCardVersion:1,existingCardDiscount:2000,newCardVersion:2,newCardDiscount:5000,duplicateApprovalDebitedOnce:true};
  fs.mkdirSync('test-results',{recursive:true});fs.writeFileSync('test-results/product-revision-ai-'+Date.now()+'.json',JSON.stringify(result,null,2)+'\n');
  console.log('PASS: 실제 로컬 AI의 개정 예금 조회·이자·승인 가입·중복 1회, 기존 계약/카드와 신규 카드 조건 분리');
 }finally{await server.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
