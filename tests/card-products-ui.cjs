const assert=require('node:assert/strict');
const {chromium}=require(process.env.BANK_PLAYWRIGHT||'@playwright/test');
const fs=require('node:fs');
const {startTestServer}=require('../scripts/test-server.cjs');
async function main(){
 const server=await startTestServer();let browser;
 try{
  browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});
  const page=await browser.newPage({baseURL:server.url,viewport:{width:1440,height:1050}});page.setDefaultTimeout(12000);
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  const click=async name=>{await page.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});};
  const token=(await(await page.request.post('/api/login',{data:{role:'personal',password:'demo-bank'}})).json()).token;
  const state=async()=>{const r=await page.request.post('/api/state',{data:{},headers:{Authorization:'Bearer '+token}});assert.equal(r.status(),200);return r.json();};
  await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();
  await click('카드');await click('체크카드 상품 비교');await page.getByRole('heading',{name:'가상 체크카드 상품',level:1,exact:true}).waitFor();
  assert.equal(await page.locator('[data-card-product-id]').count(),4);
  const daily=page.locator('[data-card-product-id="CHECK-DAILY"]');
  await daily.locator('input[name="amount"]').fill('100000');await daily.getByRole('button',{name:'이 카드 혜택 계산',exact:true}).click();
  await daily.locator('.product-estimate').waitFor();assert((await daily.locator('.product-estimate').innerText()).includes('98,000원'));
  assert.equal((await state()).balance,3850000);
  await daily.getByRole('button',{name:'이 카드로 변경 미리보기',exact:true}).click();await page.getByRole('button',{name:'가상 카드 상품 변경 확정',exact:true}).waitFor();
  assert.equal((await state()).card.benefits.product.id,'CHECK-BASIC');
  await click('가상 카드 상품 변경 확정');assert.equal((await state()).card.benefits.product.id,'CHECK-DAILY');
  fs.mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/card-products-desktop.png',fullPage:true});
  await click('나의 카드로 돌아가기');await page.getByRole('heading',{name:'카드',level:1,exact:true}).waitFor();
  await page.locator('details.card-demo summary').click();
  const payment=page.locator('form[data-form="card-payment"]');await payment.locator('[name="merchant"]').fill('온결 합성 식당');await payment.locator('[name="amount"]').fill('100000');await payment.locator('[name="category"]').selectOption('food');await payment.getByRole('button').click();
  await page.getByRole('heading',{name:'가상 결제 확인',exact:true}).waitFor();assert.equal((await state()).balance,3850000);
  await click('가상 결제 확정');assert.equal((await state()).balance,3752000);assert.equal((await state()).card.benefits.totalDiscount,2000);
  await click('결제 취소 미리보기');await page.getByRole('heading',{name:'가상 결제 취소 확인',exact:true}).waitFor();
  await click('가상 결제 취소 확정');assert.equal((await state()).balance,3850000);assert.equal((await state()).card.benefits.totalDiscount,0);
  if(!await page.locator('form[data-form="chat"] input').isVisible())await click('AI 챗봇');
  const chat=page.locator('form[data-form="chat"]');await chat.locator('input').fill('온결 무브 체크로 바꿔줘');await chat.getByRole('button',{name:'보내기',exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});
  await page.locator('.chat-tasks').getByRole('button',{name:'가상 카드 상품 변경 확정',exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});
  assert.equal((await state()).card.benefits.product.id,'CHECK-MOVE');assert.equal((await state()).balance,3850000);
  await click('채팅 닫기');await click('체크카드 상품 비교');
  for(const width of [320,390,768,1440]){await page.setViewportSize({width,height:900});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'card product overflow '+width);}
  await page.setViewportSize({width:390,height:844});await page.screenshot({path:'test-results/card-products-mobile.png',fullPage:false});
  const previous=(await state()).card.demoCardNumber;
  const shopping=page.locator('[data-card-product-id="CHECK-SHOP"]');
  await shopping.getByRole('button',{name:'가상 체크카드 발급 미리보기',exact:true}).click();
  await page.getByRole('heading',{name:'새 가상 체크카드 발급 확인'}).waitFor();
  assert.equal((await state()).card.demoCardNumber,previous);
  await click('가상 체크카드 발급 확정');
  const issued=(await state()).card;
  assert.notEqual(issued.demoCardNumber,previous);
  assert.equal(issued.benefits.product.id,'CHECK-SHOP');
  await click('나의 카드 보기');
  await page.getByText('시연 카드번호 확인',{exact:true}).click();
  await page.getByText(issued.demoCardNumber,{exact:true}).waitFor();
  if(!await chat.locator('input').isVisible())await click('AI 챗봇');
  await chat.locator('input').fill('온결 무브 체크 발급해줘');
  await chat.getByRole('button',{name:'보내기',exact:true}).click();
  const approval=page.locator('.chat-tasks').getByRole('button',{name:'가상 체크카드 발급 확정',exact:true});
  await approval.waitFor();
  assert.equal((await state()).card.demoCardNumber,issued.demoCardNumber);
  await approval.click();
  await page.locator('#notice').waitFor({state:'hidden'});
  assert.equal((await state()).card.benefits.product.id,'CHECK-MOVE');
  console.log('PASS: 가상 체크카드 발급 확인 후 새 번호 표시');
  assert.deepEqual(errors,[]);console.log('PASS: 카드 4종·혜택 계산·별도 승인 변경·즉시 할인·실제 출금·취소 환급·채팅 변경·320~1440px');
 }catch(error){const page=browser?.contexts()[0]?.pages()[0];if(page){fs.mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/card-products-failure.png',fullPage:true}).catch(()=>{});console.error(await page.locator('body').innerText({timeout:1500}).catch(()=>''));}throw error;}
 finally{await browser?.close();await server.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
