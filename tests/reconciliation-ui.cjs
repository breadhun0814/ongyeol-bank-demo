const assert=require('node:assert/strict');
const {chromium}=require(process.env.BANK_PLAYWRIGHT || '@playwright/test');
const {mkdirSync}=require('node:fs');
const {startTestServer}=require('../scripts/test-server.cjs');

async function main(){
  const server=await startTestServer();let browser;
  try{
    browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});
    const page=await browser.newPage({baseURL:server.url,viewport:{width:1440,height:1000}});page.setDefaultTimeout(15000);
    const errors=[];page.on('pageerror',e=>errors.push(e.message));
    const click=async name=>{await page.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});};
    const response=await page.request.post('/api/login',{data:{role:'business',password:'demo-bank'}});const token=(await response.json()).token;
    async function state(){const r=await page.request.post('/api/state',{data:{},headers:{Authorization:'Bearer '+token}});assert.equal(r.status(),200);return r.json();}
    await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();
    await page.locator('#role').selectOption('business');await page.getByRole('heading',{name:'기업 입금 대조',exact:true}).waitFor();
    await page.locator('form[data-form="rule"] [name="amountMode"]').selectOption('partial');
    await click('합성 사례로 규칙 시험');await page.getByText('합성 사례 6건의 판정',{exact:true}).click();
    await page.getByText('후보 · 조건 변경으로 달라짐',{exact:true}).waitFor();
    await click('이 규칙 승인');
    assert.equal((await state()).ruleDetails.amountMode,'partial');
    for(const id of ['D-101','D-102']){
      await page.locator(`form[data-form="match"] input[value="${id}"]`).check();
      await click('선택 입금 미리보기');await click('담당자 정산 확정');
    }
    assert.equal((await state()).invoices[0].paid,750000);
    await page.getByRole('button',{name:'정산 보고서 보기',exact:true}).nth(1).click();
    await page.getByLabel('이 확정을 정정할 사유').fill('합성 계약서 재검토로 첫 부분 입금 정정');
    await click('정산 정정 미리보기');
    assert.equal((await state()).invoices[0].paid,750000);
    await click('정산 정정 확정');await page.getByRole('heading',{name:'가상 정산 정정 보고서',exact:true}).waitFor();
    let s=await state();assert.equal(s.invoices[0].paid,450000);assert.equal(s.corrections[0].amount,300000);
    mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/reconciliation-correction-desktop.png',fullPage:true});
    await click('원본 보고서');await page.getByText('정정된 확정 기록',{exact:true}).waitFor();
    const closeChat=page.getByRole('button',{name:'채팅 닫기',exact:true});
    if(await closeChat.isVisible())await click('채팅 닫기');
    await closeChat.waitFor({state:'hidden'});
    for(const width of [320,390,768,1440]){await page.setViewportSize({width,height:900});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'report overflow '+width);}
    await page.setViewportSize({width:390,height:844});await page.screenshot({path:'test-results/reconciliation-correction-mobile.png',fullPage:true});
    await click('정산 목록');await click('규칙 사용 중지 미리보기');await click('규칙 사용 중지 확정');
    s=await state();assert.equal(s.rule,false);assert.equal(s.ruleHistory.length,2);assert.equal(s.corrections.length,1);
    assert.equal(s.deposits.find(d=>d.id==='D-101').matched,undefined);assert.equal(s.deposits.find(d=>d.id==='D-102').matched,'INV-204');
    await page.locator('form[data-form="match"] input[value="D-101"]').check();
    await page.getByLabel('D-101 배분 금액 (선택)').fill('200000');
    await click('선택 입금 미리보기');
    await page.getByText('100,000원 이월',{exact:true}).waitFor();
    assert.equal((await state()).deposits.find(d=>d.id==='D-101').available,300000);
    await click('담당자 정산 확정');
    assert.equal((await state()).deposits.find(d=>d.id==='D-101').available,100000);
    await page.getByRole('button',{name:'정산 보고서 보기',exact:true}).first().click();
    await page.getByRole('heading',{name:'확정 당시 이월 잔액'}).waitFor();
    await click('정산 목록');
    await page.locator('form[data-form="match"] input[value="D-101"]').check();
    await click('선택 입금 미리보기');
    await click('담당자 정산 확정');
    assert.equal((await state()).deposits.find(d=>d.id==='D-101').available,0);
    assert.equal((await state()).invoices[0].paid,750000);
    async function api(operation,data){
      const response=await page.request.post('/api/'+operation,{data,headers:{Authorization:'Bearer '+token}});
      assert.equal(response.status(),200,await response.text());
      return response.json();
    }
    for(const invoiceId of ['INV-205','INV-206']){
      const p=await api('invoice-preview',{invoiceId,customer:'합성 거래처',amount:1000,due:'2026-12-31'});
      await api('invoice-confirm',{id:p.id});
    }
    const p=await api('deposit-preview',{payer:'합성 입금자',amount:2100,invoice:'INV-205',receivedDate:(await state()).businessDate});
    const deposit=await api('deposit-confirm',{id:p.id});
    await page.reload();
    await page.locator('#role').selectOption('business');
    await page.getByRole('heading',{name:'기업 입금 대조',exact:true}).waitFor();
    await click('AI 챗봇');
    await page.getByLabel('메시지',{exact:true}).fill('일괄 정산 '+deposit.id+' INV-205=1000 INV-206=1000 / 합성 계약서 대조');
    await click('보내기');
    await page.getByRole('heading',{name:'채팅 일괄 정산 미리보기',exact:true}).waitFor();
    assert.equal((await state()).deposits.find(d=>d.id===deposit.id).available,2100);
    await click('미리보기 닫기');
    await click('채팅 닫기');
    await page.getByText('입금 한 건을 여러 청구서에 배분',{exact:true}).click();
    await page.getByLabel('일괄 배분할 입금').selectOption(deposit.id);
    for(const invoiceId of ['INV-205','INV-206'])await page.getByLabel(invoiceId+' 배분액 (원)').fill('1000');
    await page.getByLabel('일괄 수동 대조 사유 (번호 누락·불일치 시)').fill('합성 계약서 두 건과 대조');
    await click('일괄 정산 미리보기');
    assert.equal((await state()).deposits.find(d=>d.id===deposit.id).available,2100);
    await click('일괄 정산 확정');
    await page.getByText('청구서 일괄 정산을 완료했습니다',{exact:true}).waitFor();
    const afterBatch=await state();
    assert.equal(afterBatch.deposits.find(d=>d.id===deposit.id).available,100);
    assert.equal(afterBatch.settlements.filter(row=>row.batchId).length,2);
    const addedInvoice=await api('invoice-preview',{invoiceId:'INV-207',customer:'이월 거래처',amount:1000,due:'2026-12-31'});
    await api('invoice-confirm',{id:addedInvoice.id});
    const addedDeposit=await api('deposit-preview',{payer:'이월 거래처',amount:1100,invoice:'INV-207',receivedDate:afterBatch.businessDate});
    const excess=await api('deposit-confirm',{id:addedDeposit.id});
    await page.reload();
    await page.locator('#role').selectOption('business');
    await page.getByRole('heading',{name:'기업 입금 대조',exact:true}).waitFor();
    await page.locator('form[data-form="rule"] [name="amountMode"]').selectOption('payer-carryover');
    await click('합성 사례로 규칙 시험');await click('이 규칙 승인');
    await page.getByRole('heading',{name:'초과금 이월 후보',exact:true}).waitFor();
    await click('추천 정산 미리보기');
    await page.getByText('100원 이월',{exact:true}).waitFor();
    const impact=page.locator('section').filter({has:page.getByRole('heading',{name:'정산 영향',exact:true})});
    const basis=impact.getByText('정산 근거 문서 보기',{exact:true});
    await basis.click();
    await impact.getByText(/BIZ-PAYER-MATCH-v1/).waitFor();
    assert.equal((await state()).deposits.find(d=>d.id===excess.id).available,1100);
    await click('담당자 정산 확정');
    assert.equal((await state()).deposits.find(d=>d.id===excess.id).available,100);
    assert.deepEqual(errors,[]);console.log('PASS: 규칙, 정산 정정, 배분 액수 입력·이월·재배분·보고서, 320~1440px');
  }catch(error){const page=browser?.contexts()[0]?.pages()[0];if(page)console.log(await page.locator('body').innerText());throw error;}
  finally{await browser?.close();await server.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
