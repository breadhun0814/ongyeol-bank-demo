const assert=require('node:assert/strict'),fs=require('node:fs');
const {chromium}=require(process.env.BANK_PLAYWRIGHT || '@playwright/test');
const {startTestServer}=require('../scripts/test-server.cjs');
async function main(){
 const server=await startTestServer();let browser,page;
 try{
  browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});page=await browser.newPage({baseURL:server.url,viewport:{width:1440,height:1000}});page.setDefaultTimeout(15000);
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  const token=(await(await page.request.post('/api/login',{data:{role:'personal',password:'demo-bank'}})).json()).token;
  async function post(name,data={}){const r=await page.request.post('/api/'+name,{data,headers:{Authorization:'Bearer '+token}});assert.equal(r.status(),200,await r.text());return r.json();}
  async function approve(name,data){const p=await post(name+'-preview',data);return post(name+'-confirm',{id:p.id});}
  async function click(name,scope=page){await scope.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});}
  const first=await approve('checking-open',{name:'생활비 통장'}),second=await approve('checking-open',{name:'새 카드 계좌'});
  await approve('own-move',{fromAccountId:'DEMO-CHECKING',toAccountId:first.id,amount:200000});await approve('own-move',{fromAccountId:'DEMO-CHECKING',toAccountId:second.id,amount:100000});
  const original=await approve('savings-open',{productId:'DEMO-FIXED-6',amount:50000});await approve('card-product',{productId:'CHECK-DAILY'});
  await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('전체');await click('출금 계좌 연결');
  async function bind(service,id){const form=page.locator(`form[data-form="everyday-funding"][data-service="${service}"]`);await form.locator('[name="accountId"]').selectOption(id);await form.locator('[name="reason"]').fill('새 출금 연결 <검토>');await click('출금 계좌 연결 미리보기',form);await click('출금 계좌 연결 변경 확정');}
  await bind('card',first.id);await bind('savings',first.id);assert.equal((await post('savings-account-detail',{id:original.id})).account.sourceAccountId,'DEMO-CHECKING');
  fs.mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/funding-settings-desktop.png',fullPage:true});assert.equal(await page.locator('#main script').count(),0);
  await click('카드');await page.getByText('가상 결제 체험',{exact:true}).click();const payment=page.locator('form[data-form="card-payment"]');await payment.locator('[name="merchant"]').fill('가상 식당');await payment.locator('[name="amount"]').fill('100000');await payment.locator('[name="category"]').selectOption('food');await click('가상 결제 미리보기',payment);
  assert.equal((await post('checking-detail',{id:first.id})).account.balance,200000);await click('가상 결제 확정');assert.equal((await post('checking-detail',{id:first.id})).account.balance,102000);
  await click('출금 계좌 연결 관리');await bind('card',second.id);await click('카드');await click('결제 취소 미리보기');assert((await page.locator('#main').innerText()).includes('환급 계좌'));assert((await page.locator('#main').innerText()).includes('생활비 통장'));await click('가상 결제 취소 확정');assert.equal((await post('checking-detail',{id:first.id})).account.balance,200000);assert.equal((await post('checking-detail',{id:second.id})).account.balance,100000);
  await click('전체');await click('금융상품몰');await click('상품 자세히',page.locator('[data-product-id="DEMO-FIXED-6"]'));
  let join=page.locator('form[data-form="product-join"]');assert.equal(await join.locator('[name="sourceAccountId"]').inputValue(),first.id);await join.locator('[name="sourceAccountId"]').selectOption(second.id);await join.locator('[name="amount"]').fill('10000');await join.locator('[name="terms"]').check();await click('가입 내용 미리보기',join);assert.equal((await post('state')).savings.deposits.length,1);
  await join.locator('[name="sourceAccountId"]').selectOption(first.id);assert.equal(await page.getByRole('button',{name:'가상 예금 가입 확정',exact:true}).count(),0);
  await join.locator('[name="sourceAccountId"]').selectOption(second.id);await click('가입 내용 미리보기',join);assert(await join.locator('[name="terms"]').isChecked());await join.locator('[name="terms"]').uncheck();assert.equal(await page.getByRole('button',{name:'가상 예금 가입 확정',exact:true}).count(),0);await join.locator('[name="terms"]').check();await click('가입 내용 미리보기',join);await click('가상 예금 가입 확정');
  const created=(await post('state')).savings.deposits.find(d=>d.id!==original.id);assert.equal(created.sourceAccountId,second.id);assert.equal((await post('checking-detail',{id:second.id})).account.balance,90000);
  await click('전체');await click('금융 생활');assert((await page.locator('#main').innerText()).includes('입출금 전체 예상 합계'));assert((await page.locator('.funding-projections').innerText()).includes('생활비 통장'));assert((await page.locator('.funding-projections').innerText()).includes('새 카드 계좌'));
  await click('전체');await click('출금 계좌 연결');for(const width of [320,390,768,1440]){await page.setViewportSize({width,height:900});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'funding overflow '+width);}
  await page.setViewportSize({width:390,height:844});await page.screenshot({path:'test-results/funding-settings-mobile.png',fullPage:true});assert.deepEqual(errors,[]);
  console.log('PASS: 업무별 출금 연결·미리보기 무출금·사유 이력·카드 원 계좌 환급·기존 계약·명시 계좌 가입·계좌 변경 후 승인 초기화·계좌별 예상 잔액·320~1440px');
 }catch(error){if(page){console.error(await page.locator('body').innerText().catch(()=>''));await page.screenshot({path:'test-results/funding-ui-failure.png',fullPage:true}).catch(()=>{});}throw error;}
 finally{await browser?.close();await server.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
