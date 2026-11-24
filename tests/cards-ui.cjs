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
    const login=await page.request.post('/api/login',{data:{role:'personal',password:'demo-bank'}});const token=(await login.json()).token;
    async function state(){const r=await page.request.post('/api/state',{data:{},headers:{Authorization:'Bearer '+token}});assert.equal(r.status(),200);return r.json();}
    await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('카드');
    await page.locator('form[data-form="card-limit"] input').fill('15000');await click('한도 변경 미리보기');await click('카드 한도 변경 확정');
    await page.getByText('가상 결제 체험',{exact:true}).click();
    const form=page.locator('form[data-form="card-payment"]');await form.locator('[name="merchant"]').fill('온결 합성 카페');await form.locator('[name="amount"]').fill('12000');await form.locator('[name="category"]').selectOption('food');
    await click('가상 결제 미리보기');assert.equal((await state()).balance,3850000);await click('가상 결제 확정');
    assert.equal((await state()).balance,3838000);await click('결제 취소 미리보기');await click('가상 결제 취소 확정');
    assert.equal((await state()).balance,3850000);
    await click('분실 신고 미리보기');await click('카드 분실 신고 확정');assert.equal((await state()).card.lost,true);
    assert.equal(await page.getByRole('button',{name:'잠금 해제 미리보기',exact:true}).count(),0);
    await click('재발급 신청 미리보기');await click('재발급 신청 확정');
    await page.locator('#role').selectOption('admin');await page.getByRole('heading',{name:'시연 데이터 관리',exact:true}).waitFor();
    await click('재발급 처리 미리보기');await click('가상 재발급 처리 확정');
    await page.locator('#role').selectOption('personal');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('카드');
    assert.equal((await state()).locked,true);await click('잠금 해제 미리보기');await click('카드 상태 변경 확정');
    const s=await state();assert.equal(s.card.lost,false);assert.equal(s.locked,false);assert.equal(s.card.reissues,1);assert.equal(s.card.todaySpent,0);assert.equal(s.card.dailyLimit,15000);
    mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/cards-management-desktop.png',fullPage:true});
    await click('채팅 닫기');
    for(const width of [320,390,768,1440]){await page.setViewportSize({width,height:900});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'card overflow '+width);}
    await page.setViewportSize({width:390,height:844});await page.screenshot({path:'test-results/cards-management-mobile.png',fullPage:true});
    assert.deepEqual(errors,[]);console.log('PASS: 카드 한도·승인·취소·잔액 복구·분실·재발급 신청·관리자 발급·잠금 해제, 320~1440px');
  }catch(error){const page=browser?.contexts()[0]?.pages()[0];if(page)console.log(await page.locator('body').innerText());throw error;}
  finally{await browser?.close();await server.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
