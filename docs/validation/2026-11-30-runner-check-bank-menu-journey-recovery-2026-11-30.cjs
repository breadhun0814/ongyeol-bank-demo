const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const root=path.resolve(process.argv[2]),output=path.resolve(process.argv[3]);assert(!process.env.BANK_URL&&!fs.existsSync(output));process.chdir(root);
const {chromium}=require(path.join(root,'node_modules/@playwright/test')),{startTestServer}=require(path.join(root,'scripts/test-server.cjs')),{fingerprint}=require(path.join(root,'scripts/source-fingerprint.cjs'));
const report={passed:false,startedAt:new Date().toISOString(),sourceFingerprint:fingerprint(root),scope:'Same-PC automated Chrome on an owned synthetic runtime. All menu destinations and dropped confirmation responses; not human usability, production or another physical PC.',menus:[],recovery:[]};
assert.equal(report.sourceFingerprint.value,'c97c98e7519bf59e2a689609826a190ca5b2416923a0c130f41d78bcd02b1dd0');const save=()=>fs.writeFileSync(output,JSON.stringify(report,null,2)+'\n');save();
(async()=>{let server,browser,page;try{
 server=await startTestServer();browser=await chromium.launch({executablePath:process.env.BANK_CHROME,headless:true});page=await browser.newPage({baseURL:server.url,viewport:{width:390,height:844}});page.setDefaultTimeout(20000);
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 async function api(n,d={},token){const r=await page.request.post('/api/'+n,{data:d,headers:token?{Authorization:'Bearer '+token}:{}});assert.equal(r.status(),200,await r.text());return r.json();}
 const token=(await api('login',{role:'personal',password:'demo-bank'})).token;
 async function approve(n,d){const p=await api(n+'-preview',d,token);return api(n+'-confirm',{id:p.id},token);}
 async function click(name,scope=page){await scope.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});}
 const nav=await api('navigation-settings',{},token),before=(await api('state',{},token)).portfolio;
 const headings={accounts:'내 계좌',checking:'입출금계좌 관리',transfer:'가상 이체',schedule:'가상 이체',recurring:'가상 이체',payees:'가상 이체',funding:'출금 계좌 연결',products:'금융상품몰',deposits:'가상 예금 상품',installments:'가상 정기 적금',goals:'목표저축',maturity:'만기 알림',cards:'카드',bills:'납부','bill-connections':'납부 기관 연결',foreign:'외화 계좌',financial:'금융 생활',calendar:'예정 거래 달력',statement:'가상 잔액증명서',notifications:'알림함',alerts:'맞춤 알림',support:'고객 문의',voice:'로컬 음성 전사',work:'내 업무',settings:'설정',ai:'AI 작동 방식'};
 await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();
 for(const item of nav.catalog){
  await click('전체');await click(item.label,page.locator('[data-menu-id="'+item.id+'"]'));
  await page.getByRole('heading',{name:headings[item.id],exact:true}).waitFor();
  if(item.action.startsWith('transfer-tab:'))assert.equal(await page.locator('[data-action="'+item.action+'"]:visible').getAttribute('aria-pressed'),'true');
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'overflow '+item.id);
  report.menus.push({id:item.id,action:item.action,heading:headings[item.id],passed:true});save();
 }
 assert.deepEqual((await api('state',{},token)).portfolio,before);
 // Drop the first HTTP response after the server has already committed.
 async function lost(operation,act,check){
  let attempts=0;
  await page.route('**/api/'+operation,async route=>{attempts++;if(attempts===1){const r=await route.fetch();assert.equal(r.status(),200);await route.abort('connectionfailed');}else await route.continue();});
  await act();await page.getByRole('button',{name:'다시 시도',exact:true}).waitFor();await check('committed before retry');
  await click('다시 시도');await check('after retry');await page.unroute('**/api/'+operation);assert.equal(attempts,2);report.recovery.push({operation,httpAttempts:attempts,serverEffects:1,passed:true});save();
 }
 const target=await approve('checking-open',{name:'응답 유실 연결'}),deposit=await approve('savings-open',{productId:'DEMO-FIXED-1',amount:10000});
 await page.reload();await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('계좌');await click('계약 상세·납입 일정',page.locator('.savings-account').filter({hasText:deposit.contract.name}));
 const linkForm=page.locator('form[data-form="everyday-savings-link"]');await linkForm.locator('[name="accountId"]').selectOption(target.id);await linkForm.locator('[name="reason"]').fill('응답 유실 확인');await click('예·적금 연결 변경 미리보기');
 await lost('savings-link-confirm',()=>page.getByRole('button',{name:'예·적금 연결 계좌 변경 확정',exact:true}).click(),async()=>{const d=await api('savings-account-detail',{id:deposit.id},token);assert.equal(d.fundingAccountId,target.id);assert.equal(d.linkChanges.length,1);});
 const reservation=await approve('schedule',{recipient:'응답 유실 예약',amount:100,days:1});
 await click('이체');await click('1회 예약');await click('예약 상세·변경',page.locator('[data-schedule-id="'+reservation.id+'"]'));
 const editForm=page.locator('form[data-form="everyday-schedule-update"]');await editForm.locator('[name="amount"]').fill('200');await editForm.locator('[name="reason"]').fill('응답 유실 확인');await click('예약 변경 미리보기');
 await lost('schedule-update-confirm',()=>page.getByRole('button',{name:'예약 이체 변경 확정',exact:true}).click(),async()=>{const d=await api('schedule-detail',{id:reservation.id},token);assert.equal(d.schedule.amount,200);assert.equal(d.changes.length,1);});
 const card=await approve('extra-card-open',{name:'응답 유실 카드',accountId:'DEMO-CHECKING',limit:1000});await click('카드');
 const cardDetail=page.locator('[data-extra-card-id="'+card.id+'"]');if(!await cardDetail.evaluate(el=>el.open))await cardDetail.locator('summary').click();
 await cardDetail.locator('[name="reason"]').fill('응답 유실 확인');await click('추가 카드 해지 미리보기',cardDetail);
 await lost('extra-card-close-confirm',()=>page.getByRole('button',{name:'추가 카드 해지 확정',exact:true}).click(),async()=>{const d=await api('state',{},token);assert.equal(d.card.extraCards.find(c=>c.id===card.id).status,'해지 완료');assert.equal(d.card.history.filter(e=>e.extraCardId===card.id).length,1);});
 await click('전체');
 await lost('navigation-favorites',()=>page.locator('[data-menu-id="products"] .menu-favorite').click(),async()=>{const d=await api('navigation-settings',{},token);assert.deepEqual(d.favorites,['products']);assert.equal(d.revision,1);});
 assert.equal((await api('state',{},token)).balance,3840000);assert.deepEqual(errors,[]);
 report.finishedSourceFingerprint=fingerprint(root);assert.deepEqual(report.sourceFingerprint,report.finishedSourceFingerprint);report.finishedAt=new Date().toISOString();report.passed=true;save();
 console.log('PASS: 메뉴 26개 실제 이동·반응형·무출금, 예적금/예약/카드/메뉴 승인 응답 유실 후 재시도 1회·이력/설정 중복 없음');
 }catch(error){report.error=error.stack||String(error);report.finishedAt=new Date().toISOString();save();if(page){console.error(await page.locator('body').innerText().catch(()=>''));await page.screenshot({path:path.join(path.dirname(output),'2026-11-30-menu-journey-recovery-failure.png'),fullPage:true}).catch(()=>{});}throw error;}
 finally{await browser?.close();await server?.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
