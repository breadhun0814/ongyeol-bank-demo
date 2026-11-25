const assert=require('node:assert/strict');
const fs=require('node:fs');
const {chromium}=require(process.env.BANK_PLAYWRIGHT||'@playwright/test');
const {startTestServer}=require('../scripts/test-server.cjs');
async function main(){
 const server=await startTestServer();let browser;
 try{
  browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});const page=await browser.newPage({baseURL:server.url,viewport:{width:1440,height:1050}});page.setDefaultTimeout(12000);
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  const click=async name=>{await page.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});};
  const token=(await(await page.request.post('/api/login',{data:{role:'personal',password:'demo-bank'}})).json()).token;
  async function post(name,data={}){const r=await page.request.post('/api/'+name,{data,headers:{Authorization:'Bearer '+token}});assert.equal(r.status(),200,await r.text());return r.json();}
  await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('계좌');await click('입출금계좌 상세·한도');
  await page.getByRole('heading',{name:'입출금계좌 상세',level:1,exact:true}).waitFor();
  const alias=page.locator('form[data-form="account-alias"]');await alias.locator('input').fill('나의 생활비');await alias.getByRole('button').click();await page.getByRole('heading',{name:'나의 생활비',exact:true}).waitFor();
  const limits=page.locator('form[data-form="transfer-limits"]');await limits.locator('[name="perTransfer"]').fill('100000');await limits.locator('[name="daily"]').fill('150000');await limits.getByRole('button').click();
  await page.getByRole('heading',{name:'즉시 이체 한도 변경 확인',exact:true}).waitFor();assert.equal((await post('account-overview')).limits.revision,0);
  await click('즉시 이체 한도 변경 확정');assert.equal((await post('account-overview')).limits.perTransfer,100000);
  fs.mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/account-services-desktop.png',fullPage:true});
  await click('이체');await click('받는 분');
  const payee=page.locator('form[data-form="payee"]');await payee.locator('[name="name"]').fill('김하늘');await payee.locator('[name="alias"]').fill('모임 회비');await payee.locator('[name="bankName"]').fill('가상 새봄은행');await payee.locator('[name="accountNumber"]').fill('DEMO-100-200');await payee.locator('[name="memo"]').fill('11월 <회비>');await payee.getByRole('button',{name:'받는 분 저장',exact:true}).click();
  await page.getByRole('button',{name:'이 받는 분으로 이체',exact:true}).waitFor();await click('이 받는 분으로 이체');
  const transfer=page.locator('form[data-form="transfer"]');assert.equal(await transfer.locator('[name="recipient"]').inputValue(),'김하늘');assert.equal(await transfer.locator('[name="memo"]').inputValue(),'11월 <회비>');
  await transfer.locator('[name="amount"]').fill('50000');await transfer.locator('[name="senderName"]').fill('온결 모임');await transfer.getByRole('button').click();
  await page.getByRole('heading',{name:'이체 내용을 확인해 주세요',exact:true}).waitFor();assert.equal((await post('state')).balance,3850000);
  await click('가상 이체 확정');assert.equal((await post('state')).balance,3800000);
  await click('방금 이체 확인증');await page.getByRole('heading',{name:'가상 이체확인증',exact:true}).waitFor();
  assert((await page.locator('.receipt').innerText()).includes('11월 <회비>'));assert((await page.locator('.receipt').innerText()).includes('DEMO-100-200'));assert.equal(await page.locator('.receipt script').count(),0);
  await page.screenshot({path:'test-results/account-transfer-receipt.png',fullPage:true});
  await click('이체');await click('다시 이체 준비');assert.equal(await page.locator('form[data-form="transfer"] [name="amount"]').inputValue(),'50000');assert.equal((await post('state')).balance,3800000);
  await click('계좌 상세·이체 한도');
  for(const width of [320,390,768,1440]){await page.setViewportSize({width,height:900});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'account overflow '+width);}
  await page.setViewportSize({width:390,height:844});await page.screenshot({path:'test-results/account-services-mobile.png',fullPage:false});await click('AI 챗봇');
  const chat=page.locator('form[data-form="chat"]');await chat.locator('input').fill('1회 20만 원 하루 50만 원 이체 한도로 변경해줘');await chat.getByRole('button',{name:'보내기',exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});
  await page.locator('.chat-tasks').getByRole('button',{name:'즉시 이체 한도 변경 확정',exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});assert.equal((await post('account-overview')).limits.daily,500000);assert.equal((await post('state')).balance,3800000);
  assert.deepEqual(errors,[]);console.log('PASS: 계좌 상세·별칭·별도 승인 한도·수취인 은행/계좌·기본 메모·보내는 분 표시·확인증·재이체 준비·채팅 한도 변경·320~1440px');
 }catch(error){const page=browser?.contexts()[0]?.pages()[0];if(page){fs.mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/account-services-failure.png',fullPage:true}).catch(()=>{});console.error(await page.locator('body').innerText({timeout:1500}).catch(()=>''));}throw error;}
 finally{await browser?.close();await server.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
