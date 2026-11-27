const assert=require('node:assert/strict'),fs=require('node:fs');
const {chromium}=require(process.env.BANK_PLAYWRIGHT||'@playwright/test'),{startTestServer}=require('../scripts/test-server.cjs');
async function main(){
 const server=await startTestServer();let browser,page;
 try{
  browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});page=await browser.newPage({baseURL:server.url,viewport:{width:1440,height:1000}});page.setDefaultTimeout(15000);
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  const token=(await(await page.request.post('/api/login',{data:{role:'personal',password:'demo-bank'}})).json()).token;
  async function post(name,data={}){const r=await page.request.post('/api/'+name,{data,headers:{Authorization:'Bearer '+token}});assert.equal(r.status(),200,await r.text());return r.json();}
  async function approve(name,data){const p=await post(name+'-preview',data);return post(name+'-confirm',{id:p.id});}
  async function click(name,scope=page){await scope.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});}
  const extra=await approve('checking-open',{name:'연결 확인 통장'});
  const initial=(await post('state')).clockDate,offset=days=>{const d=new Date(initial+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+days);return d.toISOString().slice(0,10);};
  const goal=await approve('goal-open',{name:'여행 자금',target:30000,targetDate:offset(300)});
  await approve('goal-auto',{id:goal.id,revision:0,accountId:extra.id,amount:10000,firstDate:offset(1),remainingRuns:3,reason:'연결 검토 합성 승인'});
  await post('alert-create',{name:'해지 때 함께 중지','kind':'large-outgoing',threshold:1,sourceKind:'all',enabled:true,accountId:extra.id});
  await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('입출금계좌 관리');
  await click('계좌 내역',page.locator(`[data-checking-id="${extra.id}"]`));
  let box=page.locator('[data-account-connections]');assert.match(await box.innerText(),/먼저 확인할 연결 1종/);
  assert.equal(await box.getByRole('button',{name:'계좌 해지 미리보기',exact:true}).count(),0);
  await box.locator('[data-connection-group="goal-auto"] summary').click();assert.match(await box.innerText(),/여행 자금/);
  await click('매달 목표 자동모으기 관리로 이동',box);await page.getByRole('heading',{name:'목표저축',exact:true}).waitFor();
  await click('입출금계좌 관리');await click('계좌 내역',page.locator(`[data-checking-id="${extra.id}"]`));
  let g=(await post('goal-detail',{id:goal.id})).goal;await approve('goal-auto-stop',{id:goal.id,revision:g.automatic.revision,reason:'다른 탭에서 중지'});
  await click('연결 업무 새로 확인');box=page.locator('[data-account-connections]');assert.match(await box.innerText(),/해지 미리보기 가능/);assert.match(await box.innerText(),/해지 때 함께 중지/);
  await click('계좌 해지 미리보기',box);assert.match(await page.locator('.everyday-preview').innerText(),/해지 때 함께 중지/);
  const scheduled=await approve('schedule',{recipient:'다른 탭의 새 예약',amount:100,days:1,sourceAccountId:extra.id});
  await click('입출금계좌 해지 확정');
  assert.equal(await page.locator('.everyday-preview').count(),0,'stale closing approval must disappear');
  box=page.locator('[data-account-connections]');assert.match(await box.innerText(),/1회 예약 이체 · 1건/);
  assert.equal((await post('checking-detail',{id:extra.id})).account.status,'사용 중');
  await box.locator('[data-connection-group="schedules"] summary').click();assert.match(await box.innerText(),/다른 탭의 새 예약/);
  for(const width of [320,390,768,1440]){await page.setViewportSize({width,height:950});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'connection overview overflow '+width);}
  fs.mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/account-connections-desktop.png',fullPage:true});
  await page.setViewportSize({width:390,height:844});await page.screenshot({path:'test-results/account-connections-mobile.png',fullPage:true});
  await approve('cancel',{scheduleId:scheduled.id});await click('연결 업무 새로 확인');box=page.locator('[data-account-connections]');await click('계좌 해지 미리보기',box);await click('입출금계좌 해지 확정');
  assert.match(await page.locator('[data-account-connections]').innerText(),/이미 해지한 계좌/);
  assert.equal((await post('alert-list')).rules[0].enabled,false);
  assert.equal((await post('goal-detail',{id:goal.id})).automaticHistory.items.length,2);
  assert.deepEqual(errors,[]);
  console.log('PASS: 계좌별 연결 업무·잔액 0원 자동모으기 제한·관리 화면 이동·동시 새 예약 뒤 해지 승인 폐기/최신 안내·알림 사전 선언/중지·기존 이력 보존·320~1440px');
 }catch(e){if(page){fs.mkdirSync('test-results',{recursive:true});console.error(await page.locator('body').innerText().catch(()=>''));await page.screenshot({path:'test-results/account-connections-failure.png',fullPage:true}).catch(()=>{});}throw e;}
 finally{await browser?.close();await server.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
