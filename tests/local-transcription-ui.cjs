const assert=require('node:assert/strict');
const {chromium,expect}=require(process.env.BANK_PLAYWRIGHT || '@playwright/test');
const {startTestServer}=require('../scripts/test-server.cjs');

async function main(){
  assert(process.env.BANK_STT_FIXTURE && process.env.BANK_STT_PYTHON && process.env.BANK_STT_MODEL_DIR,
    'Set BANK_STT_FIXTURE, BANK_STT_PYTHON and BANK_STT_MODEL_DIR to local paths');
  const server=await startTestServer();
  let browser;
  try{
    browser=await chromium.launch({executablePath:process.env.BANK_CHROME});
    const page=await browser.newPage({baseURL:server.url,viewport:{width:390,height:844}});
    const button=name=>page.getByRole('button',{name,exact:true});
    await page.goto('/');
    await button('전체').click();
    await button('로컬 음성 전사').click();
    await page.getByLabel('음성 파일',{exact:true}).setInputFiles(process.env.BANK_STT_FIXTURE);
    await button('로컬 전사 요청').click();
    await button('음성 기록 열기').click();
    await page.getByText('녹음 시각',{exact:true}).waitFor();
    const seeks=page.getByRole('button',{name:/초 이동$/});
    const seek=seeks.first();
    await expect.poll(async()=>{
      if(await seek.isVisible())return '완료';
      if(await button('전사 다시 시도').isVisible())return '실패';
      await button('전사 상태 새로고침').click();
      await page.locator('#notice').waitFor({state:'hidden'});
      return await seek.isVisible()||await button('전사 다시 시도').isVisible()?'응답 확인':'대기';
    },{timeout:100000,intervals:[500,1000,2000]}).not.toBe('대기');
    assert.equal(await button('전사 다시 시도').isVisible(),false,await page.locator('main').innerText());
    await seek.waitFor();
    const player=page.locator('#stt-player');
    await player.evaluate(audio=>audio.readyState?null:new Promise(resolve=>audio.addEventListener('loadedmetadata',resolve,{once:true})));
    const start=Number((await seek.textContent()).split('–')[0]);
    assert(start>0);
    await seek.click();
    assert(Math.abs(await player.evaluate(audio=>audio.currentTime)-start)<.1);
    if(await seeks.count()>1){
      const last=seeks.last();
      const endStart=Number((await last.textContent()).split('–')[0]);
      assert(endStart>=start);
      await last.click();
      assert(Math.abs(await player.evaluate(audio=>audio.currentTime)-endStart)<.1);
    }
    assert.match(await page.locator('main').innerText(),/faster-whisper · CPU int8/);
    await page.getByText('선택한 전사 구간을 문의에 공유',{exact:true}).click();
    await page.getByLabel('음성 문의 내용').fill('공개 음성 공유 시연');
    await page.getByLabel('구간 1 공유',{exact:true}).check();
    await page.getByLabel('구간 1 공유 문구',{exact:true}).fill('공유 경로 확인용 편집 문구');
    await page.getByLabel('전체 원본 음성도 담당 직원과 관리자에게 공유').check();
    await button('선택한 음성 자료로 문의 접수').click();
    await page.getByRole('heading',{name:'고객 문의',exact:true}).waitFor();
    await page.locator('#role').selectOption('staff');
    await page.getByRole('heading',{name:'고객 문의 검토',exact:true}).waitFor();
    await page.getByText('공유 경로 확인용 편집 문구',{exact:false}).waitFor();
    assert.equal(await button('채팅에서 전사 근거 보기').count(),0);
    await button('공유 원본 음성 열기').click();
    await page.locator('#ticket-voice-player').waitFor();
    await page.getByRole('button',{name:/초 이동$/}).first().click();
    assert(Math.abs(await page.locator('#ticket-voice-player').evaluate(audio=>audio.currentTime)-start)<.1);
    console.log('PASS: local Korean WAV transcription, explicit ticket sharing, staff playback and segment seek');
  } finally {
    await browser?.close();
    await server.close();
  }
}
main().catch(error=>{console.error(error);process.exitCode=1;});
