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
    async function post(name,data={}){const r=await page.request.post('/api/'+name,{data,headers:{Authorization:'Bearer '+token}});assert.equal(r.status(),200,await r.text());return r.json();}
    await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('전체');await click('맞춤 알림');
    await page.getByLabel('알림 이름',{exact:true}).fill('카드 큰 결제');await page.getByLabel('알림 종류',{exact:true}).selectOption('large-outgoing');await page.getByLabel('기준 금액 (원)',{exact:true}).fill('10000');await page.getByLabel('적용할 출금',{exact:true}).selectOption('card');await click('알림 조건 저장');
    let p=await post('card-payment-preview',{merchant:'가상 상점',amount:12000,category:'other'});const charge=await post('card-payment-confirm',{id:p.id});
    await click('계좌');await page.getByRole('button',{name:'표시·분류',exact:true}).click();await page.getByLabel('표시 이름 (비우면 원본 사용)',{exact:true}).fill('우리 집 장보기');await page.getByLabel('소비 분류',{exact:true}).selectOption('living');await click('거래 표시 저장');
    await click('거래내역으로');assert.match(await page.locator('.ledger-entry').innerText(),/우리 집 장보기/);assert.match(await page.locator('.ledger-entry').innerText(),/원본 가상 상점/);
    await click('전체');await click('금융 생활');assert.equal((await post('financial-summary')).categories.living,12000);
    await click('전체');await click('맞춤 알림');assert.equal((await post('alert-list')).events.length,1);await page.getByText('최근 발생 이력',{exact:true}).waitFor();
    mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/custom-alerts-desktop.png',fullPage:true});await click('채팅 닫기');
    for(const width of [320,390,768,1440]){await page.setViewportSize({width,height:900});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'alerts overflow '+width);}
    await page.setViewportSize({width:390,height:844});await page.screenshot({path:'test-results/custom-alerts-mobile.png',fullPage:true});
    await click('알림 중지');p=await post('card-payment-preview',{merchant:'가상 상점',amount:15000,category:'other'});await post('card-payment-confirm',{id:p.id});assert.equal((await post('alert-list')).events.length,1);await click('알림 삭제');assert.equal((await post('alert-list')).rules.length,0);
    p=await post('card-cancel-preview',{id:charge.id});await post('card-cancel-confirm',{id:p.id});assert.equal((await post('financial-summary')).categories.living,0);
    await click('계좌');assert.equal(await page.locator('.ledger-entry').filter({hasText:'우리 집 장보기'}).count(),2);
    await page.locator('.ledger-entry').filter({hasText:'우리 집 장보기'}).first().getByRole('button',{name:'표시·분류',exact:true}).click();assert.equal(await page.getByLabel('표시 이름 (비우면 원본 사용)',{exact:true}).inputValue(),'우리 집 장보기');
    for(const width of [320,390,768,1440]){await page.setViewportSize({width,height:900});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'annotation overflow '+width);}
    assert.deepEqual(errors,[]);console.log('PASS: 거래 별칭·분류·원본 보존·취소 연결·월간 요약, 맞춤 알림 등록·실제 발생·중지·삭제, 320~1440px');
  }catch(error){const page=browser?.contexts()[0]?.pages()[0];if(page)console.log(await page.locator('body').innerText());throw error;}
  finally{await browser?.close();await server.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
