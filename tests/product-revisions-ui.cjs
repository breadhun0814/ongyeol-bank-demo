const assert=require('node:assert/strict');
const fs=require('node:fs');
const {chromium}=require(process.env.BANK_PLAYWRIGHT||'@playwright/test');
const {startTestServer}=require('../scripts/test-server.cjs');
async function main(){
 const server=await startTestServer();let browser;
 try{
  browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});
  const adminPage=await browser.newPage({baseURL:server.url,viewport:{width:1440,height:1000}}),personal=await browser.newPage({baseURL:server.url,viewport:{width:1440,height:1000}});
  const errors=[];for(const page of [adminPage,personal]){page.setDefaultTimeout(15000);page.on('pageerror',e=>errors.push(e.message));}
  const admin=(await(await adminPage.request.post('/api/login',{data:{role:'admin',password:'demo-bank'}})).json()).token;
  const token=(await(await personal.request.post('/api/login',{data:{role:'personal',password:'demo-bank'}})).json()).token;
  async function post(name,data={},auth=token){const r=await personal.request.post('/api/'+name,{data,headers:{Authorization:'Bearer '+auth}});assert.equal(r.status(),200,await r.text());return r.json();}
  async function approve(name,data){const p=await post(name+'-preview',data);return post(name+'-confirm',{id:p.id});}
  async function click(page,name,scope=page){await scope.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});}
  const old=await approve('savings-open',{productId:'DEMO-FIXED-6',amount:100000});
  await personal.goto('/');await personal.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();
  await adminPage.goto('/');await adminPage.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await adminPage.locator('#role').selectOption('admin');await adminPage.getByRole('heading',{name:'시연 데이터 관리',exact:true}).waitFor();await click(adminPage,'상품 조건 관리');
  await adminPage.getByRole('heading',{name:'상품 조건 관리',exact:true}).waitFor();
  let editor=adminPage.locator('form[data-form="product-admin-revision"]');await editor.locator('[name="annualBps"]').fill('4.25');await editor.locator('[name="reason"]').fill('가상 금리 조정 <검토>');await click(adminPage,'상품 조건 개정 미리보기',editor);
  assert.equal((await post('product-detail',{productId:'DEMO-FIXED-6'})).product.annualBps,300);
  fs.mkdirSync('test-results',{recursive:true});await adminPage.screenshot({path:'test-results/product-revision-preview-desktop.png',fullPage:true});
  await click(adminPage,'상품 조건 개정 확정');assert.equal((await post('product-detail',{productId:'DEMO-FIXED-6'})).product.annualBps,425);
  await click(personal,'금융상품몰');await click(personal,'상품 자세히',personal.locator('[data-product-id="DEMO-FIXED-6"]'));
  assert((await personal.locator('#main').innerText()).includes('조건 v2'));assert((await personal.locator('#main').innerText()).includes('4.25%'));
  const join=personal.locator('form[data-form="product-join"]');await join.locator('[name="amount"]').fill('100000');await join.locator('[name="terms"]').check();await click(personal,'가입 내용 미리보기',join);
  assert.equal((await post('state')).savings.deposits.length,1);await click(personal,'가상 예금 가입 확정');
  assert.equal((await post('state')).savings.deposits.find(r=>r.id!==old.id).contract.version,2);
  const current=(await post('product-admin-list',{},admin)).clockDate;const future=new Date(current+'T12:00:00Z');future.setUTCDate(future.getUTCDate()+2);
  editor=adminPage.locator('form[data-form="product-admin-revision"]');await editor.locator('[name="annualBps"]').fill('4.50');await editor.locator('[name="effectiveDate"]').fill(future.toISOString().slice(0,10));await editor.locator('[name="reason"]').fill('향후 금리 예약');await click(adminPage,'상품 조건 개정 미리보기',editor);await click(adminPage,'상품 조건 개정 확정');
  assert.equal((await post('product-detail',{productId:'DEMO-FIXED-6'})).product.annualBps,425);
  const cancellation=adminPage.locator('form[data-form="product-admin-cancel"]');await cancellation.locator('[name="reason"]').fill('예약 재검토');await click(adminPage,'개정 예약 취소 미리보기',cancellation);await click(adminPage,'상품 개정 예약 취소 확정');
  assert((await adminPage.locator('#main').innerText()).includes('예약 취소'));
  editor=adminPage.locator('form[data-form="product-admin-revision"]');await editor.locator('[name="annualBps"]').fill('4.50');await editor.locator('[name="effectiveDate"]').fill(future.toISOString().slice(0,10));await editor.locator('[name="reason"]').fill('예약 다시 등록');await click(adminPage,'상품 조건 개정 미리보기',editor);await click(adminPage,'상품 조건 개정 확정');
  await post('clock',{days:2},admin);await click(adminPage,'상품 목록 새로고침');assert((await adminPage.locator('#main').innerText()).includes('현재 신규 조건'));
  assert.equal((await post('product-detail',{productId:'DEMO-FIXED-6'})).product.version,4);
  assert.deepEqual((await post('savings-account-detail',{id:old.id})).account.contract,old.contract);
  editor=adminPage.locator('form[data-form="product-admin-revision"]');await editor.locator('[name="availableForNew"]').uncheck();await editor.locator('[name="reason"]').fill('신규 판매 일시 중지');await click(adminPage,'상품 조건 개정 미리보기',editor);await click(adminPage,'상품 조건 개정 확정');
  await click(personal,'상품몰로 돌아가기');await click(personal,'상품 자세히',personal.locator('[data-product-id="DEMO-FIXED-6"]'));assert(await personal.getByRole('button',{name:'가입 내용 미리보기',exact:true}).isDisabled());assert((await personal.locator('#main').innerText()).includes('신규 가입을 중지'));
  const select=adminPage.locator('form[data-form="product-admin-select"]');await select.locator('select').selectOption('card|CHECK-DAILY');await click(adminPage,'상품 조건 불러오기',select);
  editor=adminPage.locator('form[data-form="product-admin-revision"]');await editor.locator('[name="rateBps"]').fill('5.00');await editor.locator('[name="monthlyCap"]').fill('5000');await editor.locator('[name="reason"]').fill('가상 카드 혜택 조정');await click(adminPage,'상품 조건 개정 미리보기',editor);await click(adminPage,'상품 조건 개정 확정');
  await click(personal,'상품몰로 돌아가기');await click(personal,'체크카드 상품 4종');const daily=personal.locator('[data-card-product-id="CHECK-DAILY"]');assert((await daily.innerText()).includes('5.00%'));assert((await daily.innerText()).includes('조건 v2'));await click(personal,'이 카드로 변경 미리보기',daily);await click(personal,'가상 카드 상품 변경 확정');assert.equal((await post('state')).card.benefits.product.version,2);
  for(const page of [adminPage,personal])for(const width of [320,390,768,1440]){await page.setViewportSize({width,height:900});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'product revision overflow '+width);}
  await adminPage.screenshot({path:'test-results/product-revision-admin-desktop.png',fullPage:true});await adminPage.setViewportSize({width:390,height:844});await adminPage.evaluate(()=>scrollTo(0,0));await adminPage.screenshot({path:'test-results/product-revision-admin-mobile.png',fullPage:false});
  assert.equal(await adminPage.locator('#main script').count(),0);assert.deepEqual(errors,[]);
  console.log('PASS: 관리자 개정·명시 승인·미래 적용/예약 취소·기존 계약·판매 중지·카드 새 조건·조건 버전·320~1440px');
 }catch(error){if(browser){for(const [i,page] of browser.contexts().flatMap(c=>c.pages()).entries()){fs.mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/product-revision-failure-'+i+'.png',fullPage:true}).catch(()=>{});console.error(await page.locator('body').innerText({timeout:1500}).catch(()=>''));}}throw error;}
 finally{await browser?.close();await server.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
