/* Owned synthetic runtime: real CLI and server processes, no user database. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const {createHash}=require('node:crypto');
const {spawnSync}=require('node:child_process');
const {startTestServer}=require('./test-server.cjs');

async function main(){
 assert(!process.env.BANK_URL,'백업 검사는 별도 임시 서버가 필요합니다.');
 const useLocal=process.argv.includes('--local-ai');
 process.env.BANK_TEST_AI_MODE=useLocal?'local':'off';
 const root=path.resolve(__dirname,'..'),directory=fs.mkdtempSync(path.join(os.tmpdir(),'ongyeol-runtime-backup-'));
 const original=path.join(directory,'이전 합성 원장.sqlite'),restored=path.join(directory,'복원 합성 원장.sqlite'),archive=path.join(directory,'synthetic.ongyeol-runtime.zip');
 const cacheRoot=path.join(root,'ai-cache'),cache=db=>path.join(cacheRoot,createHash('sha256').update(path.resolve(db)).digest('hex').slice(0,16));
 const python=process.env.BANK_PYTHON||path.join(root,'.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python');
 let server;
 const digest=file=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');
 function sqliteContents(file){
  const digestScript='import hashlib, sqlite3, sys; from pathlib import Path; db=sqlite3.connect(Path(sys.argv[1]).as_uri()+"?mode=ro", uri=True); print(hashlib.sha256("\\n".join(db.iterdump()).encode()).hexdigest()); db.close()';
  const result=spawnSync(python,['-c',digestScript,file],{encoding:'utf-8',windowsHide:true});
  assert.equal(result.status,0,result.stderr);return result.stdout.trim();
 }
 function cli(args,exit=0){const result=spawnSync(python,['scripts/runtime-backup.py',...args],{cwd:root,encoding:'utf-8',env:{...process.env,PYTHONIOENCODING:'utf-8'},windowsHide:true});assert.equal(result.status,exit,result.stdout+result.stderr);return JSON.parse(exit?result.stderr:result.stdout);}
 async function post(name,data={},token=''){const response=await fetch(server.url+'/api/'+name,{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify(data)});const body=await response.json();assert.equal(response.status,200,JSON.stringify(body));return body;}
 async function policy(token,requestId){
  const response=await post('ai-chat',{text:'이체 출금 수취 약관',requestId},token);
  assert.equal(response.status,'done');assert.equal(response.ai.mode,'local');
  assert.equal(response.ai.retrieval.method,'hybrid');assert.equal(response.ai.retrieval.fallback,null);
  assert(response.citations.some(id=>id.startsWith('TRANSFER-04-v')));
  return response.citations;
 }
 try{
  server=await startTestServer({database:original});
  const token=(await post('login',{role:'personal',password:'demo-bank'})).token;
  let citations;
  if(useLocal){
   const models=await post('ai-status',{},token);assert(models.ready&&models.embeddingReady,'로컬 채팅·임베딩 모델이 준비되어 있어야 합니다.');
   citations=await policy(token,'offline-backup-policy-before');
  }
  const workflow=await post('ai-chat',{text:'홍길동에게 100원 이체',requestId:'offline-backup-approval'},token);assert.equal(workflow.status,'awaiting');
  assert.equal(workflow.ai.mode,useLocal?'local':'rules');
  const bytes=Buffer.from('Only synthetic attachment for runtime backup.');
  const inquiry=await post('ticket',{subject:'백업할 합성 문의',attachments:[{filename:'synthetic.txt',mediaType:'text/plain',content:bytes.toString('base64')}]},token);
  assert.match(cli(['create','--database',original,'--output',archive,'--confirm-stopped'],2).error,/종료/);assert(!fs.existsSync(archive));
  await server.close();
  const originalHash=digest(original);
  const created=cli(['create','--database',original,'--output',archive,'--confirm-stopped']);assert(created.verified&&created.hasAICache);
  assert.equal(cli(['verify','--input',archive]).archiveSHA256,digest(archive));
  assert(cli(['restore','--input',archive,'--database',restored]).restored);
  assert.equal(digest(original),originalHash);assert.notEqual(cache(original),cache(restored));
  if(useLocal){
   const collections=fs.readdirSync(path.join(cache(original),'qdrant','collection'));
   assert(collections.length>0);
   for(const collection of collections){
    const relative=path.join('qdrant','collection',collection,'storage.sqlite');
    assert.equal(sqliteContents(path.join(cache(restored),relative)),sqliteContents(path.join(cache(original),relative)));
   }
  }
  assert.match(cli(['restore','--input',archive,'--database',restored],2).error,/덮어쓰지/);
  server=await startTestServer({database:restored});
  assert((await post('ai-list',{},token)).workflows.some(item=>item.id===workflow.id&&item.status==='awaiting'));
  if(useLocal)assert.deepEqual(await policy(token,'offline-backup-policy-after'),citations);
  const ticket=(await post('state',{},token)).tickets.find(item=>item.id===inquiry.id);assert(ticket&&ticket.attachments.length===1);
  const attachment=await post('attachment-read',{id:ticket.attachments[0].id},token);assert.deepEqual(Buffer.from(attachment.content,'base64'),bytes);
  const first=await post('ai-resume',{workflowId:workflow.id,approved:true},token);assert.equal(first.status,'done');assert.deepEqual(await post('ai-resume',{workflowId:workflow.id,approved:true},token),first);
  const state=await post('state',{},token);assert.equal(state.balance,3849900);assert.equal(state.transfers.length,1);assert.equal(digest(original),originalHash);
  console.log('PASS: 실제 CLI 백업·검증·한글 새 경로 복원, 기존 세션·첨부 바이트·대기 승인, 중복 승인 1회, 실행 중 백업·기존 경로 거절 · '+(useLocal?'실제 로컬 AI·하이브리드 근거':'규칙 대체 경로'));
 }finally{
  await server?.close();
  for(const db of [original,restored]){const target=path.resolve(cache(db));assert.equal(path.dirname(target),path.resolve(cacheRoot));assert(/^[a-f0-9]{16}$/.test(path.basename(target)));fs.rmSync(target,{recursive:true,force:true,maxRetries:10,retryDelay:100});}
  assert.equal(path.dirname(path.resolve(directory)),path.resolve(os.tmpdir()));assert(path.basename(directory).startsWith('ongyeol-runtime-backup-'));
  fs.rmSync(directory,{recursive:true,force:true,maxRetries:10,retryDelay:100});
 }
}
main().catch(error=>{console.error(error);process.exitCode=1;});
