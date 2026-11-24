const assert=require('node:assert/strict');
const {chromium}=require(process.env.BANK_PLAYWRIGHT || '@playwright/test');
const {mkdirSync}=require('node:fs');
const {startTestServer}=require('../scripts/test-server.cjs');

async function main() {
  const server=await startTestServer();let browser;
  try {
    browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});
    const page=await browser.newPage({baseURL:server.url,viewport:{width:1440,height:1100}});
    page.setDefaultTimeout(10000);
    const errors=[];page.on('pageerror',e=>errors.push(e.message));
    const click=name=>page.getByRole('button',{name,exact:true}).click();
    const post=async(name,body={},token)=>{
      const response=await page.request.post('/api/'+name,{data:body,headers:token?{Authorization:'Bearer '+token}:{}});
      assert.equal(response.status(),200,await response.text());return response.json();
    };
    const admin=(await post('login',{role:'admin',password:'demo-bank'})).token;
    const personal=(await post('login',{role:'personal',password:'demo-bank'})).token;
    await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();
    await click('가상 이체');await click('반복 이체');
    let form=page.locator('form[data-form="recurring"]');
    await form.locator('[name="recipient"]').fill('월정기 고객');
    await form.locator('[name="amount"]').fill('100');
    await form.locator('[name="unit"]').selectOption('day');
    await form.locator('[name="remainingRuns"]').fill('3');
    await click('반복 이체 미리보기');
    assert.equal((await post('state',{},personal)).balance,3850000);
    await click('반복 이체 등록 확정');await page.locator('.repeat-plan').waitFor();
    await click('변경');form=page.locator('form[data-form="recurring"]');
    await form.locator('[name="amount"]').fill('200');
    await form.locator('[name="remainingRuns"]').fill('2');
    await click('반복 이체 변경 미리보기');await click('반복 이체 변경 확정');
    await post('clock',{days:1},admin);
    await page.reload();await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();
    await click('가상 이체');await click('반복 이체');await click('실행·변경 이력');
    await page.getByText('1회차 ·',{exact:false}).waitFor();
    assert.equal((await post('state',{},personal)).balance,3849800);
    await click('해지');await click('반복 이체 해지 확정');await click('실행·변경 이력');
    await page.getByText('해지 완료',{exact:true}).first().waitFor();
    mkdirSync('test-results',{recursive:true});
    await page.screenshot({path:'test-results/recurring-desktop.png',fullPage:true});
    for(const width of [320,390,768,1440]) {
      await page.setViewportSize({width,height:900});
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'recurring overflow '+width);
    }
    await page.setViewportSize({width:390,height:844});
    await page.screenshot({path:'test-results/recurring-mobile.png',fullPage:true});
    await post('clock',{days:10},admin);
    const state=await post('state',{},personal);
    assert.equal(state.transfers.length,1);assert.equal(state.recurringPlans[0].status,'해지 완료');
    const other=(await post('login',{role:'personal',username:'personal-2',password:'demo-bank'})).token;
    assert.deepEqual((await post('state',{},other)).recurringPlans,[]);
    assert.deepEqual(errors,[]);
    console.log('PASS: 반복 이체 등록·변경·모의 실행·해지·이력·잔액·계정 분리, 320~1440px 배치');
  } finally {await browser?.close();await server.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
