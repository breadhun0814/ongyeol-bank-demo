const assert=require('node:assert/strict');
const {chromium}=require(process.env.BANK_PLAYWRIGHT || '@playwright/test');
const {startTestServer}=require('../scripts/test-server.cjs');

async function main(){
  const server=await startTestServer();let browser;
  try{
    browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});
    const page=await browser.newPage({baseURL:server.url,viewport:{width:1440,height:1050}});page.setDefaultTimeout(15000);
    const errors=[];page.on('pageerror',e=>errors.push(e.message));
    const click=async name=>{await page.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});};
    let token;async function post(name,data={}){const r=await page.request.post('/api/'+name,{data,headers:token?{Authorization:'Bearer '+token}:{}});assert.equal(r.status(),200,await r.text());return r.json();}
    token=(await post('login',{role:'personal',password:'demo-bank'})).token;
    await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('가상 이체');
    await page.locator('form[data-form="transfer"] [name="recipient"]').fill('응답 유실 고객');await page.locator('form[data-form="transfer"] [name="amount"]').fill('5000');await click('이체 미리보기');
    let confirmations=0;
    await page.route('**/api/transfer-confirm',async route=>{if(confirmations++===0){const r=await route.fetch();assert.equal(r.status(),200);await route.abort('connectionfailed');}else await route.continue();});
    await page.getByRole('button',{name:'가상 이체 확정',exact:true}).click();await page.getByRole('button',{name:'다시 시도',exact:true}).waitFor();
    let s=await post('state');assert.equal(s.balance,3845000);assert.equal(s.transfers.length,1);
    await click('다시 시도');s=await post('state');assert.equal(s.transfers.length,1);assert.equal(s.balance,3845000);await page.unroute('**/api/transfer-confirm');
    await click('전체');await click('내 업무·양식');await page.locator('form[data-form="work-parse"] input').fill('홍길동에게 100원 보내고 카드 잠가줘');await click('규칙 기반으로 단계 나누기');await click('업무 계획 저장');
    let prepared=0;
    await page.route('**/api/work-preview',async route=>{if(prepared++===0){const r=await route.fetch();assert.equal(r.status(),200);await route.abort('connectionfailed');}else await route.continue();});
    await page.getByRole('button',{name:'다음 단계 미리보기',exact:true}).click();await page.getByRole('button',{name:'다시 시도',exact:true}).waitFor();
    await page.getByRole('button',{name:'다시 시도',exact:true}).click();await page.getByRole('heading',{name:'1단계 실행 전 확인',exact:true}).waitFor();
    await click('이 단계 확정');await click('남은 단계 취소');await page.unroute('**/api/work-preview');
    s=await post('state');assert.equal(s.transfers.length,2);assert.equal(s.balance,3844900);
    await page.locator('.chat-settings summary').click();await page.locator('#ai-mode').selectOption('local');
    await page.getByLabel('메시지',{exact:true}).fill('김하늘에게 200원 보내줘');await click('보내기');await page.getByRole('button',{name:'AI 이체 확정',exact:true}).waitFor();
    const p=await post('transfer-preview',{recipient:'다른 화면 이체',amount:10});await post('transfer-confirm',{id:p.id});
    await click('AI 이체 확정');await click('최신 내용으로 다시 확인');
    s=await post('state');assert.equal(s.balance,3844890);await click('AI 이체 확정');s=await post('state');assert.equal(s.balance,3844690);assert.equal(s.transfers.length,4);
    assert.deepEqual(errors,[]);
    console.log('PASS: 확정 응답 유실 후 1회 처리, 계획 미리보기 응답 유실·409 복구, 변경된 AI 승인 재확인·추가 승인 (모델 미사용 규칙 대체 경로)');
  }catch(error){const page=browser?.contexts()[0]?.pages()[0];if(page)console.log(await page.locator('body').innerText());throw error;}
  finally{await browser?.close();await server.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
