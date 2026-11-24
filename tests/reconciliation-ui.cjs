const assert=require('node:assert/strict');
const {chromium}=require(process.env.BANK_PLAYWRIGHT || '@playwright/test');
const {mkdirSync}=require('node:fs');
const {startTestServer}=require('../scripts/test-server.cjs');

async function main(){
  const server=await startTestServer();let browser;
  try{
    browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});
    const page=await browser.newPage({baseURL:server.url,viewport:{width:1440,height:1000}});page.setDefaultTimeout(15000);
    const errors=[];page.on('pageerror',e=>errors.push(e.message));
    const click=async name=>{await page.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});};
    const response=await page.request.post('/api/login',{data:{role:'business',password:'demo-bank'}});const token=(await response.json()).token;
    async function state(){const r=await page.request.post('/api/state',{data:{},headers:{Authorization:'Bearer '+token}});assert.equal(r.status(),200);return r.json();}
    await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();
    await page.locator('#role').selectOption('business');await page.getByRole('heading',{name:'기업 입금 대조',exact:true}).waitFor();
    await page.locator('form[data-form="rule"] [name="amountMode"]').selectOption('partial');
    await click('합성 사례로 규칙 시험');await page.getByText('합성 사례 5건의 판정',{exact:true}).click();
    await page.getByText('후보 · 조건 변경으로 달라짐',{exact:true}).waitFor();
    await click('이 규칙 승인');
    assert.equal((await state()).ruleDetails.amountMode,'partial');
    for(const id of ['D-101','D-102']){
      await page.locator(`form[data-form="match"] input[value="${id}"]`).check();
      await click('선택 입금 미리보기');await click('담당자 정산 확정');
    }
    assert.equal((await state()).invoices[0].paid,750000);
    await page.getByRole('button',{name:'정산 보고서 보기',exact:true}).nth(1).click();
    await page.getByLabel('이 확정을 정정할 사유').fill('합성 계약서 재검토로 첫 부분 입금 정정');
    await click('정산 정정 미리보기');
    assert.equal((await state()).invoices[0].paid,750000);
    await click('정산 정정 확정');await page.getByRole('heading',{name:'가상 정산 정정 보고서',exact:true}).waitFor();
    let s=await state();assert.equal(s.invoices[0].paid,450000);assert.equal(s.corrections[0].amount,300000);
    mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/reconciliation-correction-desktop.png',fullPage:true});
    await click('원본 보고서');await page.getByText('정정된 확정 기록',{exact:true}).waitFor();
    await click('채팅 닫기');
    for(const width of [320,390,768,1440]){await page.setViewportSize({width,height:900});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'report overflow '+width);}
    await page.setViewportSize({width:390,height:844});await page.screenshot({path:'test-results/reconciliation-correction-mobile.png',fullPage:true});
    await click('정산 목록');await click('규칙 사용 중지 미리보기');await click('규칙 사용 중지 확정');
    s=await state();assert.equal(s.rule,false);assert.equal(s.ruleHistory.length,2);assert.equal(s.corrections.length,1);
    assert.equal(s.deposits.find(d=>d.id==='D-101').matched,undefined);assert.equal(s.deposits.find(d=>d.id==='D-102').matched,'INV-204');
    assert.deepEqual(errors,[]);console.log('PASS: 규칙 부분 입금 시험·승인·중지, 두 부분 정산 중 한 건 정정·원본 보존·미수금·보고서, 320~1440px');
  }catch(error){const page=browser?.contexts()[0]?.pages()[0];if(page)console.log(await page.locator('body').innerText());throw error;}
  finally{await browser?.close();await server.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
