const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { chromium } = require(process.env.BANK_PLAYWRIGHT || '@playwright/test');
const { startTestServer } = require('../scripts/test-server.cjs');

async function main() {
  const server = await startTestServer();
  let browser;
  try {
    browser = await chromium.launch({ headless: true, executablePath: process.env.BANK_CHROME });
    const page = await browser.newPage({ baseURL: server.url, viewport: { width: 1440, height: 900 }, acceptDownloads: true });
    const button = name => page.getByRole('button', { name, exact: true });
    const text = value => page.getByText(value, { exact: true });
    const switchRole = async (role, heading) => {
      await page.locator('#role').selectOption(role);
      await page.getByRole('heading', { name: heading, exact: true }).waitFor();
    };

    await page.goto('/');
    await page.getByRole('heading', { name: '나의 금융', exact: true }).waitFor();
    await button('고객 문의').click();
    await page.locator('form[data-form="new-ticket"] textarea').fill('가상 문의의 자료 보완');
    await button('문의와 선택 자료 접수').click();
    await text('가상 문의의 자료 보완').first().waitFor();

    await switchRole('staff', '고객 문의 검토');
    await text('자료 보완 요청').click();
    await page.getByLabel('필요한 자료').fill('합성 영수증에서 날짜가 보이는 자료가 필요합니다.');
    await button('고객에게 자료 요청').click();
    await text('보완 대기').waitFor();

    await switchRole('personal', '나의 금융');
    await button('고객 문의에서 제출').click();
    const content = Buffer.from('합성 영수증 날짜: 2026-11-24');
    const filename = '가상 영수증 날짜.txt';
    await page.getByLabel('보완 자료 파일').setInputFiles({ name: filename, mimeType: 'text/plain', buffer: content });
    await button('보완 자료 제출').click();
    await page.locator('#main strong').filter({ hasText: /^보완 자료 제출$/ }).waitFor();
    await switchRole('staff', '고객 문의 검토');
    const downloadPromise = page.waitForEvent('download');
    await button('자료 내려받기 · '+filename).click();
    const download = await downloadPromise;
    assert.equal(download.suggestedFilename(), filename);
    assert.deepEqual(readFileSync(await download.path()), content);
    await page.getByLabel('고객 채팅에 보낼 답변').fill('합성 자료의 날짜를 확인했습니다.');
    await button('답변 확정').click();
    await text('합성 자료의 날짜를 확인했습니다.').waitFor();
    await switchRole('personal', '나의 금융');
    await page.locator('#chat').getByText('합성 자료의 날짜를 확인했습니다.', { exact: true }).waitFor();
    console.log('PASS: 자료 보완 요청, 고객 채팅 이동, 첨부 제출·다운로드, 같은 문의 최종 답변');
  } finally {
    await browser?.close();
    await server.close();
  }
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
