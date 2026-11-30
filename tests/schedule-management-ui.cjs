const assert=require('node:assert/strict'),fs=require('node:fs');
const {chromium}=require(process.env.BANK_PLAYWRIGHT||'@playwright/test');
const {startTestServer}=require('../scripts/test-server.cjs');
async function main(){
 process.env.BANK_TEST_AI_MODE=process.argv.includes('--local-ai')?'local':'off';
 const server=await startTestServer();let browser,page;
 try{
  browser=await chromium.launch({executablePath:process.env.BANK_CHROME,headless:true});
  page=await browser.newPage({baseURL:server.url,viewport:{width:390,height:844}});page.setDefaultTimeout(30000);
  const errors=[],answers=[];page.on('pageerror',e=>errors.push(e.message));page.on('response',async r=>{if(r.url().endsWith('/api/ai-chat'))answers.push(await r.json());});
  async function api(name,data={},token,status=200){const r=await page.request.post('/api/'+name,{data,headers:token?{Authorization:'Bearer '+token}:{}});assert.equal(r.status(),status,await r.text());return r.json();}
  const token=(await api('login',{role:'personal',password:'demo-bank'})).token,admin=(await api('login',{role:'admin',password:'demo-bank'})).token;
  async function approve(name,data){const p=await api(name+'-preview',data,token);return api(name+'-confirm',{id:p.id},token);}
  const old=await approve('checking-open',{name:'이전 예약 계좌'}),target=await approve('checking-open',{name:'예약 전용 통장'});
  await approve('own-move',{fromAccountId:'DEMO-CHECKING',toAccountId:target.id,amount:1000});
  const row=await approve('schedule',{recipient:'합성 받는분',amount:100,days:1,sourceAccountId:old.id});
  const other=await approve('schedule',{recipient:'다른 예약',amount:100,days:10,sourceAccountId:'DEMO-CHECKING'});
  const cancelled=await api('cancel-preview',{scheduleId:row.id},token),state=()=>api('state',{},token);
  const detail=()=>api('schedule-detail',{id:row.id},token);
  const due=async days=>{const d=new Date((await state()).clockDate+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+days);return d.toISOString().slice(0,10);};
  const click=async(name,scope=page)=>{await scope.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});};
  await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('이체');await click('1회 예약');
  await click('예약 상세·변경',page.locator('[data-schedule-id="'+row.id+'"]'));
  const form=()=>page.locator('form[data-form="everyday-schedule-update"]');
  await form().locator('[name="sourceAccountId"]').selectOption(target.id);await form().locator('[name="amount"]').fill('250');await form().locator('[name="scheduledDate"]').fill(await due(3));await form().locator('[name="reason"]').fill('일정·금액 검토');
  await click('예약 변경 미리보기');assert.equal((await detail()).schedule.amount,100);
  await form().locator('[name="reason"]').fill('확인한 변경 사유 <검토>');assert.equal(await page.getByRole('button',{name:'예약 이체 변경 확정',exact:true}).count(),0);
  await click('예약 변경 미리보기');assert.match(await page.locator('.everyday-preview').innerText(),/확인한 변경 사유 <검토>/);
  const cash=(await state()).balance;await click('예약 이체 변경 확정');assert.equal((await state()).balance,cash);assert.equal((await detail()).schedule.amount,250);
  await api('cancel-confirm',{id:cancelled.id},token,409);await approve('checking-close',{id:old.id});
  await page.getByText('전체 예약 변경 1건 보기',{exact:true}).click();assert.match(await page.locator('#main').innerText(),/이전 예약 계좌/);assert.equal(await page.locator('#main script').count(),0);
  fs.mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/schedule-management-mobile.png',fullPage:true});
  for(const width of [320,390,768,1440]){await page.setViewportSize({width,height:900});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'schedule detail overflow '+width);}
  await page.screenshot({path:'test-results/schedule-management-desktop.png',fullPage:true});
  await form().locator('[name="amount"]').fill('300');await form().locator('[name="reason"]').fill('오래된 변경 검토');await click('예약 변경 미리보기');
  const latest=(await detail()).schedule;
  await approve('schedule-update',{id:row.id,revision:latest.revision,sourceAccountId:target.id,amount:260,scheduledDate:latest.scheduledDate,reason:'다른 화면에서 별도 승인'});
  await click('예약 이체 변경 확정');await page.getByText('최신 예약 조건을 다시 확인해 주세요',{exact:true}).waitFor();assert.equal((await detail()).schedule.amount,260);assert.equal(await form().locator('[name="amount"]').inputValue(),'260');
  await api('clock',{days:3},admin);assert.equal((await api('checking-detail',{id:target.id},token)).account.balance,740);
  assert.equal((await api('schedule-detail',{id:other.id},token)).schedule.status,'예약 중');
  // A separate explicit chat edits only the untouched reservation, with durable local-selected approval.
  await page.setViewportSize({width:390,height:844});await click('AI 챗봇');
  await page.getByLabel('메시지',{exact:true}).fill('예약 '+other.id+' '+await due(5)+'에 50원 연결 계좌에서 출금하도록 변경해줘');await click('보내기');
  const label=(process.argv.includes('--local-ai')?'AI ':'')+'예약 이체 변경 확정';await page.getByRole('button',{name:label,exact:true}).waitFor();
  if(process.argv.includes('--local-ai')){assert.equal(answers.at(-1).ai.mode,'rules');await page.reload();await page.getByRole('button',{name:label,exact:true}).waitFor();}
  await click(label);assert.equal((await api('schedule-detail',{id:other.id},token)).schedule.amount,50);
  assert.equal((await detail()).schedule.status,'처리 완료');assert.equal((await detail()).originalSchedule.amount,100);
  await page.getByLabel('메시지',{exact:true}).fill('내 예약 목록 보여줘');await click('보내기');
  await page.getByRole('button',{name:'예약 상세 보기',exact:true}).first().waitFor();
  await click('예약 상세 보기',page.locator('.chat-product-list article').filter({hasText:'다른 예약'}));
  await page.getByRole('heading',{name:'예약 이체 상세',exact:true}).waitFor();
  assert.equal(await form().locator('[name="amount"]').inputValue(),'50');
  assert.deepEqual(errors,[]);console.log('PASS: 예약 상세·날짜/금액/계좌 별도 변경·미리보기 무출금·입력 무효화·원 등록/변경 이력·옛 취소 승인 거절·다른 회차 보존·실제 새 일정 출금·충돌 새로고침·상담·320~1440px');
 }catch(error){if(page){fs.mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/schedule-management-failure.png',fullPage:true}).catch(()=>{});console.error(await page.locator('body').innerText().catch(()=>''));}throw error;}
 finally{await browser?.close();await server.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
