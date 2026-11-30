const assert=require('node:assert/strict'),fs=require('node:fs');
const {chromium}=require(process.env.BANK_PLAYWRIGHT||'@playwright/test');
const {startTestServer}=require('../scripts/test-server.cjs');

async function main(){
 process.env.BANK_TEST_AI_MODE=process.argv.includes('--local-ai')?'local':'off';
 const server=await startTestServer();let browser,page;
 try{
  browser=await chromium.launch({executablePath:process.env.BANK_CHROME,headless:true});
  page=await browser.newPage({baseURL:server.url,viewport:{width:390,height:844}});page.setDefaultTimeout(30000);
  const errors=[],answers=[];page.on('pageerror',e=>errors.push(e.message));
  page.on('response',async r=>{if(r.url().endsWith('/api/ai-chat'))answers.push(await r.json());});
  async function api(name,data={},token){const r=await page.request.post('/api/'+name,{data,headers:token?{Authorization:'Bearer '+token}:{}});assert.equal(r.status(),200,await r.text());return r.json();}
  const token=(await api('login',{role:'personal',password:'demo-bank'})).token;
  async function approve(name,data){const p=await api(name+'-preview',data,token);return api(name+'-confirm',{id:p.id},token);}
  const old=await approve('checking-open',{name:'기존 납입 통장'}),target=await approve('checking-open',{name:'새 납입 통장'});
  await approve('own-move',{fromAccountId:'DEMO-CHECKING',toAccountId:old.id,amount:10000});
  const row=await approve('savings-open',{productId:'DEMO-FIXED-1',amount:10000,sourceAccountId:old.id});
  const detail=()=>api('savings-account-detail',{id:row.id},token),state=()=>api('state',{},token);
  const click=async(name,scope=page)=>{await scope.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});};
  await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('계좌');
  await click('계약 상세·납입 일정',page.locator('.savings-account').filter({hasText:row.contract.name}));
  const form=()=>page.locator('form[data-form="everyday-savings-link"]');
  await form().locator('[name="accountId"]').selectOption(target.id);
  await form().getByLabel('연결 계좌 변경 사유',{exact:true}).fill('계좌 구분 <검토>');
  await click('예·적금 연결 변경 미리보기');await page.locator('.everyday-preview').waitFor();
  assert.equal((await detail()).fundingAccountId,old.id);const before=(await state()).portfolio;
  await form().getByLabel('연결 계좌 변경 사유',{exact:true}).fill('별도 확인한 사유 <검토>');
  assert.equal(await page.getByRole('button',{name:'예·적금 연결 계좌 변경 확정',exact:true}).count(),0);
  await click('예·적금 연결 변경 미리보기');assert.match(await page.locator('.everyday-preview').innerText(),/별도 확인한 사유 <검토>/);
  await click('예·적금 연결 계좌 변경 확정');
  assert.equal((await detail()).fundingAccountId,target.id);assert.deepEqual((await state()).portfolio,before);
  await approve('checking-close',{id:old.id});assert.equal((await detail()).account.sourceAccountId,old.id);
  await page.getByText('전체 변경 1건 보기',{exact:true}).click();
  assert.match(await page.locator('#main').innerText(),/기존 납입 통장/);assert.equal(await page.locator('#main script').count(),0);
  fs.mkdirSync('test-results',{recursive:true});
  await page.screenshot({path:'test-results/savings-link-mobile.png',fullPage:true});
  for(const width of [320,390,768,1440]){await page.setViewportSize({width,height:900});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'savings link overflow '+width);}
  await page.screenshot({path:'test-results/savings-link-desktop.png',fullPage:true});
  // A second tab can change the bank after preview; stale approval refreshes the current contract.
  await form().locator('[name="accountId"]').selectOption('DEMO-CHECKING');
  await form().getByLabel('연결 계좌 변경 사유',{exact:true}).fill('오래된 승인 점검');await click('예·적금 연결 변경 미리보기');
  await approve('own-move',{fromAccountId:'DEMO-CHECKING',toAccountId:target.id,amount:100});
  await click('예·적금 연결 계좌 변경 확정');assert.equal((await detail()).fundingAccountId,target.id);
  await page.getByText('최신 연결 계좌를 다시 확인해 주세요',{exact:true}).waitFor();
  assert.equal(await page.getByRole('button',{name:'예·적금 연결 계좌 변경 확정',exact:true}).count(),0);
  await page.setViewportSize({width:390,height:844});await click('AI 챗봇');
  await page.getByLabel('메시지',{exact:true}).fill('“'+row.id+'” 연결 계좌를 “연결 계좌”로 변경해줘');await click('보내기');
  const label=(process.argv.includes('--local-ai')?'AI ':'')+'예·적금 연결 계좌 변경 확정';
  await page.getByRole('button',{name:label,exact:true}).waitFor();assert.equal((await detail()).fundingAccountId,target.id);
  if(process.argv.includes('--local-ai')){assert.equal(answers.at(-1).ai.mode,'rules');await page.reload();await page.getByRole('button',{name:label,exact:true}).waitFor();}
  const cash=(await state()).balance;await click(label);assert.equal((await detail()).fundingAccountId,'DEMO-CHECKING');assert.equal((await state()).balance,cash);
  await approve('savings-close',{id:row.id});assert.equal((await state()).balance,cash+10000);
  assert.equal((await detail()).account.sourceAccountId,old.id);assert.equal((await detail()).linkChanges.length,2);
  assert.deepEqual(errors,[]);console.log('PASS: 예·적금 연결 변경 무출금·별도 승인·입력 수정 무효화·과거 계좌 해지/원장 보존·충돌 후 새로고침·상담 승인·원 계약/지급·320~1440px');
 }catch(error){if(page){fs.mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/savings-link-failure.png',fullPage:true}).catch(()=>{});console.error(await page.locator('body').innerText().catch(()=>''));}throw error;}
 finally{await browser?.close();await server.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
