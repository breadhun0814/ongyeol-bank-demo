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
    async function post(name,data={},auth=token){const r=await page.request.post('/api/'+name,{data,headers:{Authorization:'Bearer '+auth}});assert.equal(r.status(),200,await r.text());return r.json();}
    await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('상품 비교');
    await page.getByRole('heading',{name:'가상 예금 상품',exact:true}).waitFor();
    await page.locator('form[data-product="DEMO-FIXED-6"] input').fill('1000000');await click('온결 차곡 예금 가입 미리보기');
    assert.equal((await post('state')).balance,3850000);await click('가상 예금 가입 확정');
    let state=await post('state');assert.equal(state.balance,2850000);assert.equal(state.savings.activePrincipal,1000000);
    await click('중도 해지 미리보기');await page.getByRole('heading',{name:'중도 해지 영향을 확인해 주세요',exact:true}).waitFor();await click('가상 예금 해지 확정');
    assert.equal((await post('state')).balance,3850000);
    await page.locator('form[data-product="DEMO-FIXED-12"] input').fill('200000');await click('온결 한해 예금 가입 미리보기');await click('가상 예금 가입 확정');
    state=await post('state');const active=state.savings.deposits.find(a=>a.status==='운용 중');
    mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/savings-products-desktop.png',fullPage:true});await click('채팅 닫기');
    for(const width of [320,390,768,1440]){await page.setViewportSize({width,height:900});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'savings overflow '+width);}
    await page.setViewportSize({width:390,height:844});await page.screenshot({path:'test-results/savings-products-mobile.png',fullPage:true});
    const admin=await page.request.post('/api/login',{data:{role:'admin',password:'demo-bank'}});const adminToken=(await admin.json()).token;
    await post('clock',{days:active.days},adminToken);await page.reload();await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('계좌');
    await page.getByText('만기 지급',{exact:true}).first().waitFor();state=await post('state');assert.equal(state.balance,3850000+active.estimatedInterest);
    await page.getByText('기간·금액·거래처 필터',{exact:true}).click();await page.locator('select[name="kind"]').selectOption('savings');await click('거래 조회');assert.equal(await page.locator('.ledger-entry').count(),4);
    await click('홈');await page.locator('#role').selectOption('personal-2');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('상품 비교');assert.equal(await page.locator('.savings-account').count(),0);
    assert.deepEqual(errors,[]);console.log('PASS: 가상 예금 비교·미리보기·가입·중도 해지·만기 자동 지급·계좌/원장·고객 분리, 320~1440px');
  }catch(error){const page=browser?.contexts()[0]?.pages()[0];if(page){console.log(await page.locator('body').innerText());console.log(await page.evaluate(()=>[...document.querySelectorAll('*')].filter(e=>e.getBoundingClientRect().right>innerWidth+1).slice(0,10).map(e=>({tag:e.tagName,cls:e.className,right:e.getBoundingClientRect().right}))));}throw error;}
  finally{await browser?.close();await server.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
