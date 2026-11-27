const assert = require('node:assert/strict');
const { chromium } = require(process.env.BANK_PLAYWRIGHT || '@playwright/test');
const { startTestServer } = require('./scripts/test-server.cjs');

async function main() {
  const server=await startTestServer();
  const baseURL=server.url;
  let browser;
  try {
  browser = await chromium.launch({executablePath:process.env.BANK_CHROME,headless:true});
  try {
    const page = await browser.newPage({baseURL,viewport:{width:390,height:844}});
    const errors=[];
    page.on('pageerror',error=>errors.push(error.message));
    const button = name => page.getByRole('button',{name,exact:true});
    const visible = text => page.getByText(text,{exact:true}).first().waitFor();
    async function click(name) { await button(name).click(); }
    async function role(name, heading) {
      if (await page.getByRole('dialog').count()) await click('채팅 닫기');
      await page.locator('#role').selectOption(name);
      await page.getByRole('heading',{name:heading,exact:true}).waitFor();
    }
    async function chat(text) {
      if (!await page.getByLabel('메시지',{exact:true}).count()) await click('AI 챗봇');
      await page.getByLabel('메시지',{exact:true}).fill(text);
      await click('보내기');
      await page.locator('#notice').waitFor({state:'hidden'});
    }
    await page.goto('/');
    await visible('3,850,000원');
    async function post(name, input={}, token='') {
      return page.evaluate(async ({name,input,token})=>{
        const response=await fetch('/api/'+name,{
          method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},
          body:JSON.stringify(input),
        });
        return {status:response.status,body:await response.json()};
      },{name,input,token});
    }
    const personal=(await post('login',{role:'personal',password:'demo-bank'})).body.token;
    const staff=(await post('login',{role:'staff',password:'demo-bank'})).body.token;
    assert.equal((await post('receipt',{id:'missing'},staff)).status,403);
    assert.equal((await post('match-preview',{ids:['D-101']},personal)).status,403);
    assert.equal((await post('state')).status,401);
    await click('이체');
    await page.getByLabel('받는 분',{exact:true}).fill('홍길동');
    await page.getByLabel('금액 (원)',{exact:true}).fill('50000');
    await click('이체 미리보기');
    await visible('3,800,000원');
    await click('가상 이체 확정');
    await button('가상 이체 확정').waitFor({state:'hidden'});
    await chat('이체확인증 발급');
    await click('이체확인증');
    await visible('가상 이체확인증');
    await visible('50,000원');
    await visible('미확인');
    await click('이 거래에 문의');
    await page.getByLabel('문의 내용').fill('출금 상태를 확인해 주세요');
    await click('이 거래로 문의 접수');
    await visible('거래 문의가 접수되었습니다.');
    await role('staff','고객 문의 검토');
    await click('AI 챗봇');
    await chat('접수 문의');
    await visible('답변 대기 문의 1건 · 고객 문의 검토 화면에서 근거를 확인할 수 있습니다.');
    await visible('합성 통화 전사');
    if (await page.getByRole('dialog').count()) await click('채팅 닫기');
    await page.getByLabel('고객 채팅에 보낼 답변').fill('가상 출금이 정상 처리되었습니다.');
    await click('답변 확정');
    await visible('답변 완료');
    await role('personal','나의 금융');
    await click('AI 챗봇');
    await visible('가상 출금이 정상 처리되었습니다.');
    await visible('3,800,000원');
    console.log('PASS 1: 이체 → 확인증 → 문의 → 직원 검토 → 고객 답변');

    await chat('지난달 월세 찾아줘');
    await visible('지난달 월세 조회 결과 0건입니다. 지연 거래가 반영될 수 있습니다.');
    await role('admin','시연 데이터 관리');
    await chat('지연 거래 상태');
    await visible('모의 0일차 · 지연 월세 데이터 반영 대기');
    if (await page.getByRole('dialog').count()) await click('채팅 닫기');
    await click('지연 월세 거래 반영');
    await visible('가상 월세 거래가 반영되었습니다.');
    await role('personal','나의 금융');
    await click('AI 챗봇');
    const correction=page.locator('.correction');
    await correction.getByText('이전 답변',{exact:true}).click();
    await correction.getByText('조회 범위·근거 보기',{exact:true}).click();
    await correction.getByText('근거 ID RENT-1103',{exact:true}).waitFor();
    await correction.getByText('지난달 월세 조회 결과 0건입니다. 지연 거래가 반영될 수 있습니다.',{exact:true}).waitFor();
    console.log('PASS 2: 지연 거래 → 같은 채팅에 이전 답변 및 새 근거');

    await role('business','기업 입금 대조');
    const business=(await post('login',{role:'business',password:'demo-bank'})).body.token;
    assert.equal(await page.locator('#chat').getByText('지연 거래 상태',{exact:true}).count(),0);
    await click('AI 챗봇');
    await chat('미처리 중 40만 원 이상');
    await visible('미처리 입금 1건');
    await chat('D-101 D-102 정산 미리보기');
    await visible('채팅 정산 미리보기');
    assert.equal((await post('state',{},business)).body.invoices[0].paid,0);
    await click('미리보기 닫기');
    const unconfirmed=(await post('state',{},business)).body;
    assert.equal(unconfirmed.invoices[0].paid,0);
    assert.equal(unconfirmed.settlements.length,0);
    if (await page.getByRole('dialog').count()) await click('채팅 닫기');
    await click('합성 사례로 규칙 시험');
    await visible('과거 반례');
    await click('이 규칙 승인');
    await page.getByText('규칙 후보',{exact:true}).first().waitFor();
    await chat('D-101 D-102 정산 미리보기');
    await visible('확정 후 미수금');
    await click('채팅 정산 확정');
    await visible('정산 완료');
    await visible('0원');
    assert.equal(await page.getByText('확정 완료',{exact:true}).count(),2);
    if (await page.getByRole('dialog').count()) await click('채팅 닫기');
    await click('정산 보고서 보기');
    await visible('가상 정산 보고서');
    await visible('포함 입금');
    await visible('제외 입금');
    await visible('D-101');
    await visible('D-102');
    assert.equal((await post('state',{},personal)).body.settlements,undefined);
    const previewA=(await post('transfer-preview',{recipient:'중복 검증',amount:100},personal)).body;
    const previewB=(await post('transfer-preview',{recipient:'이전 잔액',amount:200},personal)).body;
    const requests=await Promise.all([
      post('transfer-confirm',{id:previewA.id},personal),
      post('transfer-confirm',{id:previewA.id},personal),
    ]);
    assert.deepEqual(requests[0],requests[1]);
    assert.equal(requests[0].status,200);
    assert.equal((await post('transfer-confirm',{id:previewB.id},personal)).status,409);
    assert.equal((await post('state',{},personal)).body.balance,3799900);
    const admin=(await post('login',{role:'admin',password:'demo-bank'})).body.token;
    async function reserve(recipient, amount) {
      const proposal=await post('schedule-preview',{recipient,amount,days:1},personal);
      assert.equal(proposal.status,200);
      const confirmed=await post('schedule-confirm',{id:proposal.body.id},personal);
      assert.equal(confirmed.status,200);
      return confirmed.body.id;
    }
    await reserve('실행 사례',100);
    await reserve('잔액 부족 사례',10000000);
    const canceled=await reserve('취소 사례',5000);
    const cancellation=await post('cancel-preview',{scheduleId:canceled},personal);
    assert.equal((await post('cancel-confirm',{id:cancellation.body.id},personal)).status,200);
    assert.equal((await post('clock',{days:1},admin)).status,200);
    const updated=(await post('state',{},personal)).body;
    assert.deepEqual(updated.schedules.map(entry=>entry.status),['처리 완료','실패 · 잔액 부족','취소 완료']);
    assert.equal(updated.balance,3799800);
    await role('personal','나의 금융');
    await click('AI 챗봇');
    assert.equal(await page.locator('#chat').getByText('미처리 중 40만 원 이상',{exact:true}).count(),0);
    await role('business','기업 입금 대조');
    await click('AI 챗봇');
    await visible('미처리 입금 1건');
    await visible('정산을 확정했습니다. 확정 기록에서 보고서를 열 수 있습니다.');
    assert.equal(await button('채팅 정산 확정').count(),0);
    await page.reload();
    await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();
    await role('business','기업 입금 대조');
    await click('AI 챗봇');
    await visible('미처리 입금 1건');
    await role('personal','나의 금융');
    await click('AI 챗봇');
    await chat('홍길동에게 1,200원 이체해 줘');
    await visible('채팅 이체 미리보기');
    assert.equal((await post('state',{},personal)).body.balance,3799800);
    await click('채팅 이체 확정');
    await visible('가상 이체가 처리되었습니다. 수취 확인은 미확인입니다.');
    assert.equal((await post('state',{},personal)).body.balance,3798600);
    await chat('이번 달 이체 내역');
    await visible('이체 내역 4건');
    await chat('그중 10,000원 이상');
    await visible('이체 내역 1건');
    await page.locator('#chat .transfer-search-scope').filter({hasText:'10,000원 이상'}).waitFor();
    await visible('변경 · 최소 금액');
    await visible('유지 · 조회 월');
    await chat('받는 분 홍길동만');
    const filtered=(await post('state',{},personal)).body.messages.findLast(item=>item.type==='transfer-search');
    assert.equal(filtered.filters.min,10000);
    assert.equal(filtered.filters.recipient,'홍길동');
    assert.equal(filtered.items[0].amount,50000);
    await chat('첫 번째 확인증');
    assert.equal(await page.locator('#chat .bubble').last().locator('p').first().textContent(),
      '홍길동님 이체 50,000원 · 은행 처리 완료 · 수취 확인 미확인');
    await chat('두 번째 확인증');
    await visible('직전 이체 조회 결과에서 발급할 번호를 알려 주세요.');
    await page.getByText('조회 조건 수정',{exact:true}).click();
    const queryEditor=page.locator('form[data-form="transfer-query"]');
    await queryEditor.getByLabel('최소 금액 (원)',{exact:true}).fill('');
    await queryEditor.getByLabel('최대 금액 (원)',{exact:true}).fill('0');
    await click('수정한 조건으로 조회');
    await visible('이체 내역 0건');
    await visible('해제 · 최소 금액');
    await visible('변경 · 최대 금액');
    await chat('예약 이체 실패 약관');
    const policyBubble=page.locator('.bubble').filter({hasText:'예약 이체는 실행 시점에 잔액을 확인합니다.'}).last();
    await policyBubble.getByText('조회 범위·근거 보기',{exact:true}).click();
    await policyBubble.getByText('가상 예약 이체 안내 · 제2조 · v1',{exact:true}).waitFor();
    const unknown=await post('chat',{text:'주택담보 약관'},personal);
    assert.equal(unknown.body.evidence.trace.count,0);
    const {searchPolicies}=await import('./policy.mjs');
    assert.equal(searchPolicies('이체 출금 수취','2025-12-31T14:59:59Z').matches[0].id,'TRANSFER-04-v1');
    assert.equal(searchPolicies('이체 출금 수취','2025-12-31T15:00:00Z').matches[0].id,'TRANSFER-04-v2');
    for (const width of [320,1280]) {
      await page.setViewportSize({width,height:844});
      if (await page.getByRole('dialog').count()) await click('채팅 닫기');
      await click('AI 챗봇');
      assert.equal(await page.getByLabel('메시지',{exact:true}).evaluate(input=>document.activeElement===input),true);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>window.innerWidth),false);
      await click('채팅 닫기');
      assert.equal(await page.getByLabel('메시지',{exact:true}).count(),0);
    }
    await click('계좌');
    await click('잔액증명서 발급');
    await visible('가상 잔액증명서');
    await visible('3,798,600원');
    await click('계좌로 돌아가기');
    await page.getByLabel('거래내역서 조회 월 (선택)').fill('2000-01');
    await click('이체 거래내역서 발급');
    await visible('가상 이체 거래내역서');
    await visible('0건');
    await click('계좌로 돌아가기');
    await click('이체 거래내역서 발급');
    await visible('4건');
    await visible('51,400원');
    assert.equal((await post('statement',{kind:'balance'},staff)).status,403);
    await click('AI 챗봇');
    await chat('잔액증명서 발급');
    await visible('발급 시점의 가상 원화 잔액은 3,798,600원입니다.');
    await click('발급한 잔액증명서 열기');
    await visible('가상 잔액증명서');
    assert.deepEqual(errors,[]);
    console.log('PASS 3: 규칙 반례 → 합산 정산 → 미수금 및 일정 갱신');
    console.log('PASS 4: 역할별 접근 제한, 중복 이체 확정, 이전 잔액 미리보기 거부');
    console.log('PASS 5: 예약 실행, 잔액 부족 실패, 실행 전 취소');
    console.log('PASS 6: 채팅 이체 미리보기, 명시적 확정, 잔액 반영');
    console.log('PASS 7: 약관 검색, 인용 표시, 근거 부족, 서울 날짜 기준 버전 경계');
    console.log('PASS 8: 이체 조회 조건 유지, 번호로 확인증 선택, 잘못된 번호 거부');
    console.log('PASS 9: 역할별 화면 대화 분리, 기업 정산 확인 전 변경 없음, 320px·1280px 채팅 열기 및 닫기');
    console.log('PASS 10: 역할 전환 및 새로고침 후 대화 복구, 과거 확인 버튼 비표시');
    console.log('PASS 11: 잔액증명서, 월별 빈 거래내역, 전체 합계, 직원 계좌 서류 접근 거부');
    const portfolio=await browser.newPage({baseURL,viewport:{width:320,height:760}});
    try {
      await portfolio.goto('/portfolio');
      await portfolio.getByRole('heading',{name:/온결은행.*대화에서/}).waitFor();
      await portfolio.getByRole('heading',{name:'AI 챗봇이 연결하는 업무'}).waitFor();
      await portfolio.getByRole('link',{name:'기술 구성'}).click();
      assert.equal(new URL(portfolio.url()).hash,'#stack');
      await portfolio.getByRole('heading',{name:'어떻게 확인했나'}).waitFor();
      assert.equal(await portfolio.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
      const loggedIn=portfolio.waitForResponse(response=>new URL(response.url()).pathname==='/api/login');
      await portfolio.getByRole('link',{name:'AI 챗봇 체험하기'}).click();
      const session=await (await loggedIn).json();
      await portfolio.getByRole('heading',{name:'온결 AI',exact:true}).waitFor();
      await portfolio.getByRole('button',{name:'채팅 닫기'}).click();
      await portfolio.getByRole('link',{name:'프로젝트 포트폴리오'}).waitFor();
      await portfolio.locator('#notice').waitFor({state:'hidden'});
      await portfolio.getByRole('button',{name:'세션 종료',exact:true}).click();
      await portfolio.waitForURL('**/portfolio');
      assert.equal((await post('state',{},session.token)).status,401);
      console.log('PASS 12: 모바일 프로젝트 포트폴리오 → AI 챗봇 → 세션 폐기');
    } finally { await portfolio.close(); }
  } finally { await browser.close(); }
  } finally { await server.close(); }
}
main().catch(error=>{ console.error(error); process.exitCode=1; });
