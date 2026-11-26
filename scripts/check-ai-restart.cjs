const assert=require('node:assert/strict');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const {startTestServer}=require('./test-server.cjs');

async function main() {
  assert(!process.env.BANK_URL,'재시작 검사는 별도 임시 서버가 필요합니다.');
  const useLocal=process.argv.includes('--local-ai');
  process.env.BANK_TEST_AI_MODE=useLocal?'local':'off';
  const directory=fs.mkdtempSync(path.join(os.tmpdir(),'ongyeol-ai-restart-'));
  const database=path.join(directory,'bank.sqlite');
  let server;
  async function post(name,data={},token='') {
    const response=await fetch(server.url+'/api/'+name,{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify(data)});
    const body=await response.json();
    assert.equal(response.status,200,JSON.stringify(body));return body;
  }
  try {
    server=await startTestServer({database});
    const token=(await post('login',{role:'personal',password:'demo-bank'})).token;
    if(useLocal)assert.equal((await post('ai-status',{},token)).ready,true,'로컬 Ollama 모델이 준비되어 있어야 합니다.');
    const workflow=await post('ai-chat',{text:'홍길동에게 100원 이체',requestId:'restart-graph-001'},token);
    assert.equal(workflow.status,'awaiting');
    assert.equal(workflow.ai.mode,useLocal?'local':'rules');
    assert.equal((await post('state',{},token)).balance,3850000);
    await server.close();
    server=await startTestServer({database});
    const pending=(await post('ai-list',{},token)).workflows[0];
    assert.equal(pending.id,workflow.id);
    assert.equal(pending.status,'awaiting');
    const result=await post('ai-resume',{workflowId:workflow.id,approved:true},token);
    assert.equal(result.status,'done');
    await server.close();
    server=await startTestServer({database});
    assert.deepEqual(await post('ai-resume',{workflowId:workflow.id,approved:true},token),result);
    assert.equal((await post('state',{},token)).balance,3849900);
    assert.equal((await post('state',{},token)).transfers.length,1);
    console.log('PASS: LangGraph 승인 대기·확정 결과를 실제 프로세스 2회 재시작 후 복구 · 이체 1회 ('+(useLocal?'실제 로컬 AI':'모델 미사용 규칙 대체')+')');
  } finally {
    await server?.close();
    assert.equal(path.dirname(path.resolve(directory)),path.resolve(os.tmpdir()));
    assert(path.basename(directory).startsWith('ongyeol-ai-restart-'));
    fs.rmSync(directory,{recursive:true,force:true,maxRetries:10,retryDelay:100});
  }
}
main().catch(error=>{console.error(error);process.exitCode=1;});
