/* Synthetic form/CLI interoperability QA. Never supplies labels for the real 12 candidates. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const os=require('node:os');
const {pathToFileURL}=require('node:url');
const {spawnSync}=require('node:child_process');
const {chromium}=require(process.env.BANK_PLAYWRIGHT||'@playwright/test');
const root=path.resolve(__dirname,'..');

async function main(){
 const directory=fs.mkdtempSync(path.join(os.tmpdir(),'ongyeol-intent-review-'));
 let browser;
 try{
  browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});
  const page=await browser.newPage({viewport:{width:1440,height:1000},acceptDownloads:true});
  const errors=[],requests=[];
  page.on('pageerror',error=>errors.push(error.message));
  page.on('request',request=>{if(/^https?:/.test(request.url()))requests.push(request.url());});
  await page.goto(pathToFileURL(path.join(root,'docs/human-review.html')).href);
  const input=page.getByLabel('새 검토 후보 불러오기',{exact:true});
  await input.setInputFiles(path.join(root,'evaluation/intent-review-candidates-2026-11-24.json'));
  await page.waitForFunction(()=>document.querySelectorAll('article').length===12);
  assert.equal(await page.locator('article details').count(),0);
  async function download(){const pending=page.waitForEvent('download');await page.getByRole('button',{name:'검토 JSON 내려받기',exact:true}).click();return JSON.parse(fs.readFileSync(await (await pending).path(),'utf8'));}
  const empty=await download();assert.equal(empty.completedCount,0);assert(empty.cases.every(row=>row.humanLabel===null));
  fs.mkdirSync(path.join(root,'test-results'),{recursive:true});
  await page.screenshot({path:path.join(root,'test-results/intent-review-candidates-desktop.png'),fullPage:false});
  for(const width of [320,390,768,1440]){
   await page.setViewportSize({width,height:900});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'review width '+width);
  }
  const candidateFile=path.join(directory,'synthetic-candidates.json');
  fs.writeFileSync(candidateFile,JSON.stringify({schema:'ongyeol-intent-review-candidates-v1',split:'unreviewed-test-candidates',cases:[
   {family:'browser-qa-clarification',role:'personal',text:'브라우저 자동화만을 위한 합성 사례입니다. 무엇인지 다시 물어요.'},
   {family:'browser-qa-change-amount',role:'personal',text:'이 자동화 예시의 금액을 백 원으로 고쳐 주세요.',priorIntent:{intent:'transfer',recipient:'합성 검사',amount:200}}
  ]}));
  await input.setInputFiles(candidateFile);await page.waitForFunction(()=>document.querySelectorAll('article').length===2);
  await page.getByLabel('검토자 이름',{exact:true}).fill('자동화 fixture · 실제 사람 검토 아님');
  await page.getByLabel('사례 1 의도',{exact:true}).selectOption('clarify');await page.getByLabel('사례 1 검토 표시',{exact:true}).check();
  await page.getByLabel('사례 2 의도',{exact:true}).selectOption('transfer');await page.getByLabel('사례 2 받는 분',{exact:true}).fill('합성 검사');
  await page.getByLabel('사례 2 금액 (원)',{exact:true}).fill('100');await page.getByLabel('사례 2 검토 표시',{exact:true}).check();
  const reviewed=await download();assert.equal(reviewed.completedCount,2);
  reviewed.cases[1].priorIntent={amount:200,recipient:'합성 검사',intent:'transfer'};
  await page.getByLabel('사례 2 금액 (원)',{exact:true}).fill('101');
  await page.getByLabel('저장한 검토 불러오기',{exact:true}).setInputFiles({name:'same-context-reordered.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(reviewed))});
  await page.waitForFunction(()=>document.querySelector('[aria-label="사례 2 금액 (원)"]').value==='100');
  const restored=await download();assert.equal(restored.completedCount,2);
  const reviewFile=path.join(directory,'synthetic-review.json');fs.writeFileSync(reviewFile,JSON.stringify(restored));
  const python=process.env.BANK_PYTHON||path.join(root,'.venv/Scripts/python.exe');
  const checked=spawnSync(python,['scripts/evaluate-intent-lora.py','--candidates',candidateFile,'--review',reviewFile,'--check-only'],{cwd:root,encoding:'utf8',windowsHide:true,env:{...process.env,PYTHONIOENCODING:'utf-8'}});
  assert.equal(checked.status,0,checked.stdout+'\n'+checked.stderr);
  const preflight=JSON.parse(checked.stdout);assert.equal(preflight.inferencePerformed,false);assert.equal(preflight.scoresCalculated,false);
  const changed=structuredClone(restored);changed.cases[1].priorIntent.amount=201;
  await page.getByLabel('저장한 검토 불러오기',{exact:true}).setInputFiles({name:'wrong-prior.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(changed))});
  await page.getByRole('alert').filter({hasText:'원본과 다릅니다'}).waitFor();
  assert.equal(await page.getByLabel('사례 2 금액 (원)',{exact:true}).inputValue(),'100');
  assert.deepEqual(errors,[]);assert.deepEqual(requests,[]);
  fs.writeFileSync(path.join(root,'test-results/intent-review-ui-results.json'),JSON.stringify({passed:true,realCandidatesUnreviewed:12,realCandidateHumanLabelsRemainNull:true,syntheticRoundtripOnly:true,humanReviewPerformed:false,equivalentPriorKeyOrderAccepted:true,changedPriorRejected:true,pythonPreflightInteroperable:true,inferencePerformed:false,scoresCalculated:false,noHTTPRequests:true,widths:[320,390,768,1440]},null,2)+'\n');
  console.log('PASS: 12 real candidates remain unreviewed; synthetic JSON roundtrip, context binding and Python preflight; no model inference or human review');
 }finally{
  await browser?.close();
  assert.equal(path.dirname(path.resolve(directory)),path.resolve(os.tmpdir()));assert(path.basename(directory).startsWith('ongyeol-intent-review-'));
  fs.rmSync(directory,{recursive:true,force:true,maxRetries:10,retryDelay:100});
 }
}
main().catch(error=>{console.error(error);process.exitCode=1;});
