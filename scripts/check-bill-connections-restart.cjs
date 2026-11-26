/* A source file and collection consent survive real restarts and offline Unicode restore. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {createHash,randomUUID}=require('node:crypto'),{spawnSync}=require('node:child_process');
const {startTestServer}=require('./test-server.cjs');
async function main(){
 assert(!process.env.BANK_URL,'This test owns its temporary database/server.');
 const root=path.resolve(__dirname,'..'),directory=fs.mkdtempSync(path.join(os.tmpdir(),'ongyeol-bill-connections-'));
 const original=path.join(directory,'이전 고지서.sqlite'),restored=path.join(directory,'복원 청구 원장.sqlite'),archive=path.join(directory,'납부 원장.zip');
 const python=process.env.BANK_PYTHON||path.join(root,'.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python');let server;
 const hash=file=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');
 function cli(args){const r=spawnSync(python,['scripts/runtime-backup.py',...args],{cwd:root,env:{...process.env,PYTHONIOENCODING:'utf-8'},encoding:'utf8',windowsHide:true});assert.equal(r.status,0,r.stdout+r.stderr);return JSON.parse(r.stdout);}
 async function post(name,data={},token,expected=200){const r=await fetch(server.url+'/api/'+name,{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify(data)});const b=await r.json();assert.equal(r.status,expected,JSON.stringify(b));return b;}
 async function approve(name,data,token){const p=await post(name+'-preview',data,token),result=await post(name+'-confirm',{id:p.id},token);assert.deepEqual(await post(name+'-confirm',{id:p.id},token),result);return result;}
 async function ask(text,token){return post('ai-chat',{text,requestId:randomUUID()},token);}
 try{
  server=await startTestServer({database:original});
  const token=(await post('login',{role:'personal',password:'demo-bank'})).token,other=(await post('login',{role:'personal',username:'personal-2',password:'demo-bank'})).token,admin=(await post('login',{role:'admin',password:'demo-bank'})).token;
  const account=await approve('checking-open',{name:'요금 출금 통장'},token);await approve('own-move',{fromAccountId:'DEMO-CHECKING',toAccountId:account.id,amount:200000},token);
  async function connect(billerId,alias,automatic){const registry=await post('bill-connections',{},token);return (await approve('bill-connection-open',{billerId,customerNumber:'DEMO-'+billerId,alias,accountId:account.id,automatic,monthlyLimit:50000,registryRevision:registry.registryRevision,reason:'재시작 검사의 명시 가상 동의'},token)).connection;}
  const electric=await connect('ELECTRIC','우리 집 전기',true),telecom=await connect('TELECOM','우리 집 통신',false),water=await connect('WATER','우리 집 수도',true);
  const template=await post('bill-csv-template',{},token),raw=Buffer.from(template.content,'base64');const imported=await approve('bill-csv',{filename:template.filename,content:template.content},token);assert.equal(imported.count,3);assert.equal(imported.autoReserved,2);
  let bills=(await post('bill-list',{},token)).bills;const telecomBill=bills.find(b=>b.connectionId===telecom.id),waterBill=bills.find(b=>b.connectionId===water.id);
  const oldManual=await post('bill-pay-preview',{id:telecomBill.id,accountId:account.id},token);
  const stopElectric=await ask('우리 집 전기 자동 납부 꺼줘',token);assert.equal(stopElectric.status,'awaiting');assert.equal(stopElectric.ai.mode,'rules');
  await server.close();server=await startTestServer({database:original});
  assert.deepEqual(Buffer.from((await post('bill-source-read',{sourceId:imported.sourceId},token)).content,'base64'),raw);
  const stopped=await post('ai-resume',{workflowId:stopElectric.id,approved:true},token);assert.equal(stopped.status,'done');assert.deepEqual(await post('ai-resume',{workflowId:stopElectric.id,approved:true},token),stopped);
  await post('bill-pay-confirm',{id:oldManual.id},token,409);
  const manual=await approve('bill-pay',{id:telecomBill.id,accountId:account.id},token);assert.equal(manual.sourceId,imported.sourceId);assert.equal(manual.reservationKind,'manual');assert.equal(manual.autoPayConsent,null);
  const stopWater=await ask('우리 집 수도 자동 납부 꺼줘',token);assert.equal(stopWater.proposal.cancelReservations.length,1);
  const forecast=(await post('financial-summary',{horizon:30},token)).projection;assert.equal(forecast.accountProjections.find(a=>a.id===account.id).projectedBalance,127000);
  await server.close();server=null;const originalHash=hash(original);assert.equal(cli(['create','--database',original,'--output',archive,'--confirm-stopped']).verified,true);assert.equal(cli(['verify','--input',archive]).verified,true);cli(['restore','--input',archive,'--database',restored]);
  server=await startTestServer({database:restored});assert.deepEqual(await post('ai-resume',{workflowId:stopElectric.id,approved:true},token),stopped);
  const source=await post('bill-source-read',{sourceId:imported.sourceId},token);assert.deepEqual(Buffer.from(source.content,'base64'),raw);assert.equal(source.sourceId,createHash('sha256').update(raw).digest('hex'));await post('bill-source-read',{sourceId:imported.sourceId},other,404);
  const now=(await post('state',{},token)).clockDate,days=Math.round((Date.parse(waterBill.dueDate+'T12:00:00Z')-Date.parse(now+'T12:00:00Z'))/86400000);await post('clock',{days},admin);
  const waterReceipt=await post('bill-receipt',{id:waterBill.id},token);assert.equal(waterReceipt.sourceAccount.id,account.id);assert.equal(waterReceipt.autoPayConsent.monthlyLimit,50000);assert.equal(waterReceipt.reservationKind,'automatic');
  const stale=await post('ai-resume',{workflowId:stopWater.id,approved:true},token);assert.equal(stale.status,'failed');assert.equal(stale.failureKind,'refresh-approval');const retried=await post('ai-retry',{workflowId:stopWater.id},token);assert.equal(retried.status,'awaiting');assert.equal(retried.proposal.cancelReservations.length,0);assert.equal((await post('ai-resume',{workflowId:stopWater.id,approved:true},token)).status,'done');
  await server.close();server=await startTestServer({database:restored});
  const current=await post('state',{},token);assert.equal(current.checking.accounts.find(a=>a.id===account.id).balance,127000);assert.equal(current.balance,3650000);assert.equal(current.checking.totalBalance,forecast.projectedCheckingTotal);assert.equal((await post('ledger-search',{kind:'bill'},token)).transactions.length,2);
  bills=(await post('bill-list',{},token)).bills;assert.equal(bills.length,3);assert.equal(bills.find(b=>b.connectionId===electric.id).status,'미납');assert.equal((await post('state',{},other)).checking.totalBalance,3850000);assert.equal(hash(original),originalHash);
  const duplicate=await approve('bill-csv',{filename:template.filename,content:template.content},token);assert.equal(duplicate.count,0);assert.equal((await post('bill-list',{},token)).bills.length,3);assert.equal((await post('checking-detail',{id:account.id},token)).account.balance,127000);
  const report={passed:true,scope:'same Windows PC; synthetic owned runtime; rules billing tools; no real biller call/model extraction; not another physical PC',restarts:3,offlineUnicodeRestore:true,originalDatabaseByteHashPreserved:true,sourceBytesAndHashPreserved:true,otherCustomerSourceDenied:true,consentRevocationCancelledOnlyPending:true,staleManualApprovalRejected:true,freshManualApprovalPaidOnce:true,automaticConsentContractPreserved:true,staleAIStopRequiredNewApproval:true,paidInvoiceNotRefundedByConsentStop:true,duplicateCSVNotRebooked:true,projectionMatchesExecution:true,finalSelectedBalance:127000,finalPrimaryBalance:3650000,billCount:3,paidCount:2};
  fs.mkdirSync(path.join(root,'test-results'),{recursive:true});fs.writeFileSync(path.join(root,'test-results','bill-connections-restart-'+Date.now()+'.json'),JSON.stringify(report,null,2)+'\n');console.log('PASS: 청구서 원본·자동 동의·명시 철회·수동 재승인·예약 실행·원 계좌·중복 방지·3회 재시작/한글 백업 복원·고객 분리·예측 일치');
 }finally{
  await server?.close();const cacheRoot=path.resolve(root,'ai-cache');
  for(const db of [original,restored]){const target=path.resolve(cacheRoot,createHash('sha256').update(path.resolve(db)).digest('hex').slice(0,16));assert.equal(path.dirname(target),cacheRoot);assert(/^[a-f0-9]{16}$/.test(path.basename(target)));fs.rmSync(target,{recursive:true,force:true,maxRetries:10,retryDelay:100});}
  assert.equal(path.dirname(path.resolve(directory)),path.resolve(os.tmpdir()));assert(path.basename(directory).startsWith('ongyeol-bill-connections-'));fs.rmSync(directory,{recursive:true,force:true,maxRetries:10,retryDelay:100});
 }
}
main().catch(e=>{console.error(e);process.exitCode=1;});
