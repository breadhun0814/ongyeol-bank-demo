const assert=require('node:assert/strict'),fs=require('node:fs'),{createHash}=require('node:crypto');
const {chromium}=require(process.env.BANK_PLAYWRIGHT || '@playwright/test'),{startTestServer}=require('../scripts/test-server.cjs');
async function main(){
 const server=await startTestServer();let browser,page;
 try{
  browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});page=await browser.newPage({baseURL:server.url,viewport:{width:1440,height:1000}});page.setDefaultTimeout(15000);
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  const token=(await(await page.request.post('/api/login',{data:{role:'personal',password:'demo-bank'}})).json()).token;
  async function post(name,data={}){const r=await page.request.post('/api/'+name,{data,headers:{Authorization:'Bearer '+token}});assert.equal(r.status(),200,await r.text());return r.json();}
  async function approve(name,data){const p=await post(name+'-preview',data);return post(name+'-confirm',{id:p.id});}
  async function click(name,scope=page){await scope.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});}
  async function checkTextScale(label){
    const prior=page.viewportSize();
    for(const width of [320,390,768,1440]){
      await page.setViewportSize({width,height:900});
      const geometry=await page.evaluate(()=>{
        const elements=[...document.querySelectorAll('#main *')].filter(el=>el.getClientRects().length);
        const original=elements.map(el=>[el,el.getAttribute('style'),parseFloat(getComputedStyle(el).fontSize)]);
        try{
          for(const [el,,size] of original)if(Number.isFinite(size))el.style.fontSize=(size*2)+'px';
          const controls=[...document.querySelectorAll('#main input,#main select,#main button,#main summary')].filter(el=>el.getClientRects().length);
          return {width:document.documentElement.scrollWidth,
            outside:controls.filter(el=>el.getBoundingClientRect().right>innerWidth+1).map(el=>el.textContent||el.name)};
        }finally{
          for(const [el,style] of original)if(style===null)el.removeAttribute('style');else el.setAttribute('style',style);
        }
      });
      assert(geometry.width<=width&&!geometry.outside.length,label+' '+width+'px: '+JSON.stringify(geometry));
    }
    await page.setViewportSize(prior);
  }
  const source=await approve('checking-open',{name:'요금 출금 통장'});await approve('own-move',{fromAccountId:'DEMO-CHECKING',toAccountId:source.id,amount:100000});
  await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('전체');await click('납부 기관 연결');
  const form=page.locator('form[data-form="everyday-bill-open"]');await form.locator('[name="billerId"]').selectOption('ELECTRIC');await form.locator('[name="customerNumber"]').fill('DEMO-1001');await form.locator('[name="alias"]').fill('우리 집 전기');await form.locator('[name="accountId"]').selectOption(source.id);await form.locator('[name="automatic"]').check();await form.locator('[name="monthlyLimit"]').fill('45000');await form.locator('[name="reason"]').fill('가상 요금 검토 <동의>');await click('기관 연결 미리보기',form);
  assert.equal((await post('bill-connections')).connections.length,0);await click('납부 기관 연결 확정');const connection=(await post('bill-connections')).connections[0];assert.equal(connection.automatic,true);
  const downloadPromise=page.waitForEvent('download');await click('내 연결로 CSV 예시 받기');const template=await downloadPromise;let raw=fs.readFileSync(await template.path());assert(raw.toString('utf8').includes('DEMO-1001'));
  raw=Buffer.from(raw.toString('utf8').replace('가상 기관의 합성 고지서','"원본 <script>테스트</script>\n두 번째 줄"'),'utf8');const hash=createHash('sha256').update(raw).digest('hex');
  const csv=page.locator('form[data-form="everyday-bill-csv"]');await csv.locator('[name="csv"]').setInputFiles({name:'합성-청구서.csv',mimeType:'text/csv',buffer:raw});await click('CSV 청구서 검토',csv);assert.equal((await post('bill-list')).bills.length,0);assert((await page.locator('.everyday-preview').innerText()).includes('자동 납부 예약'));await click('CSV 청구서 가져오기 확정');
  let bills=(await post('bill-list')).bills;assert.equal(bills.length,1);assert.equal(bills[0].status,'예약 중');assert.equal(bills[0].sourceId,hash);assert.equal((await post('checking-detail',{id:source.id})).account.balance,100000);
  fs.mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/bill-connections-desktop.png',fullPage:true});
  await click('납부');await click('청구서 원본 보기');await page.getByRole('heading',{name:'청구서 원본',exact:true}).waitFor();assert((await page.locator('.bill-source-content').innerText()).includes('<script>테스트</script>'));assert.equal(await page.locator('#main script').count(),0);
  const originalPromise=page.waitForEvent('download');await click('원본 파일 저장');const original=await originalPromise;assert.deepEqual(fs.readFileSync(await original.path()),raw);
  for(const width of [320,390,768,1440]){await page.setViewportSize({width,height:900});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'source overflow '+width);}
  await page.setViewportSize({width:1440,height:1000});await click('납부 기관 연결');const card=page.locator(`[data-connection-id="${connection.id}"]`);await card.getByText('출금·자동 납부 조건 변경',{exact:true}).click();const update=card.locator('form[data-form="everyday-bill-update"]');await update.locator('[name="automatic"]').uncheck();await update.locator('[name="reason"]').fill('자동 납부를 끄고 직접 확인');await click('기관 조건 변경 미리보기',update);assert.equal((await post('bill-list')).bills[0].status,'예약 중');assert((await page.locator('.everyday-preview').innerText()).includes('함께 취소할 미실행 자동 예약'));await click('납부 기관 조건 변경 확정');assert.equal((await post('bill-list')).bills[0].status,'미납');
  await click('납부');const pay=page.locator(`[data-bill-id="${bills[0].id}"] form[data-form="everyday-bill-pay"]`);assert.equal(await pay.locator('[name="accountId"]').inputValue(),source.id);await click('납부 내용 미리보기',pay);assert.equal((await post('checking-detail',{id:source.id})).account.balance,100000);await click('가상 납부 확정');assert.equal((await post('checking-detail',{id:source.id})).account.balance,55000);await click('가상 납부 확인증');assert((await page.locator('.receipt').innerText()).includes('CSV 2~3줄'));await page.screenshot({path:'test-results/bill-connected-receipt-desktop.png',fullPage:true});
  await click('납부 기관 연결');const again=page.locator('form[data-form="everyday-bill-csv"]');await again.locator('[name="csv"]').setInputFiles({name:'합성-청구서.csv',mimeType:'text/csv',buffer:raw});await click('CSV 청구서 검토',again);assert((await page.locator('.everyday-preview').innerText()).includes('0건 / 1건'));await click('CSV 청구서 가져오기 확정');assert.equal((await post('bill-list')).bills.length,1);assert.equal((await post('ledger-search',{kind:'bill'})).transactions.length,1);
  const alternate=Buffer.from(raw.toString('utf8').replace(/\r\n/g,'\n'),'utf8'),alternateHash=createHash('sha256').update(alternate).digest('hex');await again.locator('[name="csv"]').setInputFiles({name:'줄바꿈-다른원본.csv',mimeType:'text/csv',buffer:alternate});await click('CSV 청구서 검토',again);await click('CSV 청구서 가져오기 확정');assert.equal((await post('bill-connections')).sources.length,2);await click('이 원본 열기',page.locator(`[data-source-id="${alternateHash}"]`));assert((await page.locator('#main').innerText()).includes('기존 청구서 · 중복 보존'));const alternatePromise=page.waitForEvent('download');await click('원본 파일 저장');const alternateDownload=await alternatePromise;assert.deepEqual(fs.readFileSync(await alternateDownload.path()),alternate);await click('납부 기관 연결');
  for(const width of [320,390,768,1440]){await page.setViewportSize({width,height:900});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'bill connection overflow '+width);}
  await page.setViewportSize({width:390,height:844});await page.screenshot({path:'test-results/bill-connections-mobile.png',fullPage:true});assert.deepEqual(errors,[]);
  const registry=await post('bill-connections');
  const correctionConnection=await approve('bill-connection-open',{billerId:'ELECTRIC',customerNumber:'DEMO-2002',alias:'정정 시험 연결',
    accountId:source.id,automatic:true,monthlyLimit:45000,registryRevision:registry.registryRevision,reason:'가상 정정 검토'});
  const received=Buffer.from(raw.toString('utf8').replace('DEMO-1001','DEMO-2002'));
  await approve('bill-csv',{filename:'정정-전.csv',content:received.toString('base64')});
  const correctionBill=(await post('bill-list')).bills.find(bill=>bill.connectionId===correctionConnection.connection.id);
  assert.equal(correctionBill.status,'예약 중');
  await click('납부');
  const bill=page.locator(`[data-bill-id="${correctionBill.id}"]`);
  await bill.getByText('청구서 정정',{exact:true}).click();
  const edit=bill.locator('form[data-form="everyday-bill-correction"]');
  await checkTextScale('정정 입력');
  const correctionDownload=page.waitForEvent('download');
  await click('이 청구서의 정정 CSV 양식 받기',edit);
  const correctionTemplate=fs.readFileSync(await (await correctionDownload).path()).toString('utf8');
  assert.match(correctionTemplate,/DEMO-2002/);
  assert(!correctionTemplate.includes('두 번째 줄'));
  assert.match(correctionTemplate,/,45000,/);
  const corrected=Buffer.from(correctionTemplate.replace(',45000,',',46000,'));
  await edit.locator('[name="csv"]').setInputFiles({name:'정정-후.csv',mimeType:'text/csv',buffer:corrected});
  await edit.locator('[name="reason"]').fill('가상 고지 금액 정정');
  await click('청구서 정정 미리보기',edit);
  assert.match(await page.locator('.everyday-preview').innerText(),/45,000원 → 46,000원/);
  assert.match(await page.locator('.everyday-preview').innerText(),/취소할 예약일/);
  assert.match(await page.locator('.everyday-preview').innerText(),/미납·예약 합계 예상/);
  assert.match(await page.locator('.everyday-preview').innerText(),/45,000원 · 요금 출금 통장/);
  await checkTextScale('정정 미리보기');
  await approve('bill-import',{});
  const unpaid=(await post('bill-list')).unpaidTotal;
  await click('청구서 정정 확정');
  await page.getByText('정정 미리보기를 갱신했습니다',{exact:true}).waitFor();
  const formatWon=amount=>amount.toLocaleString('ko-KR')+'원';
  assert((await page.locator('.everyday-preview').innerText()).includes(`${formatWon(unpaid)} → ${formatWon(unpaid+1000)}`));
  assert.equal((await post('bill-list')).bills.find(item=>item.id===correctionBill.id).revision,correctionBill.revision);
  assert.equal((await page.evaluate(()=>document.activeElement.textContent)).trim(),'청구서 정정 내용 확인');
  await click('청구서 정정 확정');
  await bill.getByText('미납',{exact:true}).waitFor();
  assert.equal((await post('checking-detail',{id:source.id})).account.balance,55000);
  await bill.getByText('청구서 정정 이력',{exact:true}).click();
  await click('이전 청구서 원본 보기',bill);
  const previousDownload=page.waitForEvent('download');
  await click('원본 파일 저장');
  assert.deepEqual(fs.readFileSync(await (await previousDownload).path()),received);
  await click('납부 기관 연결');
  await again.locator('[name="csv"]').setInputFiles({name:'이전 원본 재제출.csv',mimeType:'text/csv',buffer:received});
  await click('CSV 청구서 검토',again);
  assert.match(await page.locator('.everyday-preview').innerText(),/이미 보존한 원본/);
  await click('CSV 청구서 가져오기 확정');
  const current=(await post('bill-list')).bills.find(item=>item.id===correctionBill.id);
  assert.equal(current.amount,46000);
  assert.equal(current.status,'미납');
  assert.match(current.memo,/두 번째 줄/);
  const priorMonth=new Date(correctionBill.billingMonth+'-01T12:00:00Z');
  priorMonth.setUTCMonth(priorMonth.getUTCMonth()-1);
  const month=priorMonth.toISOString().slice(0,7);
  const older=Buffer.from('billerId,customerNumber,billingMonth,amount,dueDate\nELECTRIC,DEMO-1001,'+month+',12000,'+month+'-25\n');
  await approve('bill-csv',{filename:'지난달.csv',content:older.toString('base64')});
  await click('납부');
  const filters=page.locator('form[data-form="everyday-bill-filters"]');
  await filters.getByLabel('청구월 필터').selectOption(month);
  await filters.getByLabel('납부 상태 필터').selectOption('납부 완료');
  await click('청구서 필터 적용',filters);
  await page.getByRole('heading',{name:'조건에 맞는 청구서가 없습니다'}).waitFor();
  await filters.getByLabel('납부 상태 필터').selectOption('미납');
  await click('청구서 필터 적용',filters);
  await page.getByText('청구서 1 / 6건',{exact:true}).waitFor();
  assert.equal(await page.locator('[data-bill-id]').count(),1);
  assert((await page.getByText('전체 미납·예약 금액 합계',{exact:true}).locator('..').innerText()).includes(formatWon((await post('bill-list')).unpaidTotal)));
  await click('AI 챗봇');
  await page.getByLabel('메시지',{exact:true}).fill('정정 시험 연결 청구서 정정 이력 보여 줘');
  await click('보내기');
  const reply=page.locator('#chat .bubble').filter({hasText:'직전 금액 45,000원'});
  await reply.getByText(/현재 금액 46,000원/).waitFor();
  await click('직전 청구서 원본 열기',reply);
  await page.getByRole('heading',{name:'청구서 원본',exact:true}).waitFor();
  assert.match(await page.locator('#main').innerText(),/정정-전\.csv/);
  await click('연결된 청구서 열기');
  await bill.getByRole('heading',{name:'정정 시험 연결',exact:true}).waitFor();
  assert.equal(await page.locator('[data-bill-id]').count(),1);
  assert.equal(await bill.locator('h2').evaluate(el=>document.activeElement===el),true);
  await click('기존 필터 결과 보기');
  await page.getByText('청구서 1 / 6건',{exact:true}).waitFor();
  assert.equal(await filters.getByLabel('청구월 필터').inputValue(),month);
  assert.equal(await bill.count(),0);
  await filters.getByLabel('청구월 필터').selectOption('');
  await click('청구서 필터 적용',filters);
  await click('납부 내용 미리보기',bill);
  await click('가상 납부 확정');
  await page.getByRole('heading',{name:'가상 납부 처리 완료'}).waitFor();
  await filters.getByLabel('납부 상태 필터').selectOption('');
  await click('청구서 필터 적용',filters);
  await click('가상 납부 확인증',bill);
  const correctedReceipt=page.locator('.receipt');
  await correctedReceipt.getByText('정정 반영',{exact:true}).waitFor();
  await checkTextScale('정정 반영 납부 확인증');
  assert.match(await correctedReceipt.innerText(),/46,000원/);
  assert.match(await correctedReceipt.innerText(),/45,000원/);
  const hashes=[received,corrected].map(bytes=>createHash('sha256').update(bytes).digest('hex'));
  await page.emulateMedia({media:'print'});
  const printText=await correctedReceipt.innerText();
  for(const hash of hashes)assert(printText.includes(hash));
  const pdf=await page.pdf({format:'A4',path:'test-results/corrected-bill-receipt.pdf'});
  assert.equal(pdf.subarray(0,5).toString(),'%PDF-');
  assert(pdf.length>10000);
  await page.emulateMedia({media:'screen'});
  const olderBill=(await post('bill-list')).bills.find(item=>item.billingMonth===month);
  await click('납부');
  const earlier=page.locator(`[data-bill-id="${olderBill.id}"]`);
  await earlier.locator('summary').getByText('청구서 정정',{exact:true}).click();
  const earlierEdit=earlier.locator('form[data-form="everyday-bill-correction"]');
  const earlierBytes=amount=>Buffer.from(older.toString().replace(',12000,',`,${amount},`));
  await earlierEdit.locator('[name="csv"]').setInputFiles({name:'이전달-정정.csv',mimeType:'text/csv',buffer:earlierBytes(13000)});
  await earlierEdit.locator('[name="reason"]').fill('동시 정정 확인');
  await click('청구서 정정 미리보기',earlierEdit);
  await approve('bill-correction',{id:olderBill.id,revision:olderBill.revision,filename:'먼저-정정.csv',
    content:earlierBytes(14000).toString('base64'),reason:'다른 탭에서 먼저 정정'});
  await click('청구서 정정 확정');
  await page.getByText('최신 청구서를 확인해 주세요',{exact:true}).waitFor();
  assert.equal(await page.locator('.everyday-preview').count(),0);
  assert.match(await earlier.innerText(),/14,000원/);
  assert.equal((await post('bill-list')).bills.find(item=>item.id===olderBill.id).revision,olderBill.revision+1);
  await earlier.locator('summary').getByText('청구서 정정',{exact:true}).click();
  await earlierEdit.locator('[name="csv"]').setInputFiles({name:'응답-유실.csv',mimeType:'text/csv',buffer:earlierBytes(15000)});
  await earlierEdit.locator('[name="reason"]').fill('정정 응답 유실 후 재시도');
  await click('청구서 정정 미리보기',earlierEdit);
  let correctionKey;
  await page.route('**/api/bill-correction-confirm',async route=>{
    correctionKey=await route.request().headerValue('idempotency-key');
    const upstream=await route.fetch({maxRetries:0});
    assert.equal(upstream.status(),200);
    await route.abort();
  },{times:1});
  await page.getByRole('button',{name:'청구서 정정 확정',exact:true}).click();
  await page.locator('#notice').getByText(/서버에 연결하지 못했습니다/).waitFor();
  const applied=(await post('bill-list')).bills.find(item=>item.id===olderBill.id);
  assert.equal(applied.amount,15000);
  assert.equal(applied.revision,olderBill.revision+2);
  const retry=page.waitForRequest(request=>request.url().endsWith('/api/bill-correction-confirm'));
  await click('다시 시도',page.locator('#notice'));
  assert(correctionKey);
  assert.equal(await (await retry).headerValue('idempotency-key'),correctionKey);
  await page.getByText('청구서 정정 처리 완료',{exact:true}).waitFor();
  assert.deepEqual((await post('bill-list')).bills.find(item=>item.id===olderBill.id),applied);
  assert.deepEqual(errors,[]);
  console.log('PASS: 기관 연결·CSV 가져오기·자동 예약 철회·수동 재승인·320~1440px·청구서 정정·원본 재제출·확인증 PDF');
 }catch(error){if(page){console.error(await page.locator('body').innerText().catch(()=>''));await page.screenshot({path:'test-results/bill-connections-ui-failure.png',fullPage:true}).catch(()=>{});}throw error;}
 finally{await browser?.close();await server.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
