/* Actual existing local Ollama, synthetic owned runtime; development QA, not held-out accuracy. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {startTestServer}=require('./test-server.cjs');

async function main(){
 fs.mkdirSync('test-results',{recursive:true});
 const arg=process.argv.indexOf('--output');
 const output=arg>=0?process.argv[arg+1]:path.join('test-results','product-ai-'+Date.now()+'.json');
 assert(output&&!fs.existsSync(output),'A new result path is required.');
 const report={startedAt:new Date().toISOString(),scope:'Actual existing local Ollama; synthetic development scenarios; authoritative bank product facts and integer calculations; not independent model accuracy',responses:[],passed:false};
 const save=()=>fs.writeFileSync(output,JSON.stringify(report,null,2)+'\n');save();
 process.env.BANK_TEST_AI_MODE='local';
 let server;
 try{
  server=await startTestServer();
  let token;
  async function post(name,data={}){const r=await fetch(server.url+'/api/'+name,{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+(token||'')},body:JSON.stringify(data)});const body=await r.json();assert.equal(r.status,200,JSON.stringify(body));return body;}
  token=(await post('login',{role:'personal',password:'demo-bank'})).token;
  const status=await post('ai-status');assert(status.ready,'Existing local model must be ready.');report.model={name:status.chatModel,digest:status.chatDigest};
  const catalog=await post('product-catalog');
  const ask=async(text,parentId=null)=>{const response=await post('ai-chat',{text,parentId,requestId:crypto.randomUUID()});report.responses.push({text,response});save();assert.notEqual(response.status,'failed',response.text);assert.equal(response.ai.mode,'local');assert.equal(response.ai.modelDigest,status.chatDigest);return response;};
  const found=await ask('여행 경비를 모으려고 매달 20만 원씩 저축하고 싶어. 6개월짜리 상품 뭐가 있어?');
  assert(found.products?.length);assert(found.products.every(p=>p.kind==='installment'&&p.months===6&&p.goal==='여행'));
  assert(found.productCalculations.every(q=>q.amount===200000));
  for(const p of found.products){const original=catalog.products.find(x=>x.id===p.id);assert.deepEqual(p,original);}
  assert.equal((await post('state')).balance,3850000);
  const compared=await ask('온결 차곡 예금과 온결 한해 예금에 100만 원을 넣으면 비교해줘',found.id);
  assert.equal(compared.products.length,2);assert.deepEqual(compared.productCalculations.map(q=>q.totalPrincipal),[1000000,1000000]);
  const pending=await ask('두 번째 상품 100만 원 가입해줘',compared.id);
  assert.equal(pending.status,'awaiting');assert.equal(pending.operation,'savings-open-confirm');assert.equal(pending.proposal.contract.id,'DEMO-FIXED-12');assert.equal(pending.proposal.amount,1000000);
  assert.equal((await post('state')).balance,3850000);
  const input={workflowId:pending.id,approved:true},done=await post('ai-resume',input);
  assert.equal(done.status,'done');assert.deepEqual(await post('ai-resume',input),done);
  const state=await post('state');assert.equal(state.balance,2850000);assert.equal(state.savings.deposits.length,1);
  report.confirmed=done;
  const card=await ask('교통 카드 추천하고 2만 원 결제 혜택 알려줘');
  assert.equal(card.cardProducts.length,1);assert.equal(card.cardProducts[0].id,'CHECK-MOVE');assert.equal(card.cardBenefitQuotes[0].discountAmount,1000);
  const change=await ask('그 카드로 바꿔줘',card.id);assert.equal(change.status,'awaiting');assert.equal(change.operation,'card-product-confirm');
  assert.equal((await post('state')).card.benefits.product.id,'CHECK-BASIC');
  assert.equal((await post('ai-resume',{workflowId:change.id,approved:true})).status,'done');
  const payment=await post('card-payment-preview',{merchant:'합성 지하철',amount:20000,category:'transport'});assert.equal(payment.netAmount,19000);
  const charged=await post('card-payment-confirm',{id:payment.id});assert.equal((await post('state')).balance,2831000);
  const refund=await post('card-cancel-preview',{id:charged.id});await post('card-cancel-confirm',{id:refund.id});assert.equal((await post('state')).balance,2850000);
  const limit=await post('ai-chat',{text:'1회 20만 원 하루 50만 원 이체 한도로 변경해줘',requestId:crypto.randomUUID()});report.responses.push({text:'명시적 즉시 이체 한도 변경',response:limit});save();
  assert.equal(limit.status,'awaiting');assert.equal(limit.ai.mode,'rules');assert.equal(limit.operation,'transfer-limit-confirm');await post('ai-resume',{workflowId:limit.id,approved:true});
  const memo=await ask('홍길동에게 5만 원 이체 메모 "회비"');assert.equal(memo.status,'awaiting');assert.equal(memo.proposal.memo,'회비');
  const transferred=await post('ai-resume',{workflowId:memo.id,approved:true});assert.equal(transferred.status,'done');assert.equal((await post('receipt',{id:transferred.transferId})).memo,'회비');assert.equal((await post('state')).balance,2800000);
  report.cardDiscountRefundVerified=true;report.instantLimitApprovalVerified=true;report.transferMemoVerified=true;
  report.passed=true;report.finishedAt=new Date().toISOString();save();
  console.log('PASS: 실제 로컬 AI 상품 조건 추출·원본 조건·정수 이자·문맥 비교·가입 전 무출금·명시 승인·중복 1회 · '+output);
 }catch(error){report.error=error.message;report.finishedAt=new Date().toISOString();save();throw error;}
 finally{await server?.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
