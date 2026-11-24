/* Real Python process restarts with the same owned temporary database. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const {startTestServer}=require('./test-server.cjs');

async function main(){
  assert(!process.env.BANK_URL,'재시작 검사는 별도 임시 서버를 사용합니다.');
  const directory=fs.mkdtempSync(path.join(os.tmpdir(),'ongyeol-extended-restart-')),database=path.join(directory,'bank.sqlite');let server;
  async function post(name,data={},token='',status=200){const r=await fetch(server.url+'/api/'+name,{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify(data)});const body=await r.json();assert.equal(r.status,status,JSON.stringify(body));return body;}
  const login=async role=>(await post('login',{role,password:'demo-bank'})).token;
  try{
    server=await startTestServer({database});
    const personal=await login('personal'),business=await login('business'),admin=await login('admin'),staff=await login('staff');
    await post('alert-create',{name:'재시작 출금',kind:'large-outgoing',threshold:100},personal);
    let p=await post('transfer-preview',{recipient:'재시작 원본',amount:100},personal);const sent=await post('transfer-confirm',{id:p.id},personal);
    await post('transaction-annotate',{id:'transfer:'+sent.id,revision:0,alias:'재시작 별칭'},personal);
    const bytes=Buffer.from('Synthetic attachment retained through restarts');
    const ticket=await post('ticket',{subject:'재시작 일반 문의',attachments:[{filename:'restart.txt',mediaType:'text/plain',content:bytes.toString('base64')}]},personal);
    const attachment=(await post('state',{},personal)).tickets[0].attachments[0];
    const savingsPreview=await post('savings-open-preview',{productId:'DEMO-FIXED-6',amount:10000},personal);
    const plan=await post('work-create',{name:'재시작 기업 업무',steps:[{kind:'settlement',invoiceId:'INV-204',selection:'explicit',ids:['D-101']},{kind:'receivables-query'},{kind:'settlement-report',sourceStep:1}]},business);
    const workPreview=await post('work-preview',{id:plan.id,revision:plan.revision},business);
    await server.close();server=await startTestServer({database});
    assert.equal((await post('ledger-search',{},personal)).transactions[0].name,'재시작 별칭');
    assert.deepEqual(Buffer.from((await post('attachment-read',{id:attachment.id},staff)).content,'base64'),bytes);
    const opened=await post('savings-open-confirm',{id:savingsPreview.id},personal);
    const first=await post('work-confirm',{id:workPreview.id},business);
    const closePreview=await post('savings-close-preview',{id:opened.id},personal);
    await server.close();server=await startTestServer({database});
    assert.deepEqual(await post('savings-open-confirm',{id:savingsPreview.id},personal),opened);
    const closed=await post('savings-close-confirm',{id:closePreview.id},personal);
    assert.deepEqual(await post('savings-close-confirm',{id:closePreview.id},personal),closed);
    assert.deepEqual(await post('work-confirm',{id:workPreview.id},business),first);
    let current=await post('work-get',{id:plan.id},business);
    for(let i=0;i<2;i++){p=await post('work-preview',{id:current.id,revision:current.revision},business);current=(await post('work-confirm',{id:p.id},business)).plan;}
    assert.equal(current.status,'완료');assert.equal(current.steps[2].result.id,first.plan.steps[0].result.settlementId);
    await post('assign-ticket',{id:ticket.id,assignee:'staff-2'},admin);
    await post('attachment-read',{id:attachment.id},staff,404);
    await post('clock',{days:365},admin);
    const final=await post('state',{},personal),ledger=await post('ledger-search',{},personal);
    assert.equal(final.balance,3849900);assert.equal(final.savings.deposits.length,1);assert.equal(final.savings.deposits[0].status,'중도 해지');
    assert.equal(ledger.transactions.length,3);assert.equal(3850000-ledger.debitTotal+ledger.creditTotal,final.balance);
    assert.equal((await post('alert-list',{},personal)).events.length,2);
    assert.equal((await post('state',{},business)).settlements.length,1);
    console.log('PASS: 실제 프로세스 2회 재시작 · 예금 가입/해지 승인·기업 3단계·보고서·거래 표시·알림·첨부·재배정 권한·중복 원장 방지');
  }finally{
    await server?.close();assert.equal(path.dirname(path.resolve(directory)),path.resolve(os.tmpdir()));assert(path.basename(directory).startsWith('ongyeol-extended-restart-'));
    fs.rmSync(directory,{recursive:true,force:true,maxRetries:10,retryDelay:100});
  }
}
main().catch(error=>{console.error(error);process.exitCode=1;});
