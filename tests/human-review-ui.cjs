const assert = require('node:assert/strict');
const {readFile} = require('node:fs/promises');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {chromium} = require(process.env.BANK_PLAYWRIGHT || '@playwright/test');

async function main() {
  const browser = await chromium.launch({executablePath:process.env.BANK_CHROME,headless:true});
  try {
    const page = await browser.newPage({acceptDownloads:true});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    const root = path.join(__dirname, '..');
    const source = path.join(root, 'evaluation/intent-review-candidates-2026-11-24.json');
    await page.goto(pathToFileURL(path.join(root, 'docs/human-review.html')).href);
    const progress = page.locator('#progress');
    await progress.getByText('검토 표시 0 / 14').waitFor();
    assert.equal(await page.locator('article details').count(), 14);

    const candidates = JSON.parse(await readFile(source, 'utf8'));
    candidates.cases[0].expected = {intent:'transfer'};
    await page.locator('#candidate-file').setInputFiles({
      name:'candidate-with-label.json', mimeType:'application/json',
      buffer:Buffer.from(JSON.stringify(candidates))
    });
    await page.getByRole('alert').getByText('후보의 문장과 상황 정보만 불러올 수 있습니다.').waitFor();
    await progress.getByText('검토 표시 0 / 14').waitFor();

    await page.locator('#candidate-file').setInputFiles(source);
    await progress.getByText('검토 표시 0 / 12').waitFor();
    assert.equal(await page.locator('article details').count(), 0);
    assert.equal(await page.getByLabel('사례 1 의도',{exact:true}).inputValue(), '');
    const [download] = await Promise.all([
      page.waitForEvent('download'),
      page.getByRole('button',{name:'검토 JSON 내려받기'}).click()
    ]);
    const buffer = await readFile(await download.path());
    const draft = JSON.parse(buffer);
    assert.equal(draft.completedCount, 0);
    assert.ok(draft.cases.every(row => row.humanLabel === null && row.reviewedAt === null));
    assert.match(draft.splitRestriction, /frozen test set/);

    await page.getByRole('button',{name:'기존 개발 문장 열기'}).click();
    await progress.getByText('검토 표시 0 / 14').waitFor();
    const draftFile = {name:'draft.json',mimeType:'application/json',buffer};
    await page.locator('#import').setInputFiles(draftFile);
    await page.getByRole('alert').getByText('이 자료와 일치하는 검토 JSON을 선택해 주세요.').waitFor();
    await page.locator('#candidate-file').setInputFiles(source);
    await progress.getByText('검토 표시 0 / 12').waitFor();
    await page.locator('#import').setInputFiles(draftFile);
    await page.locator('#save-status').getByText(/자동 저장했습니다/).waitFor();
    assert.deepEqual(errors, []);
    console.log('PASS: 오프라인 후보의 빈 정답·예측 미표시·자료별 초안 왕복');
  } finally {
    await browser.close();
  }
}

main().catch(error => {console.error(error);process.exitCode = 1;});
