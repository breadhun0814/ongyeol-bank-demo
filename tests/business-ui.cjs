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
    await click('정산 목록');await click('채팅 닫기');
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
    assert.deepEqual(errors,[]);console.log('PASS: 기업 복수 청구서·입금 등록 승인, 3단계 업무·양식 새 대상·보고서, 번호 누락 수동 대조, 320~1440px');
  }catch(error){const page=browser?.contexts()[0]?.pages()[0];if(page){console.log(await page.locator('body').innerText());console.log(await page.evaluate(()=>[...document.querySelectorAll('*')].filter(e=>e.getBoundingClientRect().right>innerWidth+1).slice(0,14).map(e=>({tag:e.tagName,cls:e.className,width:e.clientWidth,right:Math.round(e.getBoundingClientRect().right)}))));}throw error;}
  finally{await browser?.close();await server.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
