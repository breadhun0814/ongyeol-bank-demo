const assert=require('node:assert/strict');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const {startTestServer}=require('./test-server.cjs');

async function main(){
  assert(!process.env.BANK_URL,'재시작 검사는 별도 임시 서버를 사용합니다.');
  const directory=fs.mkdtempSync(path.join(os.tmpdir(),'ongyeol-work-restart-'));
  const database=path.join(directory,'bank.sqlite');let server;
  async function post(name,data={},token=''){
    const r=await fetch(server.url+'/api/'+name,{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify(data)});
    const body=await r.json();assert.equal(r.status,200,JSON.stringify(body));return body;
  }
  try{
    server=await startTestServer({database});
    const token=(await post('login',{role:'personal',password:'demo-bank'})).token;
    const admin=(await post('login',{role:'admin',password:'demo-bank'})).token;
    const plan=await post('work-create',{name:'재시작 계획',steps:[{kind:'transfer',recipient:'복구 고객',amount:100},{kind:'card',locked:true}]},token);
    const preview=await post('work-preview',{id:plan.id,revision:plan.revision},token);
    const state=await post('state',{},token),first=new Date(state.clockDate+'T12:00:00Z');first.setUTCDate(first.getUTCDate()+1);
    const repeat=await post('recurring-preview',{recipient:'복구 반복',amount:10,unit:'day',interval:1,firstDate:first.toISOString().slice(0,10),remainingRuns:2},token);
    const registered=await post('recurring-confirm',{id:repeat.id},token);
    await server.close();server=await startTestServer({database});
    const restored=await post('work-get',{id:plan.id},token);
    assert.equal(restored.pendingPreview.id,preview.id);
    const confirmed=await post('work-confirm',{id:preview.id},token);
    await post('clock',{days:1},admin);
    await server.close();server=await startTestServer({database});
    assert.deepEqual(await post('work-confirm',{id:preview.id},token),confirmed);
    const next=await post('work-preview',{id:plan.id,revision:confirmed.plan.revision},token);
    const completed=await post('work-confirm',{id:next.id},token);assert.equal(completed.plan.status,'완료');
    await post('clock',{days:1},admin);
    const history=await post('recurring-history',{planId:registered.id},token);
    assert.equal(history.executions.length,2);assert.equal(history.plan.status,'완료');
    const final=await post('state',{},token);
    assert.equal(final.balance,3849880);assert.equal(final.transfers.length,3);assert.equal(final.locked,true);
    console.log('PASS: 실제 Python 프로세스 2회 재시작 · 업무 승인·완료 단계·반복 회차 유지 · 중복 확정 없이 3건 이체');
  }finally{
    await server?.close();
    assert.equal(path.dirname(path.resolve(directory)),path.resolve(os.tmpdir()));assert(path.basename(directory).startsWith('ongyeol-work-restart-'));
    fs.rmSync(directory,{recursive:true,force:true,maxRetries:10,retryDelay:100});
  }
}
main().catch(error=>{console.error(error);process.exitCode=1;});
