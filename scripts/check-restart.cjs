const assert=require('node:assert/strict');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const {startTestServer}=require('./test-server.cjs');

async function main() {
  assert(!process.env.BANK_URL,'재시작 검사는 별도 임시 서버를 사용합니다. BANK_URL을 해제해 주세요.');
  const directory=fs.mkdtempSync(path.join(os.tmpdir(),'ongyeol-restart-'));
  const database=path.join(directory,'bank.sqlite');
  let server;
  async function post(name,data={},token='',key) {
    const response=await fetch(server.url+'/api/'+name,{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token,...(key?{'Idempotency-Key':key}:{})},body:JSON.stringify(data)});
    const body=await response.json();
    assert.equal(response.status,200,JSON.stringify(body));
    return body;
  }
  try {
    server=await startTestServer({database});
    const token=(await post('login',{role:'personal',password:'demo-bank'})).token;
    const proposal=await post('transfer-preview',{recipient:'재시작 검증',amount:100},token);
    await server.close();
    server=await startTestServer({database});
    const result=await post('transfer-confirm',{id:proposal.id},token,'restart-once');
    await server.close();
    server=await startTestServer({database});
    assert.deepEqual(await post('transfer-confirm',{id:proposal.id},token,'restart-once'),result);
    const state=await post('state',{},token);
    assert.equal(state.balance,3849900);
    assert.equal(state.transfers.length,1);
    console.log('PASS: 실제 Python 프로세스 2회 재시작 · 세션/미리보기/확정 결과 유지 · 이체 1회');
  } finally {
    await server?.close();
    assert.equal(path.dirname(path.resolve(directory)),path.resolve(os.tmpdir()));
    assert(path.basename(directory).startsWith('ongyeol-restart-'));
    fs.rmSync(directory,{recursive:true,force:true,maxRetries:10,retryDelay:100});
  }
}
main().catch(error=>{console.error(error);process.exitCode=1;});
