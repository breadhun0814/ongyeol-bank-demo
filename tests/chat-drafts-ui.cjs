const assert=require('node:assert/strict');
const {chromium}=require(process.env.BANK_PLAYWRIGHT||'@playwright/test');
const {startTestServer}=require('../scripts/test-server.cjs');

async function main(){
 const server=await startTestServer();let browser;
 try{
  browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});
  const page=await browser.newPage({baseURL:server.url,viewport:{width:1440,height:1000}});page.setDefaultTimeout(15000);
  const errors=[];page.on('pageerror',error=>errors.push(error.message));
  const input=()=>page.getByLabel('메시지',{exact:true});
  const click=async name=>{await page.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});};
  const role=async value=>{await page.locator('#role').selectOption(value);await page.locator('#notice').waitFor({state:'hidden'});};
  const draft='작성 중인 합성 질문 <img src=x onerror="window.__draftInjected=1">';
  await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();
  await input().fill(draft);await click('계좌');assert.equal(await input().inputValue(),draft);
  await click('채팅 닫기');await click('AI 챗봇');assert.equal(await input().inputValue(),draft);
  await page.getByText('응답 방식 · 규칙 기반',{exact:true}).click();await page.getByLabel('응답 방식',{exact:true}).selectOption('local');
  assert.equal(await input().inputValue(),draft);await page.getByText('응답 방식 · 로컬 AI',{exact:true}).click();await page.getByLabel('응답 방식',{exact:true}).selectOption('rules');
  assert.equal(await input().inputValue(),draft);assert.equal(await page.locator('#chat img').count(),0);assert.equal(await page.evaluate(()=>window.__draftInjected),undefined);
  await role('business');assert.equal(await input().inputValue(),'');await click('청구서·입금 등록');
  const deposit=page.locator('form[data-form="deposit"]');await deposit.getByLabel('입금자',{exact:true}).fill('작성 중인 합성 기업');await deposit.getByLabel('입금 금액 (원)',{exact:true}).fill('1234');
  await page.evaluate(()=>{window.__bankForm=document.querySelector('form[data-form="deposit"]');});
  await click('채팅 닫기');await click('AI 챗봇');await click('채팅 닫기');
  await page.setViewportSize({width:390,height:844});await click('AI 챗봇');await input().fill('모바일 임시 질문');await page.keyboard.press('Escape');
  assert.equal(await deposit.getByLabel('입금자',{exact:true}).inputValue(),'작성 중인 합성 기업');assert.equal(await deposit.getByLabel('입금 금액 (원)',{exact:true}).inputValue(),'1234');
  assert.equal(await page.evaluate(()=>window.__bankForm===document.querySelector('form[data-form="deposit"]')),true,'chat overlay keeps the actual bank form node');
  await click('AI 챗봇');assert.equal(await input().inputValue(),'모바일 임시 질문');await page.keyboard.press('Escape');
  await role('personal-2');await click('AI 챗봇');assert.equal(await input().inputValue(),'');await page.keyboard.press('Escape');
  await role('personal');await click('AI 챗봇');assert.equal(await input().inputValue(),'');
  let release,started;const held=new Promise(resolve=>release=resolve),received=new Promise(resolve=>started=resolve);
  await page.route('**/api/chat',async route=>{const response=await route.fetch();started();await held;await route.fulfill({response});});
  await input().fill('잔액 알려줘');await page.getByRole('button',{name:'보내기',exact:true}).click();await received;
  await input().fill('응답을 기다리며 쓴 다음 질문');release();await page.locator('#notice').waitFor({state:'hidden'});
  assert.equal(await input().inputValue(),'응답을 기다리며 쓴 다음 질문');await page.unroute('**/api/chat');
  await page.route('**/api/chat',route=>route.abort('failed'));
  await input().fill('연결 실패에도 남길 합성 질문');await page.getByRole('button',{name:'보내기',exact:true}).click();await page.getByRole('button',{name:'다시 시도',exact:true}).waitFor();
  assert.equal(await input().inputValue(),'연결 실패에도 남길 합성 질문');await page.unroute('**/api/chat');await click('다시 시도');assert.equal(await input().inputValue(),'');
  await input().fill('새로고침 전 임시 질문');await page.reload();await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('AI 챗봇');assert.equal(await input().inputValue(),'');
  assert.deepEqual(errors,[]);console.log('PASS: 상담 작성문 유지·새 초안 보존·실패/재시도, 계정 전환/새로고침 초기화, 모달 열기·닫기 중 은행 입력 유지');
 }finally{await browser?.close();await server.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
