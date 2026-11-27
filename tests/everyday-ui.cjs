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
  const token=(await(await page.request.post('/api/login',{data:{role:'personal',password:'demo-bank'}})).json()).token;
  const admin=(await(await page.request.post('/api/login',{data:{role:'admin',password:'demo-bank'}})).json()).token;
  async function post(name,data={},auth=token){const r=await page.request.post('/api/'+name,{data,headers:{Authorization:'Bearer '+auth}});assert.equal(r.status(),200,await r.text());return r.json();}
  async function approve(name,data){const p=await post(name+'-preview',data);return post(name+'-confirm',{id:p.id});}
  async function click(name,scope=page){await scope.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});}
  async function submit(form){await form.locator('button[type="submit"],button:not([type])').first().click();await page.locator('#notice').waitFor({state:'hidden'});}
  const mainId='DEMO-CHECKING';
  await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();
  await click('입출금계좌 관리');
  const open=page.locator('form[data-form="everyday-open"]');await open.locator('[name="name"]').fill('생활비 통장');await submit(open);
  assert.equal((await post('checking-list')).accounts.length,1);await click('입출금계좌 개설 확정');
  let extra=(await post('checking-list')).accounts.find(a=>!a.isLinked);assert.equal(extra.balance,0);
  assert.match(extra.number,/^OG-DEMO-/);
  assert.notEqual(extra.number,(await post('checking-list')).accounts.find(a=>a.isLinked).number);
  await page.getByText(extra.number,{exact:true}).waitFor();
  const move=page.locator('form[data-form="everyday-move"]');await move.locator('[name="fromAccountId"]').selectOption(mainId);await move.locator('[name="toAccountId"]').selectOption(extra.id);await move.locator('[name="amount"]').fill('200000');await move.locator('[name="memo"]').fill('생활비 <보관>');await submit(move);
  assert.equal((await post('checking-detail',{id:extra.id})).account.balance,0);await click('내 계좌 이동 확정');
  assert.equal((await post('checking-list')).totalBalance,3850000);
  await click('계좌 내역',page.locator(`[data-checking-id="${extra.id}"]`));
  const rename=page.locator('form[data-form="everyday-rename"]');await rename.locator('[name="name"]').fill('새 생활비');await submit(rename);
  assert((await page.locator('#main').innerText()).includes('생활비 <보관>'));
  await click('입출금계좌 관리');await click('기본 계좌로 선택',page.locator(`[data-checking-id="${extra.id}"]`));await click('기본 계좌 변경 확정');
  await click('이체');const transfer=page.locator('form[data-form="transfer"]');assert.equal(await transfer.locator('[name="sourceAccountId"]').inputValue(),extra.id);
  await transfer.locator('[name="recipient"]').fill('김하늘');await transfer.locator('[name="amount"]').fill('50000');await submit(transfer);await click('가상 이체 확정');assert.equal((await post('state')).balance,3650000);assert.equal((await post('checking-detail',{id:extra.id})).account.balance,150000);
  await click('전체');await click('납부');await click('이번 달 가상 청구서 불러오기');assert.equal((await post('bill-list')).bills.length,0);await click('가상 청구서 불러오기 확정');
  const bills=(await post('bill-list')).bills,electric=bills.find(b=>b.name==='가상 전기요금'),telecom=bills.find(b=>b.name==='가상 통신요금'),housing=bills.find(b=>b.name==='가상 관리비');
  const pay=page.locator(`[data-bill-id="${electric.id}"] form`);await pay.locator('[name="accountId"]').selectOption(extra.id);await submit(pay);assert.equal((await post('checking-detail',{id:extra.id})).account.balance,150000);await click('가상 납부 확정');
  await click('가상 납부 확인증',page.locator(`[data-bill-id="${electric.id}"]`));assert((await page.locator('.receipt').innerText()).includes('45,000원'));assert((await page.locator('.receipt').innerText()).includes('새 생활비'));
  fs.mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/everyday-bill-receipt.png',fullPage:true});
  await page.emulateMedia({media:'print'});
  assert.equal(await page.locator('.everyday-nav').isVisible(),false,'receipt print excludes navigation');
  assert.equal(await page.locator('#main>.page-heading').isVisible(),false,'receipt print excludes page heading');
  assert(await page.locator('.receipt').isVisible());assert((await page.locator('.receipt').innerText()).includes('45,000원'));
  assert.equal(await page.locator('.receipt').getByRole('button',{name:'인쇄·PDF 저장',exact:true}).isVisible(),false);
  await page.emulateMedia({media:'screen'});assert(await page.locator('.everyday-nav').isVisible());
  await click('납부');const today=(await post('state')).clockDate,next=new Date(today+'T12:00:00Z');next.setUTCDate(next.getUTCDate()+1);const tomorrow=next.toISOString().slice(0,10);
  for(const bill of [telecom,housing]){const form=page.locator(`[data-bill-id="${bill.id}"] form`);await form.locator('[name="accountId"]').selectOption(extra.id);await form.locator('[name="scheduledDate"]').fill(tomorrow);await submit(form);await click('가상 납부 확정');}
  await click('목표저축');const create=page.locator('form[data-form="everyday-goal-open"]');await create.locator('[name="name"]').fill('여행 자금');await create.locator('[name="target"]').fill('100000');await submit(create);await click('목표저축 만들기 확정');
  const goal=(await post('goal-list')).goals[0];let fund=page.locator(`[data-goal-id="${goal.id}"] form`);await fund.locator('[name="accountId"]').selectOption(extra.id);await fund.locator('[name="amount"]').fill('50000');await submit(fund);await click('목표저축 금액 이동 확정');
  assert.equal((await post('state')).portfolio.totalAssets,3755000);
  fund=page.locator(`[data-goal-id="${goal.id}"] form`);await fund.locator('[name="direction"]').selectOption('withdraw');await fund.locator('[name="accountId"]').selectOption(extra.id);await fund.locator('[name="amount"]').fill('10000');await submit(fund);await click('목표저축 금액 이동 확정');assert.equal((await post('goal-detail',{id:goal.id})).goal.balance,40000);
  await click('목표 상세·거래내역');const edit=page.locator('form[data-form="everyday-goal-edit"]');await edit.locator('[name="name"]').fill('여행 <자금>');await submit(edit);assert.equal(await page.locator('#main script').count(),0);
  const deposit=await approve('savings-open',{productId:'DEMO-FIXED-1',amount:100000});
  await click('만기 알림');const settings=page.locator('form[data-form="everyday-maturity"]');await settings.locator('[name="leadDays"][value="30"]').check();await submit(settings);
  const days=Math.round((new Date(deposit.maturityDate)-new Date(today))/86400000)-7;await post('clock',{days},admin);
  await click('납부');const current=(await post('bill-list')).bills;assert.equal(current.find(b=>b.id===telecom.id).status,'납부 완료');assert.equal(current.find(b=>b.id===housing.id).status,'납부 실패');
  await click('만기 알림');assert((await page.locator('#main').innerText()).includes('7일 전'));assert((await post('maturity-list')).events.some(e=>e.leadDays===7));
  for(const [title,slug] of [['입출금계좌 관리','checking'],['납부','bills'],['목표저축','goals'],['만기 알림','maturity']]){
   await click(title);for(const width of [320,390,768,1440]){await page.setViewportSize({width,height:900});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,title+' overflow '+width);}
   await page.screenshot({path:`test-results/everyday-${slug}-desktop.png`,fullPage:true});await page.setViewportSize({width:390,height:844});await page.evaluate(()=>window.scrollTo(0,0));await page.screenshot({path:`test-results/everyday-${slug}-mobile.png`,fullPage:false});
  }
  if(!await page.locator('form[data-form="chat"]').isVisible())await click('AI 챗봇');
  let chat=page.locator('form[data-form="chat"]');await chat.locator('input').fill('연결 계좌에서 새 생활비로 1만 원 옮겨줘');await chat.getByRole('button',{name:'보내기',exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});await click('내 계좌 이동 확정',page.locator('.chat-tasks'));
  await page.locator('.chat-settings summary').click();await page.locator('#ai-mode').selectOption('local');
  chat=page.locator('form[data-form="chat"]');await chat.locator('input').fill('여행 <자금>에 1만 원 모아줘');await chat.getByRole('button',{name:'보내기',exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});await click('AI 목표저축 금액 이동 확정',page.locator('.chat-tasks'));
  assert.equal((await post('goal-detail',{id:goal.id})).goal.balance,50000);
  await page.getByRole('button',{name:'채팅 닫기',exact:true}).click();
  const currentExtra=(await post('checking-detail',{id:extra.id})).account;
  await post('checking-rename',{id:extra.id,revision:currentExtra.revision,name:'긴 계좌 이름 '.repeat(5).trim()});
  await click('입출금계좌 관리');await page.setViewportSize({width:320,height:900});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'long account selectors must fit 320px');
  await click('이체');assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'long transfer selector must fit 320px');
  assert.deepEqual(errors,[]);
  console.log('PASS: 복수 계좌·잔액 보존·기본 계좌/선택 출금·납부/예약 성공·실패·확인증·목표 분리/회수·만기 알림·규칙/AI 승인·320~1440px');
 }catch(error){const page=browser?.contexts()[0]?.pages()[0];if(page){fs.mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/everyday-failure.png',fullPage:true}).catch(()=>{});console.error(await page.locator('body').innerText({timeout:1500}).catch(()=>''));}throw error;}
 finally{await browser?.close();await server.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
