const assert=require('node:assert/strict');
const {chromium}=require(process.env.BANK_PLAYWRIGHT || '@playwright/test');
const {mkdirSync}=require('node:fs');
const {startTestServer}=require('../scripts/test-server.cjs');

async function main(){
  const server=await startTestServer();let browser;
  try{
    browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});
    const page=await browser.newPage({baseURL:server.url,viewport:{width:390,height:844}});page.setDefaultTimeout(15000);const errors=[];page.on('pageerror',e=>errors.push(e.message));
    const click=async name=>{await page.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});};
    await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();
    await click('가상 이체');await page.locator('form[data-form="transfer"] [name="recipient"]').fill('알림 고객');await page.locator('form[data-form="transfer"] [name="amount"]').fill('100');await click('이체 미리보기');await click('가상 이체 확정');
    await click('전체');await click('알림함');await page.locator('.notification-item:not(.is-read)').waitFor();await click('읽음 표시');await page.locator('.notification-item.is-read').waitFor();
    await click('전체');await click('설정');await page.locator('form[data-form="preferences"] [name="accountAlias"]').fill('온결 생활비');await page.locator('form[data-form="preferences"] [name="notifications"]').uncheck();await click('설정 저장');await click('로그인 이력 조회');
    await page.getByText('시연 로그인 성공',{exact:true}).first().waitFor();
    mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/preferences-mobile.png',fullPage:true});
    await click('홈');await page.locator('.account-label').filter({hasText:'온결 생활비'}).waitFor();
    await page.reload();await page.locator('.account-label').filter({hasText:'온결 생활비'}).waitFor();
    await page.locator('#role').selectOption('personal-2');await page.locator('#notice').waitFor({state:'hidden'});await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();assert.equal(await page.getByText('온결 생활비',{exact:true}).count(),0);
    assert.deepEqual(errors,[]);console.log('PASS: 알림 읽음·계좌 별칭·알림 설정·성공 로그인 이력·새로고침 유지·고객 분리');
  }finally{await browser?.close();await server.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
