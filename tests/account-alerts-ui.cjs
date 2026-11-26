const assert=require('node:assert/strict'),fs=require('node:fs');
const {chromium}=require(process.env.BANK_PLAYWRIGHT || '@playwright/test'),{startTestServer}=require('../scripts/test-server.cjs');
async function main(){
 const server=await startTestServer();let browser,page;
 try{
  browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});page=await browser.newPage({baseURL:server.url,viewport:{width:1440,height:1000}});page.setDefaultTimeout(15000);
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  const token=(await(await page.request.post('/api/login',{data:{role:'personal',password:'demo-bank'}})).json()).token;
  async function post(name,data={}){const r=await page.request.post('/api/'+name,{data,headers:{Authorization:'Bearer '+token}});assert.equal(r.status(),200,await r.text());return r.json();}
  async function approve(name,data){const p=await post(name+'-preview',data);return post(name+'-confirm',{id:p.id});}
  async function click(name,scope=page){await scope.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});}
  const source=await approve('checking-open',{name:'알림 생활비 통장'});await approve('own-move',{fromAccountId:'DEMO-CHECKING',toAccountId:source.id,amount:100000});
  await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('전체');await click('맞춤 알림');
  let form=page.locator('form[data-form="alert"]');await form.locator('[name="accountId"]').selectOption(source.id);await form.locator('[name="name"]').fill('생활비 잔액선');await form.locator('[name="threshold"]').fill('50000');await click('알림 조건 저장',form);
  await approve('own-move',{fromAccountId:source.id,toAccountId:'DEMO-CHECKING',amount:60000});await click('전체');await click('맞춤 알림');let alerts=await post('alert-list');assert.equal(alerts.events.length,1);assert.equal(alerts.events[0].accountId,source.id);assert((await page.locator('#main').innerText()).includes('40,000원'));
  fs.mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/account-alerts-desktop.png',fullPage:true});
  await approve('own-move',{fromAccountId:source.id,toAccountId:'DEMO-CHECKING',amount:40000});await click('전체');await click('입출금계좌 관리');await click('계좌 해지 미리보기',page.locator(`[data-checking-id="${source.id}"]`));assert((await page.locator('.everyday-preview').innerText()).includes('함께 중지할 맞춤 알림'));assert((await page.locator('.everyday-preview').innerText()).includes('생활비 잔액선'));await click('입출금계좌 해지 확정');
  await click('전체');await click('맞춤 알림');alerts=await post('alert-list');assert.equal(alerts.rules[0].enabled,false);assert.equal(alerts.events.length,1);assert.equal(await page.getByRole('button',{name:'알림 켜기',exact:true}).count(),0);
  await click('조건 수정');form=page.locator('form[data-form="alert"]');assert.equal(await form.locator('[name="accountId"]').inputValue(),'');await form.locator('[name="kind"]').selectOption('large-outgoing');form=page.locator('form[data-form="alert"]');assert.equal(await form.locator('[name="accountId"]').inputValue(),'');await click('알림 조건 변경 저장',form);assert.equal((await post('alert-list')).rules[0].accountId,source.id);
  await form.locator('[name="accountId"]').selectOption('DEMO-CHECKING');await form.locator('[name="sourceKind"]').selectOption('bill');await form.locator('[name="threshold"]').fill('1000');await form.locator('[name="enabled"]').check();await click('알림 조건 변경 저장',form);alerts=await post('alert-list');assert.equal(alerts.rules[0].accountId,'DEMO-CHECKING');assert.equal(alerts.rules[0].sourceKind,'bill');assert.equal(alerts.events[0].accountId,source.id);
  for(const width of [320,390,768,1440]){await page.setViewportSize({width,height:900});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'account alerts overflow '+width);}
  await page.setViewportSize({width:390,height:844});await page.screenshot({path:'test-results/account-alerts-mobile.png',fullPage:true});assert.deepEqual(errors,[]);
  console.log('PASS: 알림 대상 계좌·내 계좌 이동의 기준 하락·실제 발생 계좌·계좌 해지 전 선언/자동 중지·발생 이력 보존·새 대상 명시 선택·320~1440px');
 }catch(error){if(page){console.error(await page.locator('body').innerText().catch(()=>''));await page.screenshot({path:'test-results/account-alerts-ui-failure.png',fullPage:true}).catch(()=>{});}throw error;}
 finally{await browser?.close();await server.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
