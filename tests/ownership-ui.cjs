const assert=require('node:assert/strict');
const {chromium}=require(process.env.BANK_PLAYWRIGHT || '@playwright/test');
const {mkdirSync}=require('node:fs');
const {startTestServer}=require('../scripts/test-server.cjs');

async function main() {
  const server=await startTestServer();
  let browser;
  try {
    browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});
    const page=await browser.newPage({baseURL:server.url,viewport:{width:390,height:844}});
    page.setDefaultTimeout(10000);
    const errors=[];
    page.on('pageerror',error=>errors.push(error.message));
    const click=async name=>page.getByRole('button',{name,exact:true}).click();
    const visible=async text=>page.getByText(text,{exact:true}).first().waitFor();
    async function role(value,heading) {
      if (await page.getByRole('dialog').count()) await click('채팅 닫기');
      await page.locator('#role').selectOption(value);
      await page.getByRole('heading',{name:heading,exact:true}).waitFor();
      await page.locator('#notice').waitFor({state:'hidden'});
    }
    await page.goto('/');
    await visible('3,850,000원');
    await click('이체');
    await page.getByLabel('받는 분',{exact:true}).fill('온결검증');
    await page.getByLabel('금액 (원)',{exact:true}).fill('50000');
    await click('이체 미리보기');
    await click('가상 이체 확정');
    await page.getByRole('button',{name:'가상 이체 확정',exact:true}).waitFor({state:'hidden'});
    await click('AI 챗봇');
    await page.getByLabel('메시지',{exact:true}).fill('이체확인증 발급');
    await click('보내기');
    await click('이 거래에 문의');
    await page.getByLabel('문의 내용',{exact:true}).fill('담당자 재배정 확인');
    await click('이 거래로 문의 접수');
    await visible('거래 문의가 접수되었습니다.');
    await role('personal-2','나의 금융');
    await click('AI 챗봇');
    await visible('3,850,000원');
    await visible('최근 가상 이체가 없습니다.');
    assert.equal(await page.getByText('담당자 재배정 확인',{exact:true}).count(),0);
    await role('admin','시연 데이터 관리');
    await page.getByLabel('배정 직원',{exact:true}).selectOption('staff-2');
    await click('문의 배정 저장');
    await page.locator('#notice').waitFor({state:'hidden'});
    await page.getByText('심사 기록',{exact:true}).click();
    await visible('staff-2');
    await role('staff','고객 문의 검토');
    await visible('배정된 접수 문의가 없습니다.');
    await role('staff-2','고객 문의 검토');
    await visible('담당자 재배정 확인');
    await visible('합성 통화 전사');
    await page.getByLabel('고객 채팅에 보낼 답변',{exact:true}).fill('배정된 직원이 가상 이체 근거를 검토했습니다.');
    await click('답변 확정');
    await visible('답변 완료');
    mkdirSync('test-results',{recursive:true});
    await page.screenshot({path:'test-results/staff-mobile.png',fullPage:true});
    await role('personal','나의 금융');
    await visible('3,800,000원');
    await click('AI 챗봇');
    await visible('배정된 직원이 가상 이체 근거를 검토했습니다.');
    await page.screenshot({path:'test-results/customer-mobile.png',fullPage:true});
    await role('personal-2','나의 금융');
    await click('AI 챗봇');
    assert.equal(await page.getByText('배정된 직원이 가상 이체 근거를 검토했습니다.',{exact:true}).count(),0);
    await role('business','기업 입금 대조');
    await page.locator('input[value="D-101"]').check();
    await click('선택 입금 미리보기');
    await click('담당자 정산 확정');
    await visible('450,000원');
    await role('business-2','기업 입금 대조');
    await visible('750,000원');
    await visible('확정 기록이 없습니다.');
    await page.setViewportSize({width:1280,height:900});
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>window.innerWidth),false);
    await page.screenshot({path:'test-results/business-desktop.png',fullPage:true});
    assert.deepEqual(errors,[]);
    console.log('PASS: UI 고객·기업 분리, 관리자 문의 재배정, 이전 담당자 접근 차단, 새 직원 답변과 고객 채팅 연결');
  } catch(error) {
    const current=browser?.contexts()[0]?.pages()[0];
    if (current) console.log('오류 시 화면',await current.locator('body').innerText());
    throw error;
  } finally {await browser?.close();await server.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
