const assert=require('node:assert/strict');
const fs=require('node:fs');
const {chromium}=require(process.env.BANK_PLAYWRIGHT||'@playwright/test');
const {startTestServer}=require('../scripts/test-server.cjs');

async function main(){
 const server=await startTestServer();let browser;
 try{
  browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});
  const page=await browser.newPage({baseURL:server.url,viewport:{width:1440,height:1050}});page.setDefaultTimeout(15000);
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  const login=async role=>(await(await page.request.post('/api/login',{data:{role,password:'demo-bank'}})).json()).token;
  const token=await login('personal'),admin=await login('admin');
  async function post(name,data={},auth=token){const r=await page.request.post('/api/'+name,{data,headers:{Authorization:'Bearer '+auth}});assert.equal(r.status(),200,await r.text());return r.json();}
  async function approve(name,data){const p=await post(name+'-preview',data);return post(name+'-confirm',{id:p.id});}
  async function click(name,scope=page){await scope.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});}
  async function submit(form){await form.locator('button:not([type]),button[type="submit"]').first().click();await page.locator('#notice').waitFor({state:'hidden'});}
  const initial=(await post('state')).clockDate,offset=days=>{const d=new Date(initial+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+days);return d.toISOString().slice(0,10);};
  const extra=await approve('checking-open',{name:'자동모으기 통장'});
  const goal=await approve('goal-open',{name:'여행 <img src=x onerror="window.__goalInjected=1">'.slice(0,40),target:25000,targetDate:offset(300)});
  await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('전체');await click('목표저축');await click('목표 상세·거래내역');
  await page.getByText('매달 자동모으기 등록',{exact:true}).click();
  let form=page.locator('form[data-form="everyday-goal-auto"]');
  await form.locator('select[name="accountId"]').selectOption(extra.id);
  await form.getByLabel('매달 모을 금액 (원)',{exact:true}).fill('10000');
  await form.getByLabel('첫 모으기 날짜',{exact:true}).fill(offset(1));await form.getByLabel('남은 시도 횟수',{exact:true}).fill('3');
  await form.getByLabel('등록·변경 사유',{exact:true}).fill('합성 승인 <script>window.__goalInjected=1</script>');await submit(form);
  let preview=page.getByRole('region',{name:'업무 미리보기'}); // section has an accessible label
  assert.match(await preview.innerText(),/최대 시도 횟수·금액/);assert.match(await preview.innerText(),/25,000원/);
  assert.equal((await post('goal-detail',{id:goal.id})).goal.automatic,null);
  await click('매달 자동모으기 등록·변경 확정');
  assert.equal((await post('goal-detail',{id:goal.id})).goal.balance,0);
  await post('clock',{days:1},admin);await click('목표저축');await click('목표 상세·거래내역');
  assert.match(await page.locator('[data-goal-auto]').innerText(),/잔액 부족 · 재시도 없음/);
  await approve('own-move',{fromAccountId:'DEMO-CHECKING',toAccountId:extra.id,amount:20000});
  const g=(await post('goal-detail',{id:goal.id})).goal;
  const edit=page.locator('form[data-form="everyday-goal-edit"]');await edit.getByLabel('목표 금액 (원)',{exact:true}).fill('30000');await submit(edit);
  // Balance transfer happened after the detail loaded; goal revision is still current.
  assert.match(await page.locator('[data-goal-auto]').innerText(),/재확인 필요/);
  await page.getByText('자동모으기 조건 변경·재등록',{exact:true}).click();form=page.locator('form[data-form="everyday-goal-auto"]');
  await form.getByLabel('첫 모으기 날짜',{exact:true}).fill(offset(2));await form.getByLabel('남은 시도 횟수',{exact:true}).fill('2');await form.getByLabel('등록·변경 사유',{exact:true}).fill('목표 변경 재승인');await submit(form);
  // Any edit after preview invalidates the ready approval.
  await form.getByLabel('매달 모을 금액 (원)',{exact:true}).fill('9000');assert.equal(await page.locator('.everyday-preview').count(),0);
  await submit(form);await click('매달 자동모으기 등록·변경 확정');
  await post('clock',{days:1},admin);await click('목표저축');await click('목표 상세·거래내역');
  assert.equal((await post('goal-detail',{id:goal.id})).goal.balance,9000);
  form=page.locator('form[data-form="everyday-goal-auto-stop"]');await form.getByLabel('자동모으기 중지 사유',{exact:true}).fill('합성 중지');await submit(form);
  await click('매달 자동모으기 중지 확정');assert.match(await page.locator('[data-goal-auto]').innerText(),/중지/);
  assert.match(await page.locator('#main').innerText(),/자동모으기 승인·실행 이력/);
  assert.match(await page.locator('#main').innerText(),/잔액 부족 · 재시도 없음/);
  assert.equal(await page.evaluate(()=>window.__goalInjected),undefined);
  for(const width of [320,390,768,1440]){
   await page.setViewportSize({width,height:950});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'goal automatic overflow '+width);
  }
  fs.mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/goal-automatic-desktop.png',fullPage:true});
  await page.setViewportSize({width:390,height:844});await page.evaluate(()=>scrollTo(0,0));await page.screenshot({path:'test-results/goal-automatic-mobile.png',fullPage:true});
  // A closed previous source must require another explicit source selection.
  await approve('goal-move',{id:goal.id,accountId:extra.id,amount:9000,direction:'withdraw'});
  const balance=(await post('checking-detail',{id:extra.id})).account.balance;
  await approve('own-move',{fromAccountId:extra.id,toAccountId:'DEMO-CHECKING',amount:balance});await approve('checking-close',{id:extra.id});
  await click('목표저축');await click('목표 상세·거래내역');await page.getByText('자동모으기 조건 변경·재등록',{exact:true}).click();
  assert.equal(await page.locator('form[data-form="everyday-goal-auto"] select[name="accountId"]').inputValue(),'');
  for(let i=0;i<51;i++){
   const current=(await post('goal-detail',{id:goal.id})).goal;
   await approve('goal-auto',{id:goal.id,revision:current.automatic.revision,accountId:'DEMO-CHECKING',amount:1,firstDate:offset(3),remainingRuns:1,reason:'전체 이력 검토 '+i});
  }
  await click('목표저축');await click('목표 상세·거래내역');
  const older=page.getByRole('button',{name:'이전 자동모으기 이력 더 보기',exact:true});assert.equal(await older.count(),1);
  await click('이전 자동모으기 이력 더 보기');assert.equal(await older.count(),0);assert(await page.evaluate(()=>document.activeElement.hasAttribute('data-auto-sequence')));
  const originalApproval=page.locator('.everyday-history').filter({hasText:'등록 · 진행 중'}).last();
  await originalApproval.locator('summary').click();assert.match(await originalApproval.innerText(),/합성 승인 <script>/);
  assert.match(await originalApproval.innerText(),/자동모으기 통장/);
  assert.equal(await page.evaluate(()=>window.__goalInjected),undefined);
  assert.deepEqual(errors,[]);
  console.log('PASS: 월 자동모으기 명시 계좌/승인·미리보기 무출금·부족 회차·목표 변경 중지·재승인·입력 시 승인 무효·실행/중지 이력·해지 계좌 새 선택·문자 보존·320~1440px');
 }catch(e){const page=browser?.contexts()[0]?.pages()[0];if(page){fs.mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/goal-automatic-failure.png',fullPage:true}).catch(()=>{});console.error(await page.locator('body').innerText().catch(()=>''));}throw e;}
 finally{await browser?.close();await server.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
