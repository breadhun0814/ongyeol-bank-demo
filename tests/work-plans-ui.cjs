const assert=require('node:assert/strict');
const {chromium}=require(process.env.BANK_PLAYWRIGHT || '@playwright/test');
const {mkdirSync}=require('node:fs');
const {startTestServer}=require('../scripts/test-server.cjs');

async function main() {
  const server=await startTestServer();let browser;
  try {
    browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});
    const page=await browser.newPage({baseURL:server.url,viewport:{width:1440,height:1000}});
    page.setDefaultTimeout(15000);const errors=[];page.on('pageerror',e=>errors.push(e.message));
    const click=async name=>{await page.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});};
    async function chat(text){await page.getByLabel('메시지',{exact:true}).fill(text);await click('보내기');await page.locator('#notice').waitFor({state:'hidden'});}
    await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();
    await chat('홍길동에게 5만원 보내고 카드 잠가줘');await click('업무 계획 열기');
    await page.getByRole('heading',{name:'내 업무',exact:true}).waitFor();
    assert.equal(await page.locator('.work-step-list>li').count(),2);
    await click('이번 실행 수정');
    const editor=page.locator('form[data-form="work-editor"]');
    await editor.locator('[name="name"]').fill('월말 나의 업무');
    await editor.locator('[name="amount-0"]').fill('12000');
    await click('단계 추가');
    await page.locator('form[data-form="work-editor"] [name="kind-2"]').selectOption('transactions-document');
    await page.locator('form[data-form="work-editor"] [name="period-2"]').selectOption('last-month');
    await click('이번 업무 변경 저장');
    await click('다음 단계 미리보기');
    await page.getByRole('heading',{name:'1단계 실행 전 확인',exact:true}).waitFor();
    await page.reload();await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();
    await click('전체');await click('내 업무·양식');await click('열기·재개');
    await page.getByRole('heading',{name:'1단계 실행 전 확인',exact:true}).waitFor();
    await click('이 단계 확정');
    await page.locator('.work-step-list>li').first().getByText('완료',{exact:true}).waitFor();
    await click('다음 단계 미리보기');await click('이 단계 확정');
    await page.locator('.work-step-list>li').nth(1).getByText('완료',{exact:true}).waitFor();
    await click('다음 단계 미리보기');await click('이 단계 확정');
    await page.getByRole('button',{name:'완료한 업무를 양식으로 저장',exact:true}).waitFor();
    await click('발급 문서 열기');await page.getByRole('heading',{name:'가상 이체 거래내역서',exact:true}).waitFor();
    await click('전체');await click('내 업무·양식');
    await page.locator('form[data-form="template-save"] input').fill('월말 재사용 양식');
    await click('완료한 업무를 양식으로 저장');await click('새 실행 만들기');
    assert.equal(await page.locator('.work-step-list .status-tag').filter({hasText:'대기'}).count(),3);
    await click('앞으로 쓸 양식 수정');
    await page.locator('form[data-form="work-editor"] [name="amount-0"]').fill('500');
    await click('양식 변경 저장');
    assert.match(await page.locator('.work-step-list>li').first().innerText(),/12,000원/);
    mkdirSync('test-results',{recursive:true});
    await page.screenshot({path:'test-results/work-plans-desktop.png',fullPage:true});
    for(const width of [320,390,768,1440]){
      await page.setViewportSize({width,height:900});
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'plan overflow '+width);
    }
    await page.setViewportSize({width:390,height:844});
    await page.screenshot({path:'test-results/work-plans-mobile.png',fullPage:true});
    assert.deepEqual(errors,[]);
    console.log('PASS: 채팅 복합 업무 분해·순서/금액 편집·승인 복구·3단계 실행·문서·양식 재실행/독립 수정, 320~1440px');
  } catch(error){
    console.error('원래 업무 양식 검사 실패:',error);
    const page=browser?.contexts()[0]?.pages()[0];
    if(page)try{console.log(await page.locator('body').innerText({timeout:2000}));}
    catch(diagnostic){console.error('추가 화면 진단 실패:',diagnostic.message);}
    throw error;
  }
  finally{await browser?.close();await server.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
