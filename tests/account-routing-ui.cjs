const assert=require('node:assert/strict'),fs=require('node:fs');
const {chromium}=require(process.env.BANK_PLAYWRIGHT || '@playwright/test');
const {startTestServer}=require('../scripts/test-server.cjs');
async function main(){
 const server=await startTestServer();let browser,page;
 try{
  browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});
  page=await browser.newPage({baseURL:server.url,viewport:{width:1440,height:1000}});page.setDefaultTimeout(15000);
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  const login=async role=>(await(await page.request.post('/api/login',{data:{role,password:'demo-bank'}})).json()).token;
  const token=await login('personal'),admin=await login('admin');
  async function post(name,data={},auth=token){const r=await page.request.post('/api/'+name,{data,headers:{Authorization:'Bearer '+auth}});assert.equal(r.status(),200,await r.text());return r.json();}
  async function approve(name,data){const p=await post(name+'-preview',data);return post(name+'-confirm',{id:p.id});}
  async function click(name,scope=page){await scope.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});}
  const account=await approve('checking-open',{name:'정기 출금 통장'});
  await approve('own-move',{fromAccountId:'DEMO-CHECKING',toAccountId:account.id,amount:80000});
  await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();
  await click('가상 이체');await click('1회 예약');
  let form=page.locator('form[data-form="schedule"]');await form.locator('[name="sourceAccountId"]').selectOption(account.id);
  await form.locator('[name="recipient"]').fill('예약 고객');await form.locator('[name="amount"]').fill('10000');await click('예약 이체 미리보기',form);
  assert.equal((await post('state')).schedules.length,0);assert((await page.locator('#main').innerText()).includes('정기 출금 통장'));await click('예약 확정');
  await click('반복 이체');form=page.locator('form[data-form="recurring"]');await form.locator('[name="sourceAccountId"]').selectOption(account.id);
  await form.locator('[name="recipient"]').fill('반복 고객');await form.locator('[name="amount"]').fill('20000');await form.locator('[name="unit"]').selectOption('day');await form.locator('[name="remainingRuns"]').fill('2');
  await click('반복 이체 미리보기',form);assert.equal((await post('state')).recurringPlans.length,0);await click('반복 이체 등록 확정');
  const forecast=(await post('financial-summary',{horizon:7})).projection;assert.equal(forecast.accountProjections.find(a=>a.id===account.id).projectedBalance,30000);
  await post('clock',{days:1},admin);assert.equal((await post('checking-detail',{id:account.id})).account.balance,50000);
  await page.reload();await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('가상 이체');await click('반복 이체');await click('변경');
  form=page.locator('form[data-form="recurring"]');assert.equal(await form.locator('[name="sourceAccountId"]').inputValue(),account.id);await form.locator('[name="sourceAccountId"]').selectOption('DEMO-CHECKING');await form.locator('[name="amount"]').fill('15000');await form.locator('[name="remainingRuns"]').fill('1');await click('반복 이체 변경 미리보기',form);await click('반복 이체 변경 확정');
  await post('clock',{days:1},admin);await page.reload();await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('가상 이체');await click('반복 이체');await click('실행·변경 이력');
  const plan=(await post('state')).recurringPlans[0],history=await post('recurring-history',{planId:plan.id});assert.deepEqual(history.executions.map(e=>e.sourceAccountId),['DEMO-CHECKING',account.id]);
  fs.mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/account-routing-history-desktop.png',fullPage:true});
  for(const width of [320,390,768,1440]){await page.setViewportSize({width,height:900});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'account routing overflow '+width);}
  await page.setViewportSize({width:1440,height:1000});await click('전체');await click('내 업무·양식');await click('직접 단계 구성');
  const editor=page.locator('form[data-form="work-editor"]');await editor.locator('[name="sourceAccountId-0"]').selectOption(account.id);await editor.locator('[name="recipient-0"]').fill('업무 고객');await editor.locator('[name="amount-0"]').fill('5000');await click('업무 계획 저장',editor);await click('다음 단계 미리보기');
  assert((await page.locator('#main').innerText()).includes('정기 출금 통장'));assert.equal((await post('checking-detail',{id:account.id})).account.balance,50000);await click('이 단계 확정');assert.equal((await post('checking-detail',{id:account.id})).account.balance,45000);
  await page.setViewportSize({width:390,height:844});await page.screenshot({path:'test-results/account-routing-work-mobile.png',fullPage:true});assert.deepEqual(errors,[]);
  console.log('PASS: 예약/반복 출금 계좌 선택·미리보기 무출금·미래만 계좌 변경·이력·예정 잔액·저장 업무 계좌·320~1440px');
 }catch(error){if(page){console.error(await page.locator('body').innerText().catch(()=>''));await page.screenshot({path:'test-results/account-routing-ui-failure.png',fullPage:true}).catch(()=>{});}throw error;}
 finally{await browser?.close();await server.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
