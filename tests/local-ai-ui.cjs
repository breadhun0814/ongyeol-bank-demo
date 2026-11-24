const assert=require('node:assert/strict');
const {chromium}=require(process.env.BANK_PLAYWRIGHT || '@playwright/test');
const {mkdirSync}=require('node:fs');
const {startTestServer}=require('../scripts/test-server.cjs');

async function main() {
  process.env.BANK_TEST_AI_MODE='local';
  const server=await startTestServer();
  let browser;
  try {
    browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});
    const page=await browser.newPage({baseURL:server.url,viewport:{width:390,height:844}});
    page.setDefaultTimeout(90000);
    const errors=[];
    page.on('pageerror',error=>errors.push(error.message));
    const click=async name=>page.getByRole('button',{name,exact:true}).click();
    const visible=async text=>page.getByText(text,{exact:true}).first().waitFor();
    async function chat(text) {
      if (!await page.getByLabel('메시지',{exact:true}).count()) await click('AI 챗봇');
      await page.getByLabel('메시지',{exact:true}).fill(text);
      await click('보내기');
      await page.locator('#notice').waitFor({state:'hidden'});
    }
    await page.goto('/');
    await visible('3,850,000원');
    await click('AI 챗봇');
    assert.equal(await page.getByLabel('응답 방식',{exact:true}).inputValue(),'local','실제 로컬 모델을 사용할 수 없습니다.');
    await chat('정민수에게 12,000원 보내줘');
    await page.getByRole('heading',{name:'AI 업무 승인 대기',exact:true}).waitFor();
    await visible('3,850,000원');
    await visible('3,838,000원');
    mkdirSync('test-results',{recursive:true});
    await page.screenshot({path:'test-results/ai-approval-mobile.png',fullPage:false});
    await page.reload();
    await page.getByRole('heading',{name:'AI 업무 승인 대기',exact:true}).waitFor();
    await click('AI 이체 확정');
    await visible('정민수님에게 가상 이체 12,000원 처리 완료 · 수취 확인 미확인');
    await visible('3,838,000원');
    assert.equal(await page.getByRole('button',{name:'AI 이체 확정',exact:true}).count(),0);
    await click('이체확인증');
    await visible('가상 이체확인증');
    await chat('이번 달 이체 내역');
    await visible('이체 내역 1건');
    await page.getByText('조회 조건 수정',{exact:true}).click();
    await page.locator('form[data-form="transfer-query"]').getByLabel('받는 분 (선택)',{exact:true}).fill('없는 고객');
    await click('수정한 조건으로 조회');
    await visible('이체 내역 0건');
    await page.reload();
    await visible('3,838,000원');
    await chat('그중 1,000원 이상');
    const latestSearch=page.locator('#chat .bubble').last();
    await latestSearch.getByText('이체 내역 0건',{exact:true}).waitFor();
    assert.match(await latestSearch.locator('.transfer-search-scope').textContent(),/없는 고객/);
    await chat('예약 이체 실패 약관을 설명해줘');
    const aiBubble=page.locator('#chat .bubble').last();
    await aiBubble.getByText('AI 처리 기록',{exact:true}).click();
    await aiBubble.getByText('실제 로컬 모델 추론 · qwen3:4b',{exact:true}).waitFor();
    await aiBubble.getByText('조회 범위·근거 보기',{exact:true}).click();
    await aiBubble.getByText('가상 예약 이체 안내 · 제2조 · v1',{exact:true}).waitFor();
    await page.setViewportSize({width:1280,height:900});
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
    await page.screenshot({path:'test-results/ai-rag-desktop.png',fullPage:true});
    await click('AI 평가');
    await page.getByRole('heading',{name:'로컬 AI 평가 기록',exact:true}).waitFor();
    await visible('6/8');
    await page.screenshot({path:'test-results/ai-evaluation-desktop.png',fullPage:true});
    await page.locator('#role').selectOption('personal-2');
    await page.locator('#notice').waitFor({state:'hidden'});
    await visible('3,850,000원');
    await click('AI 챗봇');
    assert.equal(await page.getByText('정민수님에게 가상 이체 12,000원 처리 완료 · 수취 확인 미확인',{exact:true}).count(),0);
    assert.equal(await page.locator('[data-workflow]').count(),0);
    assert.deepEqual(errors,[]);
    console.log('PASS: 실제 Qwen3·임베딩·Qdrant UI, 승인 전 미변경, 새로고침 후 승인 복구, 이체확인증, RAG 근거·처리 기록, 고객 분리');
  } catch(error) {
    const page=browser?.contexts()[0]?.pages()[0];
    if (page) console.log('AI UI 오류 시 화면',await page.locator('body').innerText());
    throw error;
  } finally {await browser?.close();await server.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
