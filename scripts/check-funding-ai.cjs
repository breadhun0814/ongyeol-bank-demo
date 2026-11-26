/* Existing real local model for default-source product extraction; explicit sources use rules. */
const assert=require('node:assert/strict'),fs=require('node:fs'),{randomUUID}=require('node:crypto');
process.env.BANK_TEST_AI_MODE='local';
const {startTestServer}=require('./test-server.cjs');
async function main(){
 const server=await startTestServer();
 try{
  async function post(name,data={},token){const r=await fetch(server.url+'/api/'+name,{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify(data)});const b=await r.json();assert.equal(r.status,200,JSON.stringify(b));return b;}
  const token=(await post('login',{role:'personal',password:'demo-bank'})).token;
  async function approve(name,data){const p=await post(name+'-preview',data,token);return post(name+'-confirm',{id:p.id},token);}
  async function bind(service,accountId){const d=await post('funding-settings',{},token);return approve('funding-change',{service,accountId,revision:d.revision,reason:'실제 로컬 AI의 새 가입 기본 계좌 확인'});}
  async function ask(text){return post('ai-chat',{text,requestId:randomUUID()},token);}
  const status=await post('ai-status',{},token);assert(status.ready);
  const source=await approve('checking-open',{name:'생활비 통장'});await approve('own-move',{fromAccountId:'DEMO-CHECKING',toAccountId:source.id,amount:150000});await bind('savings',source.id);
  const pending=await ask('온결 차곡 예금 10만 원 가입해줘');assert.equal(pending.ai.mode,'local');assert.equal(pending.status,'awaiting');assert.equal(pending.proposal.sourceAccountId,source.id);
  assert.equal((await post('checking-detail',{id:source.id},token)).account.balance,150000);
  const done=await post('ai-resume',{workflowId:pending.id,approved:true},token);assert.equal(done.status,'done');assert.deepEqual(await post('ai-resume',{workflowId:pending.id,approved:true},token),done);
  assert.equal((await post('checking-detail',{id:source.id},token)).account.balance,50000);
  const changed=await ask('예적금 출금 계좌를 연결 계좌로 연결해줘');assert.equal(changed.ai.mode,'rules');assert.equal(changed.operation,'funding-change-confirm');assert.equal((await post('ai-resume',{workflowId:changed.id,approved:true},token)).status,'done');
  const explicit=await ask('생활비 통장에서 온결 차곡 예금 1만 원 가입해줘');assert.equal(explicit.ai.mode,'rules');assert.equal(explicit.proposal.sourceAccountId,source.id);assert.equal((await post('ai-resume',{workflowId:explicit.id,approved:true},token)).status,'done');
  const next=await ask('온결 차곡 예금 10만 원 가입해줘');assert.equal(next.ai.mode,'local');assert.equal(next.proposal.sourceAccountId,'DEMO-CHECKING');await post('ai-resume',{workflowId:next.id,approved:false},token);
  const state=await post('state',{},token);assert(state.savings.deposits.every(d=>d.sourceAccountId===source.id));assert.equal(state.savings.deposits.length,2);assert.equal(state.balance,3700000);assert.equal(state.checking.accounts.find(a=>a.id===source.id).balance,40000);
  const report={passed:true,scope:'same PC; synthetic owned database; actual existing Ollama for product extraction; explicit source/binding instructions use rules, not model extraction; not independent accuracy score',model:'qwen3:4b',modelDigest:status.modelDigest,defaultSavingsSourceRespected:true,newDefaultFutureOnly:true,explicitSourceUsesRules:true,duplicateApprovalDebitedOnce:true,oldContractsKeepSource:true,finalPrimaryBalance:3700000,finalSelectedBalance:40000};
  fs.mkdirSync('test-results',{recursive:true});fs.writeFileSync('test-results/funding-ai-'+Date.now()+'.json',JSON.stringify(report,null,2)+'\n');console.log('PASS: 실제 로컬 AI 상품 추출의 기본 출금 계좌·기본값 변경 후 새 승인·명시 계좌 규칙 경로·기존 계약·중복 1회');
 }finally{await server.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
