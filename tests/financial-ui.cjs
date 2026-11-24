const assert=require('node:assert/strict');
const {chromium}=require(process.env.BANK_PLAYWRIGHT || '@playwright/test');
const {mkdirSync}=require('node:fs');
const {startTestServer}=require('../scripts/test-server.cjs');

async function main(){
  const server=await startTestServer();let browser;
  try{
    browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});
    const page=await browser.newPage({baseURL:server.url,viewport:{width:1440,height:1050}});page.setDefaultTimeout(15000);const errors=[];page.on('pageerror',e=>errors.push(e.message));
    const click=async name=>{await page.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});};
    async function post(name,data={},token){const r=await page.request.post('/api/'+name,{data,headers:token?{Authorization:'Bearer '+token}:{}});assert.equal(r.status(),200,await r.text());return r.json();}
    const token=(await post('login',{role:'personal',password:'demo-bank'})).token,admin=(await post('login',{role:'admin',password:'demo-bank'})).token;
    const s=await post('state',{},token),day=new Date(s.clockDate+'T12:00:00Z');day.setUTCDate(day.getUTCDate()+1);
    let p=await post('card-payment-preview',{merchant:'온결 합성 카페',amount:1000,category:'food'},token);await post('card-payment-confirm',{id:p.id},token);
    p=await post('schedule-preview',{recipient:'잔액 부족 계획',amount:4000000,days:1},token);await post('schedule-confirm',{id:p.id},token);
    p=await post('recurring-preview',{recipient:'매일 합성 이체',amount:500,unit:'day',interval:1,firstDate:day.toISOString().slice(0,10),remainingRuns:3},token);await post('recurring-confirm',{id:p.id},token);
    await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('전체');await click('금융 생활');await page.getByRole('heading',{name:'금융 생활',exact:true}).waitFor();
    const prediction=await post('financial-summary',{},token);assert.equal(prediction.projection.insufficientCount,1);assert.equal(prediction.projection.projectedBalance,3847500);
    mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/financial-desktop.png',fullPage:true});await click('채팅 닫기');
    for(const width of [320,390,768,1440]){await page.setViewportSize({width,height:900});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'financial overflow '+width);}
    await page.setViewportSize({width:390,height:844});await page.screenshot({path:'test-results/financial-mobile.png',fullPage:true});
    await post('clock',{days:3},admin);assert.equal((await post('state',{},token)).balance,prediction.projection.projectedBalance);
    await page.setViewportSize({width:1440,height:1050});await click('AI 챗봇');await page.getByLabel('메시지',{exact:true}).fill('홍길동에게 1000원 보내고 잔액 알려줘 그리고 거래내역 보여줘');await click('보내기');await click('업무 계획 열기');
    for(let i=0;i<3;i++){await click('다음 단계 미리보기');await click('이 단계 확정');}
    assert.equal(await page.locator('.query-result').count(),2);assert.match(await page.locator('.query-result').first().innerText(),/3,846,500원/);assert.match(await page.locator('.query-result').nth(1).innerText(),/5건/);
    assert.deepEqual(errors,[]);console.log('PASS: 월간 기록·등록 계획 예상과 실제 실행 일치, 320~1440px, 채팅 이체→잔액→거래 조회의 서버 값');
  }catch(error){const page=browser?.contexts()[0]?.pages()[0];if(page){console.log(await page.locator('body').innerText());console.log(await page.evaluate(()=>[...document.querySelectorAll('*')].filter(e=>e.scrollWidth>e.clientWidth+2).slice(-12).map(e=>({tag:e.tagName,cls:e.className,client:e.clientWidth,scroll:e.scrollWidth}))));}throw error;}
  finally{await browser?.close();await server.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
