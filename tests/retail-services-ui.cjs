const assert = require('node:assert/strict');
const {chromium} = require(process.env.BANK_PLAYWRIGHT || '@playwright/test');
const {startTestServer} = require('../scripts/test-server.cjs');

async function main() {
  const server = await startTestServer();
  let browser;
  try {
    browser = await chromium.launch({executablePath: process.env.BANK_CHROME, headless: true});
    const page = await browser.newPage({baseURL: server.url, viewport: {width: 390, height: 840}});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    const button = name => page.getByRole('button', {name, exact: true});
    const idle = () => page.locator('#notice').waitFor({state: 'hidden'});
    const click = async name => { await button(name).click(); await idle(); };
    async function post(operation, data = {}, token) {
      const response = await page.request.post('/api/' + operation, {
        data, headers: token ? {Authorization: 'Bearer ' + token} : {},
      });
      assert.equal(response.status(), 200, await response.text());
      return response.json();
    }
    const peer = (await post('login', {role: 'personal', username: 'personal-2', password: 'demo-bank'})).token;
    const account = await post('account-overview', {}, peer);
    await post('alert-create', {name: '받은 돈 확인', kind: 'internal-incoming', threshold: 2500}, peer);
    const firstSession = (await post('login', {role: 'personal', password: 'demo-bank'})).token;
    await post('payee-create', {name: '합성 받는 분', alias: '내부 회비', bankName: '온결은행', accountNumber: account.demoAccountNumber}, firstSession);
    await page.goto('/');
    await page.getByRole('heading', {name: '나의 금융'}).waitFor();
    await click('내부 회비');
    const transfer = page.locator('form[data-form="everyday-internal-transfer"]');
    assert.equal(await transfer.getByLabel('받는 분 시연 계좌번호').inputValue(), account.demoAccountNumber);
    await transfer.getByLabel('내부 이체 금액 (원)', {exact: true}).fill('2500');
    await transfer.getByLabel('내부 이체 메모 (선택)').fill('보내는 고객 메모');
    await click('내부 이체 미리보기');
    assert.equal((await post('state', {}, peer)).balance, account.balance);
    await click('내부 이체 확정');
    assert.equal((await post('state', {}, peer)).balance, account.balance + 2500);
    await click('AI 챗봇');
    await page.getByLabel('메시지', {exact: true}).fill('이번 달 내부 이체 출금 내역 보여줘');
    await click('보내기');
    await page.locator('#chat .bubble').last().getByText(/출금 1건 · 합계 2,500원/).waitFor();
    await click('보낸 이체 확인증 열기');
    await page.getByText('온결은행 입금 완료', {exact: true}).waitFor();
    await page.getByText('보내는 고객 메모', {exact: true}).waitFor();
    await click('받는 계좌 즐겨찾기');
    await button('받는 분 수정 저장').waitFor();
    assert.equal(await page.locator('form[data-form="payee"] [name="alias"]').inputValue(), '내부 회비');
    const receiver = await browser.newPage({baseURL: server.url, viewport: {width: 390, height: 840}});
    try {
      await receiver.goto('/?chat=1');
      await receiver.getByRole('heading', {name: '나의 금융'}).waitFor();
      await receiver.locator('#role').selectOption('personal-2');
      await receiver.locator('#notice').waitFor({state: 'hidden'});
      await receiver.locator('.balance').filter({hasText: '3,852,500원'}).waitFor();
      await receiver.getByLabel('메시지', {exact: true}).fill('내부 이체 입금 알림 보여줘');
      await receiver.getByRole('button', {name: '보내기', exact: true}).click();
      await receiver.locator('#chat .bubble').last().getByText(/받은 돈 확인.*내부 이체 입금/).waitFor();
      await receiver.locator('#notice').waitFor({state: 'hidden'});
      await receiver.getByLabel('메시지', {exact: true}).fill('이번 달 “기본 계좌”로 받은 내부 이체 입금 내역 보여줘');
      await receiver.getByRole('button', {name: '보내기', exact: true}).click();
      await receiver.locator('#chat .bubble').last().getByText(/입금 1건 · 합계 2,500원/).waitFor();
      await receiver.getByRole('button', {name: '입금 계좌 내역 열기'}).click();
      await receiver.getByRole('heading', {name: '입출금계좌 내역'}).waitFor();
      await receiver.locator('main').getByRole('button', {name: '입금 확인증 열기', exact: true}).click();
      await receiver.getByRole('heading', {name: '가상 입금 확인증'}).waitFor();
      await receiver.getByText('2,500원', {exact: true}).waitFor();
      assert.equal(await receiver.getByText('보내는 고객 메모', {exact: true}).count(), 0);
    } finally {
      await receiver.close();
    }
    await click('AI 챗봇');
    await page.locator('#chat .bubble').last().getByRole('button', {name: '보낸 이체 확인증 열기'}).click();
    await click('이 확인증으로 다시 이체 준비');
    assert.equal(await transfer.getByLabel('받는 분 시연 계좌번호').inputValue(), account.demoAccountNumber);
    assert.equal(await transfer.getByLabel('내부 이체 메모 (선택)').inputValue(), '보내는 고객 메모');
    assert.equal((await post('state', {}, peer)).balance, account.balance + 2500);
    const opening=await post('checking-open-preview', {name:'합성 추가 입금 계좌'}, peer);
    const added=await post('checking-open-confirm', {id:opening.id}, peer);
    await transfer.getByLabel('받는 분 시연 계좌번호').fill(added.number);
    await transfer.getByLabel('내부 이체 금액 (원)').fill('100');
    await click('내부 이체 미리보기');
    await click('내부 이체 확정');
    await click('이체확인증');
    await click('받는 계좌 즐겨찾기');
    await button('받는 분 저장').waitFor();
    assert.equal(await page.locator('form[data-form="payee"] [name="accountNumber"]').inputValue(), added.number);
    await page.locator('form[data-form="payee"] [name="name"]').fill('추가 받는 계좌');
    await click('받는 분 저장');
    await button('이 받는 분으로 이체').nth(1).waitFor();

    await click('카드');
    await page.getByLabel('온라인 결제 허용').uncheck();
    await page.getByLabel('1회 결제 한도 (원)').fill('3000');
    await click('카드 사용 제어 미리보기');
    await click('카드 사용 제어 확정');
    assert.equal(await page.getByLabel('온라인 결제 허용').isChecked(), false);
    await page.getByText('가상 결제 체험', {exact: true}).click();
    const payment = page.locator('form[data-form="card-payment"]');
    await payment.getByLabel('가상 가맹점').fill('온결 합성 상점');
    await payment.getByLabel('결제할 금액 (원)').fill('1000');
    await click('가상 결제 미리보기');
    await click('가상 결제 확정');
    await page.getByText('이 결제에 이의제기', {exact: true}).click();
    await page.getByLabel('이의제기 사유').fill('제가 승인한 거래가 아닙니다.');
    await click('이의제기 미리보기');
    await click('카드 결제 이의제기 확정');
    await page.getByText('이의제기 진행 상태', {exact: true}).waitFor();

    await click('전체');
    await click('설정');
    await click('활성 세션 조회');
    await page.getByText('현재 세션', {exact: true}).waitFor();
    const firstSessionId = (await post('security-sessions', {}, firstSession)).sessions.find(session => session.current).id;
    await page.locator(`[data-action="security-session-prompt:${firstSessionId}"]`).click();
    await click('이 세션 종료 확정');
    const invalid = await page.request.post('/api/state', {data: {}, headers: {Authorization: 'Bearer ' + firstSession}});
    assert.equal(invalid.status(), 401);
    await click('모든 세션 종료');
    await button('모든 세션 종료 확정').click();
    await page.waitForURL('**/portfolio');
    assert.deepEqual(errors, []);
    console.log('PASS: 모바일 내부 이체·수취 확인증, 카드 제어·이의제기, 보안 센터');
  } finally {
    await browser?.close();
    await server.close();
  }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
