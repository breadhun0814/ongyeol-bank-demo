const assert = require('node:assert/strict');
const {spawnSync} = require('node:child_process');
const {mkdtempSync, rmSync} = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {chromium} = require(process.env.BANK_PLAYWRIGHT || '@playwright/test');
const {startTestServer} = require('../scripts/test-server.cjs');

const root = path.join(__dirname, '..');
const seed = `
import sys
from backend.db import make_engine, transaction
from backend.domain import stamp
from backend.models import Ticket

at = stamp()
with transaction(make_engine(sys.argv[1])) as session:
    for suffix, reviewed in (("1", True), ("2", False)):
        session.add(Ticket(id="b58206df-3e7e-4cb8-99e1-d29a225407e" + suffix,
            owner="customer-1", assignee="staff-1", body={
            "subject": "Synthetic voice " + suffix, "status": "접수", "at": at,
            "voiceShare": {"filename": "synthetic.wav", "reviewedAt": at if reviewed else None,
                "recordedAt": None, "sharedAt": at, "includeOriginal": False,
                "segments": [{"start": 1.0, "end": 2.0, "text": "Synthetic voice excerpt " + suffix, "edited": True}]}}))
`;

async function main() {
  assert.ok(!process.env.BANK_URL, '검사 전용 임시 DB가 필요합니다.');
  const directory = mkdtempSync(path.join(os.tmpdir(), 'ongyeol-voice-evidence-'));
  const database = path.join(directory, 'test.sqlite');
  let server, browser;
  try {
    server = await startTestServer({database});
    const python = process.env.BANK_PYTHON || path.join(root, '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
    const prepared = spawnSync(python, ['-c', seed, database], {cwd:root,encoding:'utf8',windowsHide:true});
    assert.equal(prepared.status, 0, prepared.stderr);
    browser = await chromium.launch({executablePath:process.env.BANK_CHROME,headless:true});
    const page = await browser.newPage({baseURL:server.url,viewport:{width:390,height:844}});
    await page.route(server.url+'/', route => route.fulfill({path:path.join(root,'index.html'),contentType:'text/html; charset=utf-8'}));
    await page.goto('/');
    await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();
    await page.locator('#role').selectOption('staff');
    await page.getByRole('heading',{name:'고객 문의 검토',exact:true}).waitFor();
    const proof = page.getByRole('button',{name:'채팅에서 전사 근거 보기',exact:true});
    assert.equal(await proof.count(), 1);
    await proof.click();
    const chat = page.locator('#chat');
    await chat.locator('.bubble > p').filter({hasText:'1.00~2.00초 · Synthetic voice excerpt 1'}).waitFor();
    assert.equal(await chat.getByText('Synthetic voice excerpt 2',{exact:false}).count(), 0);
    console.log('PASS: 합성 사례, 검토한 공유 구간만 직원 채팅에 표시');
  } finally {
    await browser?.close();
    await server?.close();
    assert.equal(path.dirname(path.resolve(directory)),path.resolve(os.tmpdir()));
    assert.ok(path.basename(directory).startsWith('ongyeol-voice-evidence-'));
    rmSync(directory,{recursive:true,force:true,maxRetries:10,retryDelay:100});
  }
}

main().catch(error => {console.error(error);process.exitCode=1;});
