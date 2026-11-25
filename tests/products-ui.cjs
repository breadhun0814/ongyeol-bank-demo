const assert=require('node:assert/strict');
const {chromium}=require(process.env.BANK_PLAYWRIGHT||'@playwright/test');
const fs=require('node:fs');
const {startTestServer}=require('../scripts/test-server.cjs');

async function main(){
 const server=await startTestServer();let browser;
 try{
  browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});
  const page=await browser.newPage({baseURL:server.url,viewport:{width:1440,height:1050}});
  page.setDefaultTimeout(12000);
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  const click=async name=>{await page.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});};
  const token=(await(await page.request.post('/api/login',{data:{role:'personal',password:'demo-bank'}})).json()).token;
  async function post(name,data={}){const r=await page.request.post('/api/'+name,{data,headers:{Authorization:'Bearer '+token}});assert.equal(r.status(),200,await r.text());return r.json();}
  await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();
  await click('금융상품몰');await page.getByRole('heading',{name:'금융상품몰',exact:true}).waitFor();
  assert.equal(await page.locator('.bank-product').count(),12);
  fs.mkdirSync('test-results',{recursive:true});
  await page.screenshot({path:'test-results/products-mall-desktop.png',fullPage:true});
  const search=page.locator('form[data-form="product-search"]');
  await search.locator('[name="query"]').fill('여행');await search.getByRole('button',{name:'상품 찾기',exact:true}).click();
  await page.getByRole('heading',{name:'조회 상품 1개',exact:true}).waitFor();
  const travel=page.locator('[data-product-id="DEMO-MONTHLY-6-TRAVEL"]');
  await travel.getByRole('button',{name:'관심상품 저장',exact:true}).click();
  await travel.getByRole('button',{name:'관심상품 해제',exact:true}).waitFor();
  await travel.getByRole('button',{name:'비교 담기',exact:true}).click();
  await click('검색 조건 초기화');
  await page.locator('[data-product-id="DEMO-FIXED-12"]').getByRole('button',{name:'비교 담기',exact:true}).click();
  await click('선택한 상품 비교');await page.getByRole('heading',{name:'상품 나란히 비교',exact:true}).waitFor();
  const compare=page.locator('form[data-form="product-compare-calculate"]');
  await compare.locator('input').fill('200000');await compare.getByRole('button').click();
  await page.locator('.compare-grid .product-estimate').first().waitFor();
  assert.equal(await page.locator('.compare-grid .product-estimate').count(),2);
  await page.screenshot({path:'test-results/products-comparison-desktop.png',fullPage:true});
  await page.locator('.compare-grid>section').filter({has:page.getByRole('heading',{name:'온결 여행 적금',exact:true})}).getByRole('button',{name:'이 상품 자세히',exact:true}).click();
  await page.getByRole('heading',{name:'온결 여행 적금',exact:true}).waitFor();
  const calc=page.locator('form[data-form="product-calculate"]');
  await calc.locator('[name="amount"]').fill('200000');await calc.locator('[name="earlyDays"]').fill('30');await calc.getByRole('button').click();
  await page.getByRole('heading',{name:'30일 뒤 중도 해지 가정',exact:true}).waitFor();
  assert.equal((await post('state')).balance,3850000);
  await page.screenshot({path:'test-results/products-detail-desktop.png',fullPage:true});
  const join=page.locator('form[data-form="product-join"]');
  await join.locator('input[type="checkbox"]').check();await join.getByRole('button').click();
  await page.getByRole('heading',{name:'예금 가입 내용을 확인해 주세요',exact:true}).waitFor();
  assert.equal((await post('state')).balance,3850000);
  await click('가상 예금 가입 확정');
  assert.equal((await post('state')).balance,3650000);
  await click('계좌');await click('계약 상세·납입 일정');
  await page.getByRole('heading',{name:'예·적금 계약 상세',exact:true}).waitFor();
  assert.equal(await page.locator('.payment-schedule li').count(),6);
  await page.locator('form[data-form="savings-nickname"] input').fill('여름 여행 준비');
  await click('계좌 별명 저장');await page.getByRole('heading',{name:'여름 여행 준비',exact:true}).waitFor();
  await page.screenshot({path:'test-results/products-contract-desktop.png',fullPage:true});
  assert.equal((await post('state')).balance,3650000);
  await click('홈');await click('금융상품몰');
  for(const width of [320,390,768,1440]){
   await page.setViewportSize({width,height:900});
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'product overflow '+width);
   if(width===390)await page.screenshot({path:'test-results/products-mall-mobile.png',fullPage:false});
  }
  await page.setViewportSize({width:390,height:844});
  await page.locator('[data-product-id="DEMO-MONTHLY-6-TRAVEL"]').getByRole('button',{name:'상품 자세히',exact:true}).click();
  const mobileTitle=page.getByRole('heading',{name:'온결 여행 적금',level:1,exact:true});
  await mobileTitle.waitFor();
  assert(await mobileTitle.evaluate(e=>e.getBoundingClientRect().top>=0&&e.getBoundingClientRect().top<innerHeight),'product navigation starts at detail title');
  for(const width of [320,390]){await page.setViewportSize({width,height:844});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'detail overflow '+width);}
  await page.screenshot({path:'test-results/products-detail-mobile.png',fullPage:false});
  await click('상품몰로 돌아가기');await click('AI 챗봇');
  await page.locator('.chat-settings summary').click();await page.locator('#ai-mode').selectOption('rules');
  const chat=async text=>{const form=page.locator('form[data-form="chat"]');await form.locator('input').fill(text);await form.getByRole('button',{name:'보내기',exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});};
  await chat('온결 첫걸음 적금 매달 1만 원 가입해줘');
  await page.locator('.chat-tasks').getByRole('button',{name:'가상 예금 가입 확정',exact:true}).waitFor();
  assert.equal((await post('state')).balance,3650000);
  await page.screenshot({path:'test-results/products-chat-approval-mobile.png',fullPage:true});
  await page.locator('.chat-tasks').getByRole('button',{name:'가상 예금 가입 확정',exact:true}).click();
  await page.locator('#notice').waitFor({state:'hidden'});
  assert.equal((await post('state')).balance,3640000);
  await page.keyboard.press('Escape');
  await page.locator('#role').selectOption('personal-2');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();
  await click('금융상품몰');
  await page.locator('form[data-form="product-search"] [name="favoritesOnly"]').check();
  await click('상품 찾기');await page.getByRole('heading',{name:'조회 상품 0개',exact:true}).waitFor();
  assert.deepEqual(errors,[]);
  console.log('PASS: 상품 12종·검색·고객별 관심상품·2종 비교·이자/중도 해지 계산·가입 전 무출금·화면과 채팅 가입·320~1440px');
 }catch(error){
  const page=browser?.contexts()[0]?.pages()[0];
  if(page){fs.mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/products-ui-failure.png',fullPage:true}).catch(()=>{});console.error(await page.locator('body').innerText({timeout:1500}).catch(()=>''));}
  throw error;
 }finally{await browser?.close();await server.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
