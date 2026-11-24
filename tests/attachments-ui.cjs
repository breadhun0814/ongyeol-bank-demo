const assert=require('node:assert/strict');
const {readFileSync,mkdirSync}=require('node:fs');
const {chromium}=require(process.env.BANK_PLAYWRIGHT || '@playwright/test');
const {startTestServer}=require('../scripts/test-server.cjs');

async function main(){
  const server=await startTestServer();let browser;
  try{
    browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});
    const page=await browser.newPage({baseURL:server.url,viewport:{width:1440,height:1050},acceptDownloads:true});page.setDefaultTimeout(15000);
    const errors=[];page.on('pageerror',e=>errors.push(e.message));
    const click=async name=>{await page.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});};
    const content=Buffer.from('실제 개인정보가 없는 합성 문의 자료입니다.\n첨부 다운로드 검사'),filename='합성 증빙.txt';
    await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('고객 문의');
    await page.locator('form[data-form="new-ticket"] textarea').fill('첨부를 공유한 일반 문의');await page.locator('input[type="file"]').setInputFiles([{name:filename,mimeType:'text/plain',buffer:content}]);await click('문의와 선택 자료 접수');
    const download=async()=>{const pending=page.waitForEvent('download');await click('자료 내려받기 · '+filename);const file=await pending;assert.equal(file.suggestedFilename(),filename);assert.deepEqual(readFileSync(await file.path()),content);};
    await download();await page.locator('#role').selectOption('staff');await page.getByRole('heading',{name:'고객 문의 검토',exact:true}).waitFor();await download();
    await page.locator('#role').selectOption('admin');await page.getByRole('heading',{name:'시연 데이터 관리',exact:true}).waitFor();await page.locator('select[name="assignee"]').selectOption('staff-2');await click('문의 배정 저장');
    await page.locator('#role').selectOption('staff');await page.getByRole('heading',{name:'고객 문의 검토',exact:true}).waitFor();assert.equal(await page.getByRole('button',{name:'자료 내려받기 · '+filename,exact:true}).count(),0);
    await page.locator('#role').selectOption('staff-2');await page.getByRole('heading',{name:'고객 문의 검토',exact:true}).waitFor();await download();
    await page.getByLabel('고객 채팅에 보낼 답변',{exact:true}).fill('공유한 합성 자료를 확인했습니다.');await click('답변 확정');
    await page.locator('#role').selectOption('personal');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('고객 문의');await page.locator('#main').getByText('공유한 합성 자료를 확인했습니다.',{exact:true}).waitFor();
    mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/inquiry-attachments-desktop.png',fullPage:true});await click('채팅 닫기');
    await page.getByText('첨부 변경 · '+filename,{exact:true}).click();
    const edit=page.locator('form[data-form="attachment-replace"]');
    await edit.getByLabel('수정 파일').setInputFiles({name:'합성 수정본.txt',mimeType:'text/plain',buffer:Buffer.from('합성 수정 자료')});
    await edit.getByLabel('변경 사유').fill('합성 날짜 보완');
    await click('첨부 변경 저장');
    await page.getByRole('button',{name:'자료 내려받기 · 합성 수정본.txt',exact:true}).waitFor();
    await page.getByText('이전 첨부 1개',{exact:true}).click();
    await download();
    await click('AI 챗봇');
    const correction=page.locator('.bubble.correction').filter({hasText:'문의 첨부가 변경되어 담당자가 다시 검토합니다.'});
    await correction.getByText('이전 답변',{exact:true}).click();
    await correction.getByText('공유한 합성 자료를 확인했습니다.',{exact:true}).waitFor();
    await click('채팅 닫기');
    for(const width of [320,390,768,1440]){await page.setViewportSize({width,height:900});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'inquiry overflow '+width);}
    await page.setViewportSize({width:390,height:844});await page.screenshot({path:'test-results/inquiry-attachments-mobile.png',fullPage:true});
    await page.locator('#role').selectOption('personal-2');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('고객 문의');assert.equal(await page.getByRole('button',{name:'자료 내려받기 · '+filename,exact:true}).count(),0);
    assert.deepEqual(errors,[]);console.log('PASS: 일반 문의·합성 TXT 첨부·실제 다운로드 바이트·담당자 재배정·답변·다른 고객 분리, 320~1440px');
  }catch(error){const page=browser?.contexts()[0]?.pages()[0];if(page)console.log(await page.locator('body').innerText());throw error;}
  finally{await browser?.close();await server.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
