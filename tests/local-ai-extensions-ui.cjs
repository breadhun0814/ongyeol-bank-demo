const assert=require('node:assert/strict');
const {mkdirSync}=require('node:fs');
const {chromium}=require(process.env.BANK_PLAYWRIGHT || '@playwright/test');
const {startTestServer}=require('../scripts/test-server.cjs');

async function main(){
  process.env.BANK_TEST_AI_MODE='local';const server=await startTestServer();let browser;
  try{
    browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});
    const page=await browser.newPage({baseURL:server.url,viewport:{width:390,height:844}});page.setDefaultTimeout(90000);
    const errors=[];page.on('pageerror',e=>errors.push(e.message));
    const click=async name=>{await page.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});};
    let token;async function post(name,data={}){const r=await page.request.post('/api/'+name,{data,headers:token?{Authorization:'Bearer '+token}:{}});assert.equal(r.status(),200,await r.text());return r.json();}
    token=(await post('login',{role:'personal',password:'demo-bank'})).token;
    let p=await post('savings-open-preview',{productId:'DEMO-FIXED-6',amount:100000});await post('savings-open-confirm',{id:p.id});p=await post('card-preview');await post('card-confirm',{id:p.id});
    await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();
    async function chat(text){if(!await page.getByLabel('메시지',{exact:true}).count())await click('AI 챗봇');await page.getByLabel('메시지',{exact:true}).fill(text);await click('보내기');}
    await chat('카드 잠금을 풀어줘');assert.equal((await post('state')).locked,true);await page.locator('.chat-tasks').getByText('이용 가능',{exact:true}).waitFor();
    mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/ai-extended-card-mobile.png',fullPage:true});await click('AI 카드 변경 확정');assert.equal((await post('state')).locked,false);
    await chat('예금 잔액증명서 발급해줘');assert.equal(await page.getByRole('button',{name:'발급한 잔액증명서 열기',exact:true}).count(),0);await page.locator('.messages').getByText(/현재 발급 문서는 입출금계좌/).waitFor();
    await chat('전체 예금 잔액 알려줘');await page.locator('.messages').getByText(/현재 운용 중인 가상 예금 원금은 100,000원/).waitFor();await click('채팅 닫기');
    token=(await post('login',{role:'business',password:'demo-bank'})).token;
    p=await post('invoice-preview',{invoiceId:'INV-205',customer:'실제 AI 화면 합성 기업',amount:500,due:'2026-12-31'});await post('invoice-confirm',{id:p.id});
    const day=(await post('state')).businessDate;p=await post('deposit-preview',{payer:'합성 입금자',amount:200,invoice:'INV-205',receivedDate:day});const incoming=await post('deposit-confirm',{id:p.id});
    await page.locator('#role').selectOption('business');await page.getByRole('heading',{name:'기업 입금 대조',exact:true}).waitFor();await chat('INV-205 미수금 알려줘');await page.locator('.messages').getByText(/가상 기업 미수금 INV-205 500원/).waitFor();
    await chat(incoming.id+' INV-205 정산 미리보기');assert.equal((await post('state')).invoices.find(i=>i.id==='INV-205').paid,0);await page.locator('.chat-tasks').getByText('INV-205',{exact:true}).waitFor();
    await page.setViewportSize({width:1440,height:1050});await page.screenshot({path:'test-results/ai-extended-business-desktop.png',fullPage:true});await click('AI 정산 확정');
    const state=await post('state');assert.equal(state.invoices.find(i=>i.id==='INV-205').paid,200);assert.equal(state.invoices.find(i=>i.id==='INV-204').paid,0);assert.equal(state.settlements.length,1);
    await click('AI 평가');await page.getByRole('heading',{name:'새 계좌·기업 요청의 실제 회귀 기록',exact:true}).waitFor();await click('채팅 닫기');
    for(const width of [320,390,768,1440]){await page.setViewportSize({width,height:900});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'AI evaluation overflow '+width);}
    assert.deepEqual(errors,[]);console.log('PASS: 실제 Qwen3 추론·원문 보정 카드 해제 승인, 예금 조회/서류 범위, 특정 청구서 미수금·영문숫자 입금 정산 승인');
  }catch(error){const page=browser?.contexts()[0]?.pages()[0];if(page)console.log(await page.locator('body').innerText());throw error;}
  finally{await browser?.close();await server.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
