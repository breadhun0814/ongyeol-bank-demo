/* Supplement: actual lost HTTP response after commit, year jump and UI customer boundary. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const root=path.resolve(process.argv[2]),output=path.resolve(process.argv[3]);assert(!fs.existsSync(output));process.chdir(root);
const {chromium}=require(path.join(root,'node_modules/@playwright/test')),{startTestServer}=require(path.join(root,'scripts/test-server.cjs'));
const {fingerprint}=require(path.join(root,'scripts/source-fingerprint.cjs'));
const report={passed:false,startedAt:new Date().toISOString(),sourceFingerprint:fingerprint(root),scope:'same Windows PC; isolated synthetic runtime; real Chrome automation and aborted response after committed write; deterministic rules tools, no model inference or independent user evaluation'};
const save=()=>fs.writeFileSync(output,JSON.stringify(report,null,2)+'\n');save();let server,browser,page;
async function main(){
 try{
  server=await startTestServer();browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});page=await browser.newPage({baseURL:server.url,viewport:{width:1440,height:1000}});page.setDefaultTimeout(20000);
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  async function login(role){return(await(await page.request.post('/api/login',{data:{role,password:'demo-bank'}})).json()).token;}
  const t=await login('personal'),admin=await login('admin');
  async function post(name,data={},token=t){const r=await page.request.post('/api/'+name,{data,headers:{Authorization:'Bearer '+token}});assert.equal(r.status(),200,await r.text());return r.json();}
  async function approve(name,data){const p=await post(name+'-preview',data);return post(name+'-confirm',{id:p.id});}
  async function click(name,scope=page){await scope.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});}
  const initial=(await post('state')).clockDate,offset=days=>{const d=new Date(initial+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+days);return d.toISOString().slice(0,10);};
  const extra=await approve('checking-open',{name:'고객1 전용 출금 계좌'});await approve('own-move',{fromAccountId:'DEMO-CHECKING',toAccountId:extra.id,amount:30000});
  const g=await approve('goal-open',{name:'고객1 전용 복구 목표',target:25000,targetDate:offset(300)});
  await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('전체');await click('목표저축');await click('목표 상세·거래내역');await page.getByText('매달 자동모으기 등록',{exact:true}).click();
  const form=page.locator('form[data-form="everyday-goal-auto"]');await form.locator('[name="accountId"]').selectOption(extra.id);await form.locator('[name="amount"]').fill('10000');await form.locator('[name="firstDate"]').fill(offset(1));await form.locator('[name="remainingRuns"]').fill('2');await form.locator('[name="reason"]').fill('응답 유실 뒤 같은 승인 복구');await click('자동모으기 미리보기',form);
  let lost=false;const keys=[];
  await page.route('**/api/goal-auto-confirm',async route=>{
   keys.push(route.request().headers()['idempotency-key']);
   if(!lost){const committed=await route.fetch();assert.equal(committed.status(),200);lost=true;await route.abort('failed');}
   else await route.continue();
  });
  await page.getByRole('button',{name:'매달 자동모으기 등록·변경 확정',exact:true}).click();
  await page.locator('#notice').getByText(/같은 요청을 다시 시도/).waitFor();
  const committed=await post('goal-detail',{id:g.id});assert.equal(committed.automaticHistory.items.length,1);assert.equal(committed.goal.balance,0);
  await click('매달 자동모으기 등록·변경 확정');const recovered=await post('goal-detail',{id:g.id});assert.equal(recovered.automaticHistory.items.length,1);assert.equal(recovered.goal.automatic.revision,1);
  assert.equal(keys.length,2);assert(keys[0]);assert.equal(keys[0],keys[1]);await page.unroute('**/api/goal-auto-confirm');
  await click('전체');await click('예정 거래 달력');const before=await post('financial-calendar'),future=before.availableMonths[1];
  await click(future.slice(0,4)+'년 '+Number(future.slice(5))+'월',page.locator('.calendar-months'));
  await post('clock',{days:365},admin);await click('예정 거래 새로 확인');const final=await post('state');
  const selected=await page.locator('.calendar-months button[aria-pressed="true"]').innerText();assert.equal(selected,final.clockDate.slice(0,4)+'년 '+Number(final.clockDate.slice(5,7))+'월');
  const saved=await post('goal-detail',{id:g.id});assert.equal(saved.goal.balance,20000);assert.equal(saved.goal.automatic.status,'횟수 완료');assert.equal(saved.history.length,2);assert.equal(final.portfolio.totalAssets,3850000);
  await page.locator('#role').selectOption('personal-2');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('전체');await click('예정 거래 달력');
  const visible=await page.locator('#main').innerText();assert(!visible.includes('고객1 전용'));assert.match(visible,/3,850,000원/);assert.deepEqual(errors,[]);
  report.checks={lostResponseAfterCommit:true,registrationEventCount:1,retryKeyUnchanged:true,yearJumpRefreshesMonth:true,automaticRuns:2,goalHeld:20000,assetsConserved:true,customerSwitchClearsCalendarAndAccountData:true};
  report.finishedSourceFingerprint=fingerprint(root);assert.deepEqual(report.finishedSourceFingerprint,report.sourceFingerprint);report.passed=true;report.finishedAt=new Date().toISOString();save();console.log('PASS: 자동모으기 확정 후 응답 유실·동일 키 복구 1회, 365일 진행 뒤 달력 월 자동 갱신·고객 전환 후 계좌/목표/달력 분리');
 }catch(e){report.error=e.stack||String(e);report.finishedAt=new Date().toISOString();save();throw e;}
 finally{await browser?.close();await server?.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
