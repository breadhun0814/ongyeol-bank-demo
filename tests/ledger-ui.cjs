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
    let token;
    async function post(name,data){const r=await page.request.post('/api/'+name,{data,headers:token?{Authorization:'Bearer '+token}:{}});assert.equal(r.status(),200,await r.text());return r.json();}
    token=(await post('login',{role:'personal',password:'demo-bank'})).token;
    await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();
    await click('받는 분 관리');await page.locator('form[data-form="payee"] [name="name"]').fill('김온결');await page.locator('form[data-form="payee"] [name="alias"]').fill('생활비');await click('받는 분 저장');
    await click('이 받는 분으로 이체');assert.equal(await page.locator('form[data-form="transfer"] [name="recipient"]').inputValue(),'김온결');
    await page.locator('form[data-form="transfer"] [name="amount"]').fill('5000');await click('이체 미리보기');await click('가상 이체 확정');
    const p=await post('card-payment-preview',{merchant:'온결 합성 마트',amount:1000,category:'shopping'});const payment=await post('card-payment-confirm',{id:p.id});const cancel=await post('card-cancel-preview',{id:payment.id});await post('card-cancel-confirm',{id:cancel.id});
    await page.reload();await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('계좌 조회');
    assert.equal(await page.locator('.ledger-entry').count(),3);
    await page.getByText('기간·금액·거래처 필터',{exact:true}).click();
    let form=page.locator('form[data-form="ledger"]');await form.locator('[name="name"]').fill('김온결');await form.locator('[name="minAmount"]').fill('5000');await form.locator('[name="maxAmount"]').fill('5000');await click('거래 조회');assert.equal(await page.locator('.ledger-entry').count(),1);
    await click('필터 초기화');await page.getByText('기간·금액·거래처 필터',{exact:true}).click();form=page.locator('form[data-form="ledger"]');await form.locator('[name="kind"]').selectOption('card');await form.locator('[name="direction"]').selectOption('credit');await click('거래 조회');
    assert.equal(await page.locator('.ledger-entry').count(),1);assert.match(await page.locator('.ledger-entry').innerText(),/\+1,000원/);
    mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/ledger-filters-desktop.png',fullPage:true});
    await click('채팅 닫기');for(const width of [320,390,768,1440]){await page.setViewportSize({width,height:900});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'ledger overflow '+width);}
    await page.setViewportSize({width:390,height:844});await page.screenshot({path:'test-results/ledger-filters-mobile.png',fullPage:true});
    await page.locator('form[data-form="ledger"] [name="name"]').fill('없는 거래');await click('거래 조회');await page.getByText('조회 조건에 맞는 거래가 없습니다.',{exact:true}).waitFor();
    await page.locator('#role').selectOption('personal-2');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('계좌 조회');assert.equal(await page.locator('.ledger-entry').count(),0);
    assert.deepEqual(errors,[]);console.log('PASS: 받는 분 저장·이체 입력·원장 연결, 금액·거래처·종류·복구 필터·빈 결과·고객 분리, 320~1440px');
  }catch(error){const page=browser?.contexts()[0]?.pages()[0];if(page)console.log(await page.locator('body').innerText());throw error;}
  finally{await browser?.close();await server.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
