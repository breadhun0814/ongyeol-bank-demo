const assert = require('node:assert/strict');
const {readFile} = require('node:fs/promises');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {chromium} = require(process.env.BANK_PLAYWRIGHT || '@playwright/test');

async function main() {
  assert.ok(process.env.BANK_STT_REVIEW_DIR, '시험용 목록과 음성 폴더를 지정해 주세요.');
  const folder = path.resolve(process.env.BANK_STT_REVIEW_DIR);
  const manifestPath = path.join(folder, 'manifest.json');
  const manifest = JSON.parse(await readFile(manifestPath, 'utf8'));
  const first = manifest.cases[0];
  const browser = await chromium.launch({executablePath:process.env.BANK_CHROME,headless:true});
  try {
    const page = await browser.newPage({acceptDownloads:true,viewport:{width:390,height:844}});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(pathToFileURL(path.join(__dirname, '../docs/stt-review.html')).href);
    await page.locator('#manifest').setInputFiles(manifestPath);
    const count = manifest.cases.length;
    const progress = page.getByRole('status');
    await progress.getByText('검증된 음성 0 / '+count+' · 검토 표시 0 / '+count).waitFor();
    await page.locator('#audio').setInputFiles({
      name:first.pcm16,mimeType:'audio/wav',buffer:Buffer.from('mismatch')
    });
    await page.getByRole('alert').getByText('목록과 일치하는 PCM16 파일만 선택해 주세요.',{exact:false}).waitFor();
    await page.locator('#audio').setInputFiles(manifest.cases.map(item => path.join(folder,item.pcm16)));
    await progress.getByText('검증된 음성 '+count+' / '+count+' · 검토 표시 0 / '+count).waitFor();
    await page.waitForFunction(() => [...document.querySelectorAll('audio')].every(player => player.duration > 0));
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    const [download] = await Promise.all([
      page.waitForEvent('download'),
      page.getByRole('button',{name:'검토 JSON 내려받기'}).click()
    ]);
    const buffer = await readFile(await download.path());
    const review = JSON.parse(buffer);
    assert.ok(review.cases.every(item => item.text === '' && item.reviewedAt === null));
    const file = {name:'draft.json',mimeType:'application/json',buffer};
    await page.locator('#import').setInputFiles(file);
    await progress.getByText('검증된 음성 '+count+' / '+count+' · 검토 표시 0 / '+count).waitFor();
    assert.deepEqual(errors, []);
    console.log('PASS: 시험 음성 해시 검증, 실제 WAV 메타데이터, 기본 빈 원문, 검토 초안 왕복');
  } finally {
    await browser.close();
  }
}

main().catch(error => {console.error(error);process.exitCode=1;});
