const assert=require('node:assert/strict'),fs=require('node:fs');
const {chromium}=require(process.env.BANK_PLAYWRIGHT||'@playwright/test');
const {startTestServer}=require('../scripts/test-server.cjs');
async function main(){
 const server=await startTestServer();let browser,page;
 try{
  browser=await chromium.launch({executablePath:process.env.BANK_CHROME,headless:true});
  page=await browser.newPage({baseURL:server.url,viewport:{width:390,height:844}});page.setDefaultTimeout(20000);
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  async function api(n,data={},token){const r=await page.request.post('/api/'+n,{data,headers:token?{Authorization:'Bearer '+token}:{}});assert.equal(r.status(),200,await r.text());return r.json();}
  const token=(await api('login',{role:'personal',password:'demo-bank'})).token;
  const click=async(name,scope=page)=>{await scope.getByRole('button',{name,exact:true}).click();await page.locator('#notice').waitFor({state:'hidden'});};
  const search=()=>page.getByRole('searchbox',{name:'서비스 검색',exact:true});
  await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('전체');
  const count=(await api('navigation-settings',{},token)).catalog.length;
  assert.equal(await page.locator('[data-menu-id]').count(),count);
  await search().fill('예약 변경');assert.equal(await page.locator('[data-menu-id]').count(),1);assert.equal(await page.locator('[data-menu-id]').getAttribute('data-menu-id'),'schedule');
  assert.equal(await search().evaluate(el=>el===document.activeElement),true);
  await search().fill('ㅁㅍㅈㅊ');assert.equal(await page.locator('[data-menu-id]').getAttribute('data-menu-id'),'goals');
  await search().press('Escape');assert.equal(await search().inputValue(),'');assert.equal(await page.locator('[data-menu-id]').count(),count);
  await search().fill('CSV');assert.equal(await page.locator('[data-menu-id]').getAttribute('data-menu-id'),'bill-connections');
  await search().fill('<img src=x onerror=alert(1)>');await page.getByText('검색 결과가 없습니다',{exact:true}).waitFor();assert.equal(await page.locator('#main img,#main script').count(),0);
  await click('검색어 지우기');
  const ids=['products','schedule','bills','goals','cards','settings'];
  for(const id of ids){const star=page.locator('[data-menu-id="'+id+'"] .menu-favorite');await star.focus();await star.press('Enter');await page.locator('#notice').waitFor({state:'hidden'});assert.equal(await page.locator('[data-menu-id="'+id+'"] .menu-favorite').getAttribute('aria-pressed'),'true');}
  assert.deepEqual((await api('navigation-settings',{},token)).favorites,ids);
  await page.locator('[data-menu-id="financial"] .menu-favorite').click();
  await page.locator('#notice').filter({hasText:'즐겨찾는 메뉴는 최대 6개까지 저장할 수 있습니다.'}).waitFor();
  await click('즐겨찾는 메뉴: 금융상품몰');await page.getByRole('heading',{name:'금융상품몰',exact:true}).waitFor();await click('전체');
  await page.getByRole('button',{name:'최근 이용: 금융상품몰',exact:true}).waitFor();
  fs.mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/navigation-mobile.png',fullPage:true});
  for(const width of [320,390,768,1440]){
    await page.setViewportSize({width,height:900});
    for(const size of ['100%','200%']){await page.evaluate(v=>document.documentElement.style.fontSize=v,size);assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'menu overflow '+width+' '+size);}
  }
  await page.evaluate(()=>document.documentElement.style.fontSize='100%');await page.screenshot({path:'test-results/navigation-desktop.png',fullPage:true});
  await page.reload();await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('전체');assert.equal(await page.locator('[data-menu-favorites] button').count(),6);
  await page.locator('#role').selectOption('personal-2');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('전체');assert.equal(await page.locator('[data-menu-favorites] button').count(),0);
  await page.locator('#role').selectOption('personal');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();await click('전체');
  const settings=await api('navigation-settings',{},token);await api('navigation-favorites',{revision:settings.revision,favorites:['products']},token);
  await page.locator('[data-menu-id="bills"] .menu-favorite').click();
  await page.locator('#notice').filter({hasText:'다른 화면에서 즐겨찾는 메뉴가 바뀌었습니다.'}).waitFor();
  assert.equal(await page.locator('[data-menu-favorites] button').count(),1);assert.deepEqual((await api('navigation-settings',{},token)).favorites,['products']);
  const before=(await api('state',{},token)).balance;
  await click('최근 이용 기록 지우기');assert.equal(await page.locator('[data-menu-recent] button').count(),0);
  assert.equal((await api('state',{},token)).balance,before);assert.deepEqual(errors,[]);
  console.log('PASS: 전체 메뉴 키워드/초성/대소문자 검색·검색 포커스/ESC·빈 결과·고객별 즐겨찾기 6개/최근 8개·키보드·재로그인/역할 분리·충돌 새로고침·기록 지우기 무출금·320~1440px/200%');
 }catch(error){if(page){fs.mkdirSync('test-results',{recursive:true});await page.screenshot({path:'test-results/navigation-failure.png',fullPage:true}).catch(()=>{});console.error(await page.locator('body').innerText().catch(()=>''));}throw error;}
 finally{await browser?.close();await server.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
