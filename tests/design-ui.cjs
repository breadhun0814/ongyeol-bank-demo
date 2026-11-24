const assert=require('node:assert/strict');
const {chromium}=require(process.env.BANK_PLAYWRIGHT || '@playwright/test');
const {mkdirSync}=require('node:fs');
const {startTestServer}=require('../scripts/test-server.cjs');

async function main() {
  const server=await startTestServer();
  let browser;
  try {
    browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});
    const page=await browser.newPage({baseURL:server.url,viewport:{width:1440,height:1040}});
    page.setDefaultTimeout(10000);
    const errors=[];page.on('pageerror',e=>errors.push(e.message));
    const click=async name=>page.getByRole('button',{name,exact:true}).click();
    await page.goto('/');
    await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();
    mkdirSync('test-results',{recursive:true});
    await page.screenshot({path:'test-results/design-home-desktop.png',fullPage:true});
    await click('채팅 닫기');
    await page.setViewportSize({width:390,height:844});
    await page.screenshot({path:'test-results/design-home-mobile.png',fullPage:false});
    await click('AI 챗봇');
    await page.getByRole('dialog',{name:'온결 AI 상담',exact:true}).waitFor();
    assert.equal(await page.locator('#main').evaluate(el=>el.inert),true);
    for (let i=0;i<14;i++) await page.keyboard.press('Tab');
    assert.equal(await page.locator('#chat').evaluate(el=>el.contains(document.activeElement)),true);
    await page.screenshot({path:'test-results/design-chat-mobile.png',fullPage:false});
    await page.keyboard.press('Escape');
    assert.equal(await page.locator('#main').evaluate(el=>el.inert),false);
    await click('카드');
    await page.getByRole('heading',{name:'카드',exact:true}).waitFor();
    await page.screenshot({path:'test-results/design-card-mobile.png',fullPage:false});
    for (const width of [320,390,768,1280,1440]) {
      await page.setViewportSize({width,height:900});
      await click('홈');
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'horizontal overflow '+width);
      await click('계좌 조회');
      await page.getByRole('heading',{name:'내 계좌',exact:true}).waitFor();
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'account overflow '+width);
    }
    await page.locator('#role').selectOption('business');
    await page.getByRole('heading',{name:'기업 입금 대조',exact:true}).waitFor();
    await page.screenshot({path:'test-results/design-business-desktop.png',fullPage:true});
    await click('내 업무·양식');await click('직접 단계 구성');
    await page.locator('[name="selection-0"]').focus();await page.keyboard.press('ArrowDown');await page.locator('[name="ids-0"]').waitFor();
    assert.equal(await page.locator('[name="selection-0"]').evaluate(el=>document.activeElement===el),true,'business selector keeps keyboard focus');
    await page.keyboard.press('Tab');assert.equal(await page.locator('[name="ids-0"]').evaluate(el=>document.activeElement===el),true,'next field follows business selector');
    await page.locator('#role').selectOption('personal');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();
    await click('전체');await click('맞춤 알림');await page.locator('#alert-kind').focus();await page.keyboard.press('ArrowDown');await page.getByLabel('적용할 출금',{exact:true}).waitFor();
    assert.equal(await page.locator('#alert-kind').evaluate(el=>document.activeElement===el),true,'alert selector keeps keyboard focus');
    await page.keyboard.press('Tab');assert.equal(await page.locator('[name="threshold"]').evaluate(el=>document.activeElement===el),true,'next field follows alert selector');
    await click('전체');await click('내 업무·양식');await click('직접 단계 구성');await page.locator('[name="kind-0"]').focus();await page.keyboard.press('ArrowDown');await page.locator('[name="locked-0"]').waitFor();
    assert.equal(await page.locator('[name="kind-0"]').evaluate(el=>document.activeElement===el),true,'work kind keeps keyboard focus');
    await click('단계 추가');assert.equal(await page.locator('[name="kind-2"]').evaluate(el=>document.activeElement===el),true,'added step receives focus');
    assert.deepEqual(errors,[]);
    console.log('PASS: 은행 대시보드·계좌·카드·기업, 320~1440px, 상담 모달·Tab·Esc, 새 양식 종류 변경/추가의 키보드 초점·다음 필드');
  } catch(error) {
    const page=browser?.contexts()[0]?.pages()[0];
    if (page) {console.log(await page.locator('body').innerText());console.log(await page.evaluate(()=>[...document.querySelectorAll('*')].map(e=>({tag:e.tagName,class:e.className,right:Math.round(e.getBoundingClientRect().right)})).filter(e=>e.right>innerWidth+1).slice(0,15)));}
    throw error;
  } finally {await browser?.close();await server.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
