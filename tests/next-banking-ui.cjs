const assert = require('node:assert/strict');
const {chromium} = require(process.env.BANK_PLAYWRIGHT || '@playwright/test');
const {startTestServer} = require('../scripts/test-server.cjs');

async function main() {
  process.env.BANK_TEST_AI_MODE = 'local';
  const server = await startTestServer();
  let browser;
  try {
    browser = await chromium.launch({executablePath: process.env.BANK_CHROME, headless: true});
    const page = await browser.newPage({baseURL: server.url, viewport: {width: 390, height: 844}});
    page.setDefaultTimeout(45000);
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    async function api(name, data, token) {
      const response = await page.request.post('/api/'+name, {data, headers:token?{Authorization:'Bearer '+token}:{}});
      assert.equal(response.status(), 200, await response.text());
      return response.json();
    }
    async function click(name, scope=page) {
      await scope.getByRole('button',{name,exact:true}).click();
      await page.locator('#notice').waitFor({state:'hidden'});
    }
    async function ask(text) {
      if(!await page.getByLabel('메시지',{exact:true}).isVisible()) await click('AI 챗봇');
      assert.equal(await page.getByLabel('응답 방식',{exact:true}).inputValue(),'local');
      await page.getByLabel('메시지',{exact:true}).fill(text);
      await click('보내기');
    }
    async function approve(name) { await click('AI '+name+' 확정'); }
    const sender=(await api('login',{role:'personal',password:'demo-bank'})).token;
    const peer=(await api('login',{role:'personal',username:'personal-2',password:'demo-bank'})).token;
    const account=await api('account-overview',{},peer);
    await page.goto('/');
    await page.getByRole('heading',{name:'나의 금융'}).waitFor();
    await click('카드');
    await page.getByLabel('추가 카드 이름',{exact:true}).fill('교통카드');
    await page.getByLabel('추가 카드 1회 한도',{exact:true}).fill('1000');
    await click('추가 카드 발급 미리보기');
    await click('추가 카드 발급 확정');
    let cards=(await api('state',{},sender)).card.extraCards;
    assert.equal(cards.length,1);
    await ask('“교통카드”만 잠가줘');
    await approve('추가 카드 설정');
    assert.equal((await api('state',{},sender)).card.extraCards[0].locked,true);
    await click('채팅 닫기');

    await click('이체');
    await click('1회 예약');
    const first=new Date(account.clockDate+'T12:00:00Z');first.setUTCDate(first.getUTCDate()+1);
    await page.getByLabel('예약 수취 계좌번호').fill(account.demoAccountNumber);
    await page.getByLabel('회차별 금액',{exact:true}).fill('200');
    await page.locator('form[data-form="everyday-internal-schedule"] [name="firstDate"]').fill(first.toISOString().slice(0,10));
    await click('내부 예약 미리보기');
    await click('내부 예약 이체 확정');
    assert.equal((await api('state',{},sender)).schedules.filter(row=>row.internal).length,1);
    await ask(account.demoAccountNumber+'로 300원 '+first.toISOString().slice(0,10)+'부터 매달 2회 예약해줘');
    await approve('내부 예약 이체');
    assert.equal((await api('state',{},sender)).schedules.filter(row=>row.internal).length,3);
    await click('채팅 닫기');

    let review=await api('card-payment-preview',{merchant:'합성 상점',category:'other',amount:400},sender);
    const charge=await api('card-payment-confirm',{id:review.id},sender);
    review=await api('card-dispute-preview',{id:charge.id,reason:'가상 결제 검토'},sender);
    const dispute=await api('card-dispute-confirm',{id:review.id},sender);
    const staff=(await api('login',{role:'staff',password:'demo-bank'})).token;
    await api('reply',{id:dispute.id,reply:'가상 검토 완료',disputeOutcome:'결제 이상 의심'},staff);
    await page.locator('#role').selectOption('staff');
    await page.getByRole('heading',{name:'고객 문의 검토'}).waitFor();
    await click('이의제기 환급 미리보기');
    await click('이의제기 환급 확정');
    await page.locator('#role').selectOption('personal');
    await page.getByRole('heading',{name:'나의 금융'}).waitFor();
    await ask('이의제기 환급됐어');
    await page.locator('#chat .bubble').last().getByText('이의제기 환급 400원',{exact:true}).waitFor();
    await click('채팅 닫기');

    await click('전체');
    await click('설정');
    await click('보호 켜기 미리보기');
    await click('수취인 보호 설정 확정');
    await ask(account.demoAccountNumber+' 수취인 확인');
    await approve('수취인 확인');
    assert.equal((await api('state',{},peer)).balance,account.balance);
    assert.deepEqual(errors,[]);
    console.log('PASS: 추가 카드·내부 예약·이의제기 환급·수취인 보호, 모바일 및 로컬 AI');
  } finally {
    await browser?.close();
    await server.close();
  }
}
main().catch(error=>{console.error(error);process.exitCode=1;});
