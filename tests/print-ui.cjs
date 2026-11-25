const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {chromium}=require(process.env.BANK_PLAYWRIGHT||'@playwright/test');
const {startTestServer}=require('../scripts/test-server.cjs');

async function main(){const server=await startTestServer();let browser;
 try{
  browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});
  const page=await browser.newPage({baseURL:server.url,viewport:{width:1440,height:1000}});page.setDefaultTimeout(15000);
  const errors=[];page.on('pageerror',error=>errors.push(error.message));
  const token=(await(await page.request.post('/api/login',{data:{role:'business',password:'demo-bank'}})).json()).token;
  const post=async(name,data={})=>{const response=await page.request.post('/api/'+name,{data,headers:{Authorization:'Bearer '+token}});assert.equal(response.status(),200,await response.text());return response.json();};
  const ids=Array.from({length:10},(_,index)=>'INV-PRINT'+String(index+1).padStart(2,'0')),payer='합성 인쇄 검토 기업';
  for(const invoiceId of ids){const p=await post('invoice-preview',{invoiceId,customer:payer,amount:1000,due:'2026-12-31'});await post('invoice-confirm',{id:p.id});}
  const source='가상 송금 안내 원문 · 출력 확인용. '.repeat(15)+'\n청구서 번호\t배분액(원)\n'+ids.map(id=>id+'\t500').join('\n'),analysis=await post('advice-analyze',{text:source});assert(analysis.canApply);
  const p=await post('deposit-preview',{payer,amount:5000,receivedDate:new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date()),remittanceAdvice:source,reviewedAdviceLines:ids.map(id=>id+'=500').join('\n'),adviceSourceSHA256:analysis.sourceSHA256}),deposit=await post('deposit-confirm',{id:p.id}),batch=await post('advice-match-preview',{id:deposit.id});await post('batch-match-confirm',{id:batch.id});
  const stateBefore=await post('state'),report=stateBefore.settlements.find(row=>row.invoiceId===ids[0]);
  await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await page.locator('#role').selectOption('business');await page.getByRole('heading',{name:'기업 입금 대조',exact:true}).waitFor();
  await page.locator('[data-action="page:'+report.id+'"]').first().click();await page.getByRole('heading',{name:'가상 정산 보고서',exact:true}).waitFor();
  const outline=await page.locator('.receipt').textContent();assert(outline.indexOf('포함 입금')<outline.indexOf('가상 송금 안내 원문'),'settlement summary precedes source appendix');
  await page.getByLabel('이 확정을 정정할 사유',{exact:true}).fill('미확정 수정 내용을 출력하지 않음');await page.getByRole('button',{name:'정산 정정 미리보기',exact:true}).click();await page.getByRole('heading',{name:'정정 후 영향을 확인해 주세요',exact:true}).waitFor();
  const details=page.locator('.receipt details');await details.first().locator(':scope > summary').click();await details.nth(1).locator(':scope > summary').click();
  const initialDetails=await details.evaluateAll(items=>items.map(item=>item.open));assert(initialDetails.some(Boolean)&&initialDetails.some(open=>!open));
  await page.evaluate(()=>{
   window.__printChecks=[];
   window.addEventListener('beforeprint',()=>window.__printChecks.push({allOpen:[...document.querySelectorAll('.receipt details')].every(item=>item.open),proofs:document.querySelectorAll('.receipt .advice-proof-item').length,formHidden:getComputedStyle(document.querySelector('.receipt form')).display==='none',pendingHidden:getComputedStyle(document.querySelector('.receipt form + .approval-card')).display==='none',bodyOverflow:getComputedStyle(document.body).overflow,background:getComputedStyle(document.documentElement).backgroundColor,hasLastInvoice:document.querySelector('.receipt').innerText.includes('INV-PRINT10')}));
  });
  fs.mkdirSync('test-results',{recursive:true});
  async function pdf(name){await page.emulateMedia({media:'print'});const data=await page.pdf({path:path.join('test-results',name),format:'A4',printBackground:true});await page.emulateMedia({media:'screen'});assert.equal(data.subarray(0,5).toString(),'%PDF-');assert(data.length>10000);assert((data.toString('latin1').match(/\/Type \/Page\b/g)||[]).length>=2,'all source evidence makes this multi-page');assert.deepEqual(await details.evaluateAll(items=>items.map(item=>item.open)),initialDetails);}
  await pdf('print-report-desktop.pdf');
  assert.equal(await page.getByRole('heading',{name:'정정 후 영향을 확인해 주세요',exact:true}).isVisible(),true);
  assert(!(await post('state')).settlements.find(row=>row.id===report.id).reversedBy,'printing cannot confirm correction');
  await page.setViewportSize({width:390,height:844});await page.getByRole('button',{name:'AI 챗봇',exact:true}).click();await page.getByRole('dialog',{name:'온결 AI 상담',exact:true}).waitFor();await page.getByLabel('메시지',{exact:true}).fill('인쇄 뒤에도 남을 합성 작성문');
  await pdf('print-report-mobile-modal.pdf');await page.getByRole('dialog',{name:'온결 AI 상담',exact:true}).waitFor();assert.equal(await page.getByLabel('메시지',{exact:true}).inputValue(),'인쇄 뒤에도 남을 합성 작성문');
  const checks=await page.evaluate(()=>window.__printChecks);fs.writeFileSync('test-results/print-ui-results.json',JSON.stringify({passed:false,phase:'checking',checks},null,2)+'\n');assert.equal(checks.length,2);for(const check of checks){assert(check.allOpen&&check.proofs===10&&check.formHidden&&check.pendingHidden&&check.hasLastInvoice,JSON.stringify(check));assert.equal(check.bodyOverflow,'visible');assert.equal(check.background,'rgb(255, 255, 255)');}
  assert.deepEqual(errors,[]);fs.writeFileSync('test-results/print-ui-results.json',JSON.stringify({passed:true,pdfFiles:['print-report-desktop.pdf','print-report-mobile-modal.pdf'],checks,scope:'synthetic source; actual Chromium PDF; native print dialog not operated'},null,2)+'\n');
  console.log('PASS: 실제 Chrome 다중 페이지 PDF·원문 근거 10건·머리글 자동 펼침, 미확정 정정 제외, 인쇄 후 펼침/모바일 상담 상태 복구');
 }finally{await browser?.close();await server.close();}}
main().catch(error=>{console.error(error);process.exitCode=1;});
