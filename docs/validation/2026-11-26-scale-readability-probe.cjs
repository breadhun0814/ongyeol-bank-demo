const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{createHash}=require('node:crypto');
const root=path.resolve(process.argv[2]||path.join(__dirname,'ongyeol-bank-2026-11-25')),out=path.resolve(process.argv[3]||path.join(__dirname,'bank-readability-results.json'));
const {chromium}=require(path.join(root,'node_modules/@playwright/test')),{startTestServer}=require(path.join(root,'scripts/test-server.cjs'));
const fingerprint=require(path.join(root,'scripts/source-fingerprint.cjs')).fingerprint;
assert(!fs.existsSync(out));const report={startedAt:new Date().toISOString(),scope:'same PC; synthetic temporary database; automated keyboard and text-scale geometry checks, not independent accessibility certification',sourceFingerprint:fingerprint(root),probeSHA256:createHash('sha256').update(fs.readFileSync(__filename)).digest('hex'),checks:[],passed:false};
async function main(){let browser,page;const server=await startTestServer();try{
 browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME||'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe'});page=await browser.newPage({baseURL:server.url,viewport:{width:1440,height:1000}});page.setDefaultTimeout(15000);const errors=[];page.on('pageerror',e=>errors.push(e.message));
 const token=(await(await page.request.post('/api/login',{data:{role:'personal',password:'demo-bank'}})).json()).token;
 async function post(name,data={}){const r=await page.request.post('/api/'+name,{data,headers:{Authorization:'Bearer '+token}});assert.equal(r.status(),200,await r.text());return r.json();}
 async function approve(name,data){const p=await post(name+'-preview',data);return post(name+'-confirm',{id:p.id});}
 async function click(name,scope=page){await scope.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});}
 const source=await approve('checking-open',{name:'A'.repeat(40)});await approve('own-move',{fromAccountId:'DEMO-CHECKING',toAccountId:source.id,amount:100000});
 await approve('bill-connection-open',{billerId:'ELECTRIC',customerNumber:'Z'.repeat(32),alias:'LongConnection'.padEnd(40,'W'),accountId:source.id,automatic:true,monthlyLimit:100000,registryRevision:0,reason:'가'.repeat(240)});
 const raw=await post('bill-csv-template');await approve('bill-csv',{filename:'LongFile'.padEnd(76,'W')+'.csv',content:raw.content});
 await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('전체');await click('맞춤 알림');let form=page.locator('form[data-form="alert"]');
 await form.locator('[name="accountId"]').focus();await page.keyboard.press('End');await page.keyboard.press('Tab');assert.equal(await page.evaluate(()=>document.activeElement.name),'name');await page.keyboard.type('A'.repeat(40));await page.keyboard.press('Tab');assert.equal(await page.evaluate(()=>document.activeElement.id),'alert-kind');await page.keyboard.press('End');assert.equal(await page.evaluate(()=>document.activeElement.id),'alert-kind');await page.keyboard.press('Tab');assert.equal(await page.evaluate(()=>document.activeElement.name),'threshold');await page.keyboard.press('Control+A');await page.keyboard.type('1000');await page.keyboard.press('Tab');assert.equal(await page.evaluate(()=>document.activeElement.name),'sourceKind');await page.keyboard.press('End');await page.keyboard.press('Tab');assert.equal(await page.evaluate(()=>document.activeElement.name),'enabled');await page.keyboard.press('Tab');assert.equal(await page.evaluate(()=>document.activeElement.textContent.trim()),'알림 조건 저장');await page.keyboard.press('Enter');await page.locator('#notice').waitFor({state:'hidden'});assert.equal((await post('alert-list')).rules.length,1);report.keyboardRuleCreated=true;
 await click('채팅 닫기');
 for(const name of ['맞춤 알림','납부 기관 연결','출금 계좌 연결']){
  if(name!=='맞춤 알림'){await click('전체');await click(name);}
  for(const width of [320,390,768,1440])for(const textPercent of [100,200]){
   await page.setViewportSize({width,height:900});await page.evaluate(scale=>{document.documentElement.style.fontSize=scale+'%';},textPercent);await page.emulateMedia({reducedMotion:'reduce'});
   const geo=await page.evaluate(()=>({viewport:innerWidth,document:document.documentElement.scrollWidth,offenders:[...document.querySelectorAll('#main *')].filter(e=>e.getBoundingClientRect().width&&e.getBoundingClientRect().right>innerWidth+1).slice(0,5).map(e=>({tag:e.tagName,cls:e.className,text:e.textContent.slice(0,80)}))}));report.checks.push({name,width,textPercent,...geo});assert(geo.document<=width,'overflow '+JSON.stringify(report.checks.at(-1)));
  }
  await page.evaluate(()=>document.documentElement.style.fontSize='100%');
 }
 assert.deepEqual(errors,[]);assert.deepEqual(fingerprint(root),report.sourceFingerprint);report.passed=true;report.finishedAt=new Date().toISOString();console.log('PASS: keyboard-only alert creation, 40-char names, 80-char filename, 32-char subscriber, 240-char reason, 3 screens x 4 widths x 2 text scales');
 }catch(e){report.error=e.stack;report.finishedAt=new Date().toISOString();if(page)await page.screenshot({path:out.replace(/\.json$/,'.png'),fullPage:true});throw e;}finally{fs.writeFileSync(out,JSON.stringify(report,null,2)+'\n');await browser?.close();await server.close();}}
main().catch(e=>{console.error(e);process.exitCode=1;});
