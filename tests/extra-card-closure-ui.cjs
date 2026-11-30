const assert=require('node:assert/strict'),fs=require('node:fs');
const {chromium}=require(process.env.BANK_PLAYWRIGHT||'@playwright/test');
const {startTestServer}=require('../scripts/test-server.cjs');

async function main(){
 process.env.BANK_TEST_AI_MODE=process.argv.includes('--local-ai')?'local':'off';
 const server=await startTestServer();let browser,page;
 try{
  browser=await chromium.launch({executablePath:process.env.BANK_CHROME,headless:true});
  page=await browser.newPage({baseURL:server.url,viewport:{width:390,height:844}});page.setDefaultTimeout(45000);
  const errors=[],answers=[];page.on('pageerror',e=>errors.push(e.message));page.on('response',async r=>{if(r.url().endsWith('/api/ai-chat'))answers.push(await r.json());});
  async function api(name,data={},token){const r=await page.request.post('/api/'+name,{data,headers:token?{Authorization:'Bearer '+token}:{}});assert.equal(r.status(),200,await r.text());return r.json();}
  const token=(await api('login',{role:'personal',password:'demo-bank'})).token;
  const other=(await api('login',{role:'personal',username:'personal-2',password:'demo-bank'})).token;
  async function approve(name,data){const p=await api(name+'-preview',data,token);return api(name+'-confirm',{id:p.id},token);}
  const first=await approve('extra-card-open',{name:'교통카드',accountId:'DEMO-CHECKING',limit:1000});
  const second=await approve('extra-card-open',{name:'생활카드',accountId:'DEMO-CHECKING',limit:1000});
  const payment=await approve('extra-card-pay',{id:first.id,merchant:'가상 교통',amount:250});
  const state=()=>api('state',{},token),selected=async id=>(await state()).card.extraCards.find(c=>c.id===id);
  const click=async(name,scope=page)=>{await scope.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});};
  await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('카드');
  const detail=()=>page.locator('[data-extra-card-id="'+first.id+'"]');
  const expand=async()=>{if(!await detail().evaluate(el=>el.open))await detail().locator('summary').click();};
  await expand();await detail().getByLabel('추가 카드 해지 사유',{exact:true}).fill('사용하지 않는 카드 정리');
  await click('추가 카드 해지 미리보기',detail());await page.locator('.everyday-preview').waitFor();
  assert.equal((await selected(first.id)).status,'사용 중');assert.equal((await state()).balance,3849750);
  await expand();await detail().getByLabel('추가 카드 해지 사유',{exact:true}).fill('확인한 해지 사유');
  assert.equal(await page.getByRole('button',{name:'추가 카드 해지 확정',exact:true}).count(),0);
  await click('추가 카드 해지 미리보기',detail());await page.locator('.everyday-preview').waitFor();
  assert.match(await page.locator('.everyday-preview').innerText(),/확인한 해지 사유/);
  await click('추가 카드 해지 확정');assert.equal((await selected(first.id)).status,'해지 완료');
  assert.equal((await selected(second.id)).status,'사용 중');assert.equal((await state()).balance,3849750);
  await expand();assert.equal(await detail().locator('form').count(),0);assert.match(await detail().innerText(),/확인한 해지 사유/);
  fs.mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/extra-card-closure-mobile.png',fullPage:true});
  for(const width of [320,390,768,1440]){await page.setViewportSize({width,height:900});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'closed card overflow '+width);}
  await page.screenshot({path:'test-results/extra-card-closure-desktop.png',fullPage:true});
  await page.setViewportSize({width:390,height:844});await click('AI 챗봇');
  if(process.argv.includes('--local-ai'))assert.equal(await page.getByLabel('응답 방식',{exact:true}).inputValue(),'local');
  await page.getByLabel('메시지',{exact:true}).fill('생활카드 해지해줘');await click('보내기');
  const confirmLabel=process.argv.includes('--local-ai')?'AI 추가 카드 해지 확정':'추가 카드 해지 확정';
  await page.getByRole('button',{name:confirmLabel,exact:true}).waitFor();
  assert.equal((await selected(second.id)).status,'사용 중');
  if(process.argv.includes('--local-ai')){
    assert.equal(answers.at(-1).ai.mode,'rules');
    await page.reload();await page.getByRole('button',{name:confirmLabel,exact:true}).waitFor();
  }
  await click(confirmLabel);assert.equal((await selected(second.id)).status,'해지 완료');
  assert.equal((await state()).balance,3849750);
  await approve('card-cancel',{id:payment.id});assert.equal((await state()).balance,3850000);
  assert.equal((await selected(first.id)).status,'해지 완료');
  assert.equal((await api('state',{},other)).card.extraCards.length,0);assert.deepEqual(errors,[]);
  console.log('PASS: 추가 카드 해지 미리보기/수정 무효화·별도 승인·다른 카드/원장 보존·닫힌 카드 조회·320~1440px·상담 별도 승인·원 결제 취소 환급');
 }catch(e){if(page){fs.mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/extra-card-closure-failure.png',fullPage:true}).catch(()=>{});console.error(await page.locator('body').innerText().catch(()=>''));}throw e;}
 finally{await browser?.close();await server.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
