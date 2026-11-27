/* Fresh source-only runtime, synthetic data and real Chrome; no build output. */
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
const root=path.resolve(process.argv[2]),output=path.resolve(process.argv[3]);assert(root&&output&&!fs.existsSync(output));
process.chdir(root);assert(!process.env.BANK_URL);assert(!fs.existsSync(path.join(root,'dist')),'Run before any build.');
const {chromium}=require(path.join(root,'node_modules/@playwright/test')),{startTestServer}=require(path.join(root,'scripts/test-server.cjs'));
const {fingerprint}=require(path.join(root,'scripts/source-fingerprint.cjs'));
const directory=fs.mkdtempSync(path.join(os.tmpdir(),'ongyeol-raw-visual-')),database=path.join(directory,'합성 원장.sqlite');
const report={passed:false,startedAt:new Date().toISOString(),sourceFingerprint:fingerprint(root),scope:'same Windows PC; source HTML/JS/CSS without dist; clean Python dependencies and separately installed Node dependencies; existing Chrome; automated synthetic UI/font/keyboard checks, not human user or physical mobile evaluation',cases:[],keyboard:[],screenshots:[]};
const images=output.replace(/\.json$/,'-images');fs.mkdirSync(images,{recursive:true});
function save(){fs.writeFileSync(output,JSON.stringify(report,null,2)+'\n');}save();
let server,browser,page;
async function main(){
 try{
  server=await startTestServer({database});browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});report.chrome=browser.version();
  page=await browser.newPage({baseURL:server.url,viewport:{width:1440,height:1050}});page.setDefaultTimeout(20000);
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  const delivered=await(await page.request.get('/')).text();assert.equal(delivered,fs.readFileSync(path.join(root,'index.html'),'utf8'));report.sourceHTMLByteMatch=true;
  const token=(await(await page.request.post('/api/login',{data:{role:'personal',password:'demo-bank'}})).json()).token;
  async function post(name,data={}){const response=await page.request.post('/api/'+name,{data,headers:{Authorization:'Bearer '+token}});assert.equal(response.status(),200,await response.text());return response.json();}
  async function approve(name,data){const p=await post(name+'-preview',data);return post(name+'-confirm',{id:p.id});}
  async function click(name,scope=page){await scope.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});}
  const initial=(await post('state')).clockDate,offset=days=>{const d=new Date(initial+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+days);return d.toISOString().slice(0,10);};
  const source=await approve('checking-open',{name:'생활비·정기 저축 통장'});
  await approve('own-move',{fromAccountId:'DEMO-CHECKING',toAccountId:source.id,amount:300000});
  await approve('funding-change',{service:'card',accountId:source.id,revision:0,reason:'합성 생활비 분리'});
  await approve('card-payment',{merchant:'동네 가상 카페',amount:4500,category:'food'});
  await approve('savings-open',{productId:'DEMO-FIXED-1',amount:10000,sourceAccountId:source.id});
  const goal=await approve('goal-open',{name:'가족 여행 자금',target:50000,targetDate:offset(300)});
  await approve('goal-auto',{id:goal.id,revision:0,accountId:source.id,amount:20000,firstDate:offset(1),remainingRuns:3,reason:'매달 여행 자금 모으기'});
  await approve('bill-import',{});const bill=(await post('bill-list')).bills[0];
  await approve('bill-pay',{id:bill.id,accountId:source.id,scheduledDate:offset(1)});
  await approve('schedule',{recipient:'가상 월 정기 회비',amount:10000,days:1,sourceAccountId:source.id});
  await post('alert-create',{name:'생활비 잔액 알림',kind:'balance-below',threshold:100000,sourceKind:'all',accountId:source.id,enabled:true});
  const before=await post('state');report.assetsBefore=before.portfolio.totalAssets;
  await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();
  const views=[
   ['account-connections',async()=>{await click('입출금계좌 관리');await click('계좌 내역',page.locator(`[data-checking-id="${source.id}"]`));for(const s of await page.locator('[data-connection-group] summary').all())await s.click();}],
   ['goal-automatic',async()=>{await click('목표저축');await click('목표 상세·거래내역');}],
   ['goal-approval',async()=>{await page.getByText('자동모으기 조건 변경·재등록',{exact:true}).click();const f=page.locator('form[data-form="everyday-goal-auto"]');await f.locator('[name="reason"]').fill('출금 계좌와 월 금액 재확인');await f.getByRole('button',{name:'자동모으기 미리보기',exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});assert.equal(await page.locator('.everyday-preview').count(),1);}],
   ['calendar',async()=>{await click('전체');await click('예정 거래 달력');}],
   ['financial-summary',async()=>{await click('금융 생활 요약');}]
  ];
  for(const [slug,open] of views){
   await page.evaluate(()=>document.documentElement.style.fontSize='');await page.setViewportSize({width:1440,height:1050});await open();
   for(const width of [320,390,768,1440])for(const scale of [1,1.5,2]){
    await page.setViewportSize({width,height:950});await page.evaluate(size=>document.documentElement.style.fontSize=size+'px',16*scale);
    const layout=await page.evaluate(()=>({scrollWidth:document.documentElement.scrollWidth,viewport:innerWidth,
     outside:[...document.querySelectorAll('#main button,#main input,#main select,#main textarea')].filter(e=>e.getClientRects().length).filter(e=>{const r=e.getBoundingClientRect();return r.left<-.5||r.right>innerWidth+.5;}).map(e=>e.getAttribute('aria-label')||e.textContent||e.name)}));
    assert(layout.scrollWidth<=layout.viewport,slug+' overflow '+width+' '+scale+': '+JSON.stringify(layout));assert.deepEqual(layout.outside,[],slug+' controls outside '+width+' '+scale);
    if(slug==='goal-approval'){
     const f=page.locator('form[data-form="everyday-goal-auto"]');assert.equal(await f.locator('[name="reason"]').inputValue(),'출금 계좌와 월 금액 재확인');assert.equal(await f.locator('[name="accountId"]').inputValue(),source.id);
    }
    report.cases.push({view:slug,width,fontScale:scale,overflow:false,controlsInsideViewport:true});
   }
   await page.evaluate(()=>document.documentElement.style.fontSize='');
   for(const width of [1440,390]){await page.setViewportSize({width,height:950});await page.evaluate(()=>scrollTo(0,0));const name=slug+'-'+width+'.png';await page.locator('#main').screenshot({path:path.join(images,name)});report.screenshots.push({view:slug,width,file:name,sha256:createHash('sha256').update(fs.readFileSync(path.join(images,name))).digest('hex')});}
   await page.locator('#main h1').evaluate(e=>{e.tabIndex=-1;e.focus();});
   const stops=[];for(let i=0;i<12;i++){await page.keyboard.press('Tab');stops.push(await page.evaluate(()=>({tag:document.activeElement.tagName,name:document.activeElement.name||document.activeElement.getAttribute('aria-label')||document.activeElement.textContent.trim().slice(0,80)})));}
   report.keyboard.push({view:slug,stops});save();
  }
  const after=await post('state');assert.equal(after.portfolio.totalAssets,before.portfolio.totalAssets);assert.equal(after.accountVersion,before.accountVersion,'view/preview must not alter money or account version');
  report.errors=errors;assert.deepEqual(errors,[]);report.finishedSourceFingerprint=fingerprint(root);assert.deepEqual(report.finishedSourceFingerprint,report.sourceFingerprint);
  report.passed=true;report.finishedAt=new Date().toISOString();save();console.log('PASS: source-only HTML, 60 layout/font combinations, 60 native Tab stops, unchanged balances, 10 screenshots');
 }catch(e){report.error=e.stack||String(e);report.finishedAt=new Date().toISOString();save();if(page)await page.screenshot({path:path.join(images,'failure.png'),fullPage:true}).catch(()=>{});throw e;}
 finally{
  await browser?.close();await server?.close();
  const cacheRoot=path.resolve(root,'ai-cache'),cache=path.join(cacheRoot,createHash('sha256').update(path.resolve(database)).digest('hex').slice(0,16));assert.equal(path.dirname(cache),cacheRoot);assert(/^[a-f0-9]{16}$/.test(path.basename(cache)));fs.rmSync(cache,{recursive:true,force:true,maxRetries:10,retryDelay:100});
  assert.equal(path.dirname(path.resolve(directory)),path.resolve(os.tmpdir()));assert(path.basename(directory).startsWith('ongyeol-raw-visual-'));fs.rmSync(directory,{recursive:true,force:true,maxRetries:10,retryDelay:100});
 }
}
main().catch(e=>{console.error(e);process.exitCode=1;});
