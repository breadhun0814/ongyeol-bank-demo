const assert=require('node:assert/strict');
const {chromium}=require(process.env.BANK_PLAYWRIGHT || '@playwright/test');
const {mkdirSync}=require('node:fs');
const {startTestServer}=require('../scripts/test-server.cjs');

async function main(){
  const server=await startTestServer();let browser;
  try{
    browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});
    const page=await browser.newPage({baseURL:server.url,viewport:{width:1440,height:1050}});page.setDefaultTimeout(15000);
    const errors=[];page.on('pageerror',e=>errors.push(e.message));
    const click=async name=>{await page.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});};
    const session=await page.request.post('/api/login',{data:{role:'business',password:'demo-bank'}});const token=(await session.json()).token;
    async function post(name,data={}){const r=await page.request.post('/api/'+name,{data,headers:{Authorization:'Bearer '+token}});assert.equal(r.status(),200,await r.text());return r.json();}
    await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();
    await page.locator('#role').selectOption('business');await page.getByRole('heading',{name:'기업 입금 대조',exact:true}).waitFor();
    await click('청구서·입금 등록');
    const form=page.locator('form[data-form="invoice"]');await form.getByLabel('청구서 번호',{exact:true}).fill('INV-205');await form.getByLabel('거래처',{exact:true}).fill('다음 고객사');await form.getByLabel('청구 금액 (원)',{exact:true}).fill('2000');
    await click('청구서 등록 미리보기');assert.equal((await post('state')).invoices.length,1);await click('등록 확정');assert.equal((await post('state')).invoices.length,2);
    async function addDeposit(reference,amount){const f=page.locator('form[data-form="deposit"]');await f.getByLabel('입금자',{exact:true}).fill('다음 고객사');await f.getByLabel('입금 금액 (원)',{exact:true}).fill(String(amount));await f.getByLabel('입금의 청구서 번호 (선택)',{exact:true}).fill(reference);await click('입금 등록 미리보기');await click('등록 확정');}
    await addDeposit('INV-205',1000);
    await click('내 업무·양식');await click('직접 단계 구성');await page.locator('form[data-form="work-editor"] [name="invoiceId-0"]').selectOption('INV-205');await click('업무 계획 저장');
    await click('다음 단계 미리보기');assert.match(await page.locator('.approval-card').innerText(),/1,000원/);await click('이 단계 확정');
    for(let i=0;i<2;i++){await click('다음 단계 미리보기');await click('이 단계 확정');}
    assert.equal(await page.locator('.query-result').count(),2);await page.locator('form[data-form="template-save"] input').fill('기업 월말 양식');await click('완료한 업무를 양식으로 저장');
    await click('청구서·입금 등록');await addDeposit('INV-205',1000);await click('내 업무·양식');await click('새 실행 만들기');
    const s=await post('state'),newId=s.deposits.find(d=>!d.matched&&d.invoice==='INV-205').id;assert.match(await page.locator('.work-step-list').innerText(),new RegExp(newId));
    for(let i=0;i<3;i++){await click('다음 단계 미리보기');await click('이 단계 확정');}
    assert.equal((await post('state')).invoices.find(i=>i.id==='INV-205').paid,2000);
    await click('정산 원본·정정 확인');await page.getByRole('heading',{name:'가상 정산 보고서',exact:true}).waitFor();assert.match(await page.locator('#main').innerText(),/INV-205/);
    mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/business-report-desktop.png',fullPage:true});
    await click('정산 목록');
    // Overflow checks need a closed panel; its preceding state is not a precondition.
    if(await page.getByRole('button',{name:'채팅 닫기',exact:true}).count())await click('채팅 닫기');
    assert.equal(await page.locator('#chat .chat-panel').count(),0);
    for(const width of [320,390,768,1440]){await page.setViewportSize({width,height:900});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'business overflow '+width);}
    await page.setViewportSize({width:390,height:844});await page.screenshot({path:'test-results/business-multi-mobile.png',fullPage:true});
    await click('청구서·입금 등록');await addDeposit('',300);await click('입금 대조');
    await page.locator('#match-invoice').selectOption('INV-204');const missing=(await post('state')).deposits.find(d=>!d.invoice);await page.locator(`form[data-form="match"] input[value="${missing.id}"]`).check();await page.getByLabel('번호 누락·불일치 수동 대조 사유 (해당 시)',{exact:true}).fill('계약서 검토 합성 예시');await click('선택 입금 미리보기');await click('담당자 정산 확정');
    assert.equal((await post('state')).invoices.find(i=>i.id==='INV-204').paid,300);
    await click('내 업무·양식');await click('직접 단계 구성');await page.locator('select[name="selection-0"]').selectOption('explicit');await page.locator('input[name="ids-0"]').fill('D-101');await click('업무 계획 저장');
    await click('이번 실행 수정');const reportId=(await post('state')).settlements[0].id;
    await page.locator('[name="reportMode-2"]').selectOption('record');await page.locator('[name="settlementId-2"]').selectOption(reportId);await click('이번 업무 변경 저장');
    assert.equal((await post('work-list')).plans[0].steps[2].definition.settlementId,reportId);
    await click('이번 실행 수정');assert.equal(await page.locator('[name="reportMode-2"]').inputValue(),'record');assert.equal(await page.locator('[name="settlementId-2"]').inputValue(),reportId);
    await page.setViewportSize({width:320,height:900});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'existing report editor overflow');
    await click('편집 닫기');
    const batchInvoice=await post('invoice-preview',{invoiceId:'INV-206',customer:'일괄 상대처',amount:1500,due:'2026-12-31'});
    await post('invoice-confirm',{id:batchInvoice.id});
    await page.reload();
    await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();
    await page.locator('#notice').waitFor({state:'hidden'});
    await page.locator('#role').selectOption('business');await page.getByRole('heading',{name:'기업 입금 대조',exact:true}).waitFor();
    await click('내 업무·양식');await click('직접 단계 구성');
    await page.locator('select[name="kind-0"]').selectOption('batch-settlement');
    const batchFields=page.locator('form[data-form="work-editor"] fieldset').first();
    await batchFields.getByLabel('일괄 배분 입금 ID').fill('D-102');
    await batchFields.getByLabel('INV-204 배분액 (원)').fill('1000');
    await batchFields.getByLabel('INV-206 배분액 (원)').fill('500');
    await batchFields.getByLabel('일괄 수동 대조 사유').fill('합성 계약서 두 건 대조');
    await click('업무 계획 저장');await click('다음 단계 미리보기');
    assert.match(await page.locator('.approval-card').innerText(),/448,500원/);
    assert.equal((await post('state')).deposits.find(d=>d.id==='D-102').available,450000);
    await click('이 단계 확정');
    for(let i=0;i<2;i++){await click('다음 단계 미리보기');await click('이 단계 확정');}
    assert.equal(await page.getByRole('button',{name:'청구서 보고서 보기',exact:true}).count(),2);
    assert.equal((await post('state')).deposits.find(d=>d.id==='D-102').available,448500);
    for(const invoiceId of ['INV-207','INV-208']){
      const preview=await post('invoice-preview',{invoiceId,customer:'송금 안내 기업',amount:1000,due:'2026-12-31'});
      await post('invoice-confirm',{id:preview.id});
    }
    await click('청구서·입금 등록');
    const adviceForm=page.locator('form[data-form="deposit"]');
    await adviceForm.getByLabel('입금자',{exact:true}).fill('송금 안내 기업');
    await adviceForm.getByLabel('입금 금액 (원)',{exact:true}).fill('1500');
    const adviceText='안녕하세요. INV-207과 INV-208 건으로 보냈습니다. 지난주 검토한 금액은 각각 500원과 700원입니다.';
    await adviceForm.getByLabel('가상 송금 안내 (선택)',{exact:true}).fill(adviceText);
    await adviceForm.getByText('원문의 배분 항목 직접 입력',{exact:true}).click();
    await click('원문에서 배분 후보 찾기');
    await adviceForm.getByText('배분 후보를 찾지 못했습니다.',{exact:false}).waitFor();
    const explicitAdvice='안녕하세요. INV-207 건은 500원, INV-208 건은 700원을 보냈습니다.';
    await adviceForm.getByText('로컬 메일 파일에서 원문 가져오기',{exact:true}).click();
    await adviceForm.getByLabel('송금 안내 EML 파일',{exact:true}).setInputFiles({
      name:'synthetic-advice.eml',mimeType:'message/rfc822',
      buffer:Buffer.from('Subject: Synthetic remittance\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n'+explicitAdvice)
    });
    await click('메일 본문 가져오기');
    await page.waitForFunction(text=>document.querySelector('textarea[name="remittanceAdvice"]').value===text,explicitAdvice);
    await click('원문에서 배분 후보 찾기');
    await adviceForm.getByText('배분 후보를 입력했습니다.',{exact:false}).waitFor();
    assert.equal(await adviceForm.getByLabel('검토한 배분 항목',{exact:true}).inputValue(),'INV-207=500\nINV-208=700');
    await adviceForm.getByLabel('가상 송금 안내 (선택)',{exact:true}).fill(adviceText);
    assert.equal(await adviceForm.getByLabel('검토한 배분 항목',{exact:true}).inputValue(),'');
    await adviceForm.getByLabel('가상 송금 안내 (선택)',{exact:true}).fill(explicitAdvice);
    await click('원문에서 배분 후보 찾기');
    await adviceForm.getByText('배분 후보를 입력했습니다.',{exact:false}).waitFor();
    await click('입금 등록 미리보기');
    await page.getByRole('heading',{name:'등록 내용을 확인해 주세요',exact:true}).waitFor();
    const intake=page.locator('section').filter({has:page.getByRole('heading',{name:'등록 내용을 확인해 주세요',exact:true})});
    assert.match(await intake.locator(':scope > .row').filter({has:page.getByText('INV-207',{exact:true})}).innerText(),/500원/);
    assert.match(await intake.locator(':scope > .row').filter({has:page.getByText('INV-208',{exact:true})}).innerText(),/700원/);
    await click('등록 확정');
    await page.getByRole('heading',{name:'등록 내용을 확인해 주세요',exact:true}).waitFor({state:'hidden'});
    await click('입금 대조');
    await click('송금 안내로 배분 미리보기');
    const impact=page.locator('section').filter({has:page.getByRole('heading',{name:'일괄 정산 영향',exact:true})});
    await impact.getByText('가상 송금 안내 원문',{exact:true}).click();
    await impact.getByText(explicitAdvice,{exact:true}).waitFor();
    await click('일괄 정산 확정');
    await page.getByText('청구서 일괄 정산을 완료했습니다',{exact:true}).waitFor();
    const advised=(await post('state')).settlements.find(row=>row.invoiceId==='INV-207');
    assert.equal(advised.batchCarryover,300);
    await page.locator(`[data-action="page:${advised.id}"]`).click();
    await page.getByRole('heading',{name:'가상 정산 보고서',exact:true}).waitFor();
    await page.getByText('가상 송금 안내 원문',{exact:true}).click();
    await page.getByText(explicitAdvice,{exact:true}).waitFor();
    await page.getByText('검토한 배분 항목',{exact:true}).waitFor();
    await click('일괄 정산 보고서 보기');
    await page.getByRole('heading',{name:'가상 일괄 정산 보고서',exact:true}).waitFor();
    const receipt=page.locator('.receipt');
    assert.match(await receipt.getByText('최초 배분 합계',{exact:true}).locator('..').innerText(),/1,200원/);
    assert.match(await receipt.getByText('확정 당시 이월액',{exact:true}).locator('..').innerText(),/300원/);
    const correction=await post('settlement-correction-preview',{settlementId:advised.id,reason:'합성 정정 확인'});
    await post('settlement-correction-confirm',{id:correction.id});
    await click('정산 목록');
    await page.locator(`[data-action="page:${advised.batchId}"]`).click();
    assert.match(await receipt.getByText('최초 배분 합계',{exact:true}).locator('..').innerText(),/1,200원/);
    assert.match(await receipt.getByText('현재 유지된 배분 합계',{exact:true}).locator('..').innerText(),/700원/);
    assert.match(await receipt.getByText('현재 입금 미배분 잔액',{exact:true}).locator('..').innerText(),/800원/);
    assert.deepEqual(errors,[]);console.log('PASS: 기업 등록·업무 양식·단일 및 일괄 승인·청구서별 보고서·320~1440px');
  }catch(error){const page=browser?.contexts()[0]?.pages()[0];if(page){console.log(await page.locator('body').innerText());console.log(await page.evaluate(()=>[...document.querySelectorAll('*')].filter(e=>e.getBoundingClientRect().right>innerWidth+1).slice(0,14).map(e=>({tag:e.tagName,cls:e.className,width:e.clientWidth,right:Math.round(e.getBoundingClientRect().right)}))));}throw error;}
  finally{await browser?.close();await server.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
