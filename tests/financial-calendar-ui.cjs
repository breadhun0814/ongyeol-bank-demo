const assert=require('node:assert/strict'),fs=require('node:fs');
const {chromium}=require(process.env.BANK_PLAYWRIGHT||'@playwright/test'),{startTestServer}=require('../scripts/test-server.cjs');
async function main(){
 const server=await startTestServer();let browser,page;
 try{
  browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});page=await browser.newPage({baseURL:server.url,viewport:{width:1440,height:1000}});page.setDefaultTimeout(15000);
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  async function login(role){return(await(await page.request.post('/api/login',{data:{role,password:'demo-bank'}})).json()).token;}
  const t=await login('personal'),a=await login('admin');
  async function post(name,data={},token=t){const r=await page.request.post('/api/'+name,{data,headers:{Authorization:'Bearer '+token}});assert.equal(r.status(),200,await r.text());return r.json();}
  async function approve(name,data){const p=await post(name+'-preview',data);return post(name+'-confirm',{id:p.id});}
  async function click(name,scope=page){await scope.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});}
  const initial=(await post('state')).clockDate,offset=days=>{const d=new Date(initial+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+days);return d.toISOString().slice(0,10);};
  const first=offset(1),month=first.slice(0,7),monthLabel=month.slice(0,4)+'년 '+Number(month.slice(5))+'월';
  for(let i=0;i<55;i++)await approve('schedule',{recipient:'달력 합성 예약 '+i,amount:1,days:1});
  const extra=await approve('checking-open',{name:'달력 선택 출금 통장'});
  const g=await approve('goal-open',{name:'달력 <b>합성</b> 목표',target:25000,targetDate:offset(300)});
  await approve('goal-auto',{id:g.id,revision:0,accountId:extra.id,amount:10000,firstDate:first,remainingRuns:3,reason:'달력 합성 확인'});
  await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('전체');await click('예정 거래 달력');
  await click(monthLabel,page.locator('.calendar-months'));
  const day=page.locator(`[data-action="calendar-day:${first}"]`);assert.match(await day.getAttribute('aria-label'),/예정 56건 · 잔액 부족 예상 1건/);
  await day.focus();await page.keyboard.press('Enter');
  assert.equal(await page.evaluate(()=>document.activeElement.id),'calendar-day-title');
  assert.equal(await page.locator('.forecast-entry').count(),20);await click('이 날짜의 예정 업무 더 보기');assert.equal(await page.locator('.forecast-entry').count(),40);assert.equal(await page.evaluate(()=>document.activeElement.id),'calendar-entry-20');await click('이 날짜의 예정 업무 더 보기');assert.equal(await page.locator('.forecast-entry').count(),56);
  assert.match(await page.locator('#main').innerText(),/달력 <b>합성<\/b> 목표/);assert.equal(await page.locator('#main b').count(),0);
  assert.match(await page.locator('#main').innerText(),/달력 선택 출금 통장/);
  assert.equal((await post('state')).balance,3850000,'calendar navigation never debits');
  for(const width of [320,390,768,1440])for(const zoom of [1,1.5,2]){
   await page.setViewportSize({width,height:950});await page.evaluate(size=>document.documentElement.style.fontSize=size+'px',16*zoom);
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,`calendar overflow width ${width} font ${zoom}`);
  }
  await page.evaluate(()=>document.documentElement.style.fontSize='');await page.setViewportSize({width:1440,height:1000});
  await click(monthLabel,page.locator('.calendar-months'));
  fs.mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/financial-calendar-desktop.png',fullPage:true});
  await page.locator('.finance-calendar').screenshot({path:'test-results/financial-calendar-month.png'});
  await page.setViewportSize({width:390,height:844});await page.screenshot({path:'test-results/financial-calendar-mobile.png',fullPage:true});
  await post('clock',{days:1},a);await click('예정 거래 새로 확인');
  const current=await post('financial-calendar',{month});assert.equal(current.days.find(d=>d.date===first).count,0);
  assert.equal((await post('state')).balance,3849945);
  assert.equal((await post('goal-detail',{id:g.id})).goal.balance,0);
  const requested=current.availableMonths.at(-1);
  await click('AI 챗봇');
  await page.getByLabel('메시지',{exact:true}).fill(`${requested} 예정 거래 달력 보여줘`);
  await click('보내기');
  const reply=page.locator('#chat .bubble').filter({hasText:`${requested} 예정 거래`});
  await click('관련 화면 열기',reply);
  await page.locator('.finance-calendar caption').getByText(new RegExp(`^${requested} 예정 거래`)).waitFor();
  assert.equal(await page.locator(`[data-action="calendar-month:${requested}"]`).getAttribute('aria-pressed'),'true');
  const originalMonth=current.availableMonths[0];
  await click('AI 챗봇');
  await page.getByLabel('메시지',{exact:true}).fill(`${originalMonth} 예정 거래 달력 보여줘`);
  await click('보내기');
  const olderReply=page.locator('#chat .bubble').filter({hasText:`${originalMonth} 예정 거래`});
  await post('clock',{days:40},a);
  const activeMonth=(await post('financial-calendar')).month;
  assert.notEqual(activeMonth,originalMonth);
  await click('관련 화면 열기',olderReply);
  assert.equal(await page.locator(`[data-action="calendar-month:${activeMonth}"]`).getAttribute('aria-pressed'),'true');
  assert.deepEqual(errors,[]);
  console.log('PASS: 미래 일정 달력·동일 날짜 56건 전체/더 보기·목표 실패와 계좌별 잔액·조회 무출금·실행 뒤 갱신·키보드 날짜 선택·문자 보존·320~1440px/100~200% 글자');
 }catch(e){if(page){fs.mkdirSync('test-results',{recursive:true});console.error(await page.locator('body').innerText().catch(()=>''));await page.screenshot({path:'test-results/financial-calendar-failure.png',fullPage:true}).catch(()=>{});}throw e;}
 finally{await browser?.close();await server.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
