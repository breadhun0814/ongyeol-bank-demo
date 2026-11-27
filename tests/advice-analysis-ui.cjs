const assert=require('node:assert/strict');
const {chromium}=require(process.env.BANK_PLAYWRIGHT||'@playwright/test');
const {mkdirSync}=require('node:fs');
const {startTestServer}=require('../scripts/test-server.cjs');

async function main(){
 const server=await startTestServer();let browser;
 try{
  browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});
  const page=await browser.newPage({baseURL:server.url,viewport:{width:1440,height:1050}});page.setDefaultTimeout(15000);
  const errors=[];page.on('pageerror',error=>{errors.push(error.message);console.error('PAGE ERROR:',error.message);});
  const login=await page.request.post('/api/login',{data:{role:'business',password:'demo-bank'}}),token=(await login.json()).token;
  async function post(name,data={}){const response=await page.request.post('/api/'+name,{data,headers:{Authorization:'Bearer '+token}});assert.equal(response.status(),200,await response.text());return response.json();}
  async function click(name){await page.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});}
  for(const invoiceId of ['INV-PROOF1','INV-PROOF2']){const proposal=await post('invoice-preview',{invoiceId,customer:'합성 표 거래처',amount:1000,due:'2026-12-31'});await post('invoice-confirm',{id:proposal.id});}
  await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await page.locator('#role').selectOption('business');
  await page.getByRole('heading',{name:'기업 입금 대조',exact:true}).waitFor();await click('청구서·입금 등록');
  const source='📨 가상 송금 안내 <img src=x onerror="window.__adviceInjected=1">\n청구서 번호\t이번 배분액(원)\t누적 배분액\t메모\nINV-PROOF1\t500\t1000\t"오전 확인\n두 번째 줄"\nINV-PROOF2\t700\t1000\t검토\n합계\t1200\t2000\t확인';
  const deposit=page.locator('form[data-form="deposit"]');
  const originalText=deposit.getByLabel('가상 송금 안내 (선택)',{exact:true});
  await originalText.fill(source);
  await deposit.getByText('로컬 메일 파일에서 원문 가져오기',{exact:true}).click();
  const eml=deposit.getByLabel('송금 안내 EML 파일',{exact:true});
  const segments=['Subject: Synthetic remittance','MIME-Version: 1.0','Content-Type: multipart/mixed; boundary="demo"','','--demo',
    'Content-Type: text/plain','','INV-PROOF1 500 KRW','--demo','Content-Type: text/plain','SECOND_PART','','INV-PROOF2 700 KRW','--demo--',''];
  const mail=attachment=>Buffer.from(segments.flatMap(line=>line==='SECOND_PART'?(attachment?['Content-Disposition: attachment; filename="copy.txt"']:[]):[line]).join('\r\n'));
  await eml.setInputFiles({name:'두-본문.eml',mimeType:'message/rfc822',buffer:mail(false)});
  await deposit.getByRole('button',{name:'메일 본문 가져오기',exact:true}).click();
  await page.locator('#notice').getByText(/일반 텍스트 본문이 여러 개/).waitFor();
  assert.equal(await originalText.inputValue(),source);
  await eml.setInputFiles({name:'본문과-첨부.eml',mimeType:'message/rfc822',buffer:mail(true)});
  await click('메일 본문 가져오기');
  assert.equal(await originalText.inputValue(),'INV-PROOF1 500 KRW');
  async function fill(){const form=page.locator('form[data-form="deposit"]');await form.getByLabel('입금자',{exact:true}).fill('합성 표 거래처');await form.getByLabel('입금 금액 (원)',{exact:true}).fill('1500');await form.getByLabel('가상 송금 안내 (선택)',{exact:true}).fill(source);await form.getByText('원문의 배분 항목 직접 입력',{exact:true}).click();await click('원문에서 배분 후보 찾기');return form;}
  let form=await fill();let proof=form.locator('[data-advice-proof]');
  assert.equal(await form.getByLabel('검토한 배분 항목',{exact:true}).inputValue(),'INV-PROOF1=500\nINV-PROOF2=700');
  assert.equal(await proof.locator('.advice-proof-item').count(),2);assert.match(await proof.innerText(),/표의 배분액 열 · 3–4행/);
  assert.match(await proof.locator('.advice-proof-item blockquote').first().innerText(),/두 번째 줄/);
  const preservedReview=await form.getByLabel('검토한 배분 항목',{exact:true}).inputValue(),preservedProof=await proof.innerText();
  const beforeMail=await post('state');
  const mailDetails=form.locator('details').filter({has:page.locator('input[name="adviceMail"]')});
  if(!await mailDetails.evaluate(el=>el.open))await mailDetails.locator('summary').click();
  const brokenMails=[
    ['nested-truncated.eml','Subject: synthetic\r\nContent-Type: multipart/mixed; boundary=outer\r\n\r\n--outer\r\nContent-Type: multipart/alternative; boundary=inner\r\n\r\n--inner\r\nContent-Type: text/plain\r\n\r\nINV-PROOF1 99999 KRW\r\n--outer--\r\n'],
    ['duplicate-type.eml','Subject: synthetic\r\nContent-Type: text/plain\r\nContent-Type: text/html\r\n\r\nINV-PROOF1 99999 KRW'],
    ['duplicate-encoding.eml','Subject: synthetic\r\nContent-Type: text/plain\r\nContent-Transfer-Encoding: 7bit\r\nContent-Transfer-Encoding: base64\r\n\r\nINV-PROOF1 99999 KRW'],
    ['unsupported-encoding.eml','Subject: synthetic\r\nContent-Type: text/plain\r\nContent-Transfer-Encoding: x-unknown\r\n\r\nINV-PROOF1 99999 KRW']
  ];
  for(const [name,text] of brokenMails){
    await form.getByLabel('송금 안내 EML 파일',{exact:true}).setInputFiles({name,mimeType:'message/rfc822',buffer:Buffer.from(text)});
    const responsePromise=page.waitForResponse(r=>r.url().endsWith('/api/advice-mail'));
    await form.getByRole('button',{name:'메일 본문 가져오기',exact:true}).click();
    const response=await responsePromise;assert.equal(response.status(),400);assert.match((await response.json()).error,/본문 구조나 형식이 모호/);
    await page.locator('#notice').getByText(/적용할 원문을 직접 복사/).waitFor();
    assert.equal(await form.getByLabel('가상 송금 안내 (선택)',{exact:true}).inputValue(),source);
    assert.equal(await form.getByLabel('검토한 배분 항목',{exact:true}).inputValue(),preservedReview);
    assert.equal(await proof.innerText(),preservedProof);
    assert.equal(await form.getByLabel('입금 금액 (원)',{exact:true}).inputValue(),'1500');
    assert.equal(await form.getByLabel('입금자',{exact:true}).inputValue(),'합성 표 거래처');
  }
  const afterMail=await post('state');for(const key of ['invoices','deposits','settlements'])assert.deepEqual(afterMail[key],beforeMail[key]);
  await mailDetails.locator('summary').click();
  await proof.getByText('원문 표 합계 1,200원 · 6행',{exact:true}).click();
  assert.match(await proof.locator('blockquote').first().innerText(),/합계\s+1200/);
  await proof.getByText('표 머리글 확인',{exact:true}).first().click();await proof.locator('.advice-proof-item').first().locator('details blockquote').waitFor();
  mkdirSync('test-results',{recursive:true});await proof.screenshot({path:'test-results/advice-proof-desktop.png'});
  for(const width of [320,390,768,1440]){await page.setViewportSize({width,height:900});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'advice overflow '+width);}
  await page.setViewportSize({width:390,height:844});await proof.screenshot({path:'test-results/advice-proof-mobile.png'});
  assert.equal(await page.getByRole('dialog').count(),0,'bank editing should not open the mobile chat');
  await form.getByLabel('가상 송금 안내 (선택)',{exact:true}).fill('조건: 확인되면 지급합니다.\n'+source);
  await form.locator('[data-advice-proof]').waitFor({state:'detached'});assert.equal(await form.getByLabel('검토한 배분 항목',{exact:true}).inputValue(),'');
  await click('원문에서 배분 후보 찾기');await form.getByText('배분 후보를 찾지 못했습니다.',{exact:false}).waitFor();
  await originalText.fill(source.replace('합계\t1200','합계\t1300'));
  await click('원문에서 배분 후보 찾기');
  await form.getByText(/6행 · 표의 이번 배분액 합계/).click();
  assert.match(await form.locator('details.advice-proof-warning blockquote').innerText(),/1300/);
  assert.equal(await form.getByLabel('검토한 배분 항목',{exact:true}).inputValue(),'');
  const missingInvoice='확인 전\t100원\t100원\t<img src=x onerror="window.__adviceInjected=1">';
  const incomplete=source.replace('\nINV-PROOF1','\n'+missingInvoice+'\nINV-PROOF1');
  await form.getByLabel('가상 송금 안내 (선택)',{exact:true}).fill(incomplete);await click('원문에서 배분 후보 찾기');
  await form.getByText('일부 항목을 찾았습니다.',{exact:false}).waitFor();
  const warning=form.locator('details.advice-proof-warning');
  await warning.getByText(/^3행 · 배분액 열/).click();
  assert.equal(await warning.locator('blockquote').textContent(),missingInvoice);
  assert.equal(await warning.locator('img').count(),0);
  assert.equal(await form.getByLabel('검토한 배분 항목',{exact:true}).inputValue(),'');
  await form.getByLabel('가상 송금 안내 (선택)',{exact:true}).fill(source);await click('원문에서 배분 후보 찾기');
  await form.getByLabel('검토한 배분 항목',{exact:true}).fill('INV-PROOF1=400\nINV-PROOF2=700');
  const manual=page.waitForResponse(response=>response.url().endsWith('/api/deposit-preview'));await click('입금 등록 미리보기');
  const manualResult=await (await manual).json();assert.equal(manualResult.adviceReview,undefined);
  assert.equal((await post('state')).deposits.filter(row=>row.payer==='합성 표 거래처').length,0);
  await page.reload();await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await page.locator('#role').selectOption('business');
  await page.getByRole('heading',{name:'기업 입금 대조',exact:true}).waitFor();await click('청구서·입금 등록');
  form=await fill();const preview=page.waitForResponse(response=>response.url().endsWith('/api/deposit-preview'));await click('입금 등록 미리보기');
  const previewResult=await (await preview).json();assert.equal(previewResult.adviceReview.selected.length,2);
  assert.equal(previewResult.adviceReview.tableTotals[0].amount,1200);
  const intake=page.locator('section').filter({has:page.getByRole('heading',{name:'등록 내용을 확인해 주세요',exact:true})});
  await intake.getByText('가상 송금 안내 원문',{exact:true}).click();await intake.getByRole('heading',{name:'원문에서 확인한 배분 근거',exact:true}).waitFor();
  assert.equal(await page.locator('#main img').count(),0);assert.equal(await page.evaluate(()=>window.__adviceInjected),undefined);
  await click('등록 확정');await click('입금 대조');await click('송금 안내로 배분 미리보기');await click('일괄 정산 확정');
  const state=await post('state'),settled=state.settlements.find(row=>row.invoiceId==='INV-PROOF1');assert.equal(settled.adviceBasis.adviceReview.selected.length,2);
  await page.locator(`[data-action="page:${settled.id}"]`).click();await page.getByRole('heading',{name:'가상 정산 보고서',exact:true}).waitFor();
  await page.getByText('가상 송금 안내 원문',{exact:true}).click();assert.match(await page.locator('.receipt .advice-proof').innerText(),/INV-PROOF1/);
  await page.locator('.receipt .advice-proof').getByText('원문 표 합계 1,200원 · 6행',{exact:true}).waitFor();
  assert.equal(await page.locator('#main img').count(),0);assert.deepEqual(errors,[]);
  await click('AI 챗봇');await page.getByLabel('메시지',{exact:true}).fill('전환 중 유지할 합성 질문');
  await page.setViewportSize({width:1440,height:900});await page.setViewportSize({width:390,height:844});
  await page.getByRole('dialog',{name:'온결 AI 상담',exact:true}).waitFor();
  assert.equal(await page.getByLabel('메시지',{exact:true}).inputValue(),'전환 중 유지할 합성 질문');await page.keyboard.press('Escape');
  console.log('PASS: 불완전·중복 형식 메일 거절과 원문/검토액/근거 보존, 표의 배분액·원문 구간·모바일, 등록·정산 보고서, HTML 문자 표시');
 }finally{await browser?.close();await server.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
