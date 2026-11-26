const assert=require('node:assert/strict');
const {chromium}=require(process.env.BANK_PLAYWRIGHT || '@playwright/test');
const {startTestServer}=require('../scripts/test-server.cjs');

async function main(){
  const server=await startTestServer();let browser;
  try{
    browser=await chromium.launch({headless:true,executablePath:process.env.BANK_CHROME});
    const page=await browser.newPage({baseURL:server.url,viewport:{width:320,height:900}});page.setDefaultTimeout(15000);
    const errors=[];page.on('pageerror',e=>errors.push(e.message));
    let token;async function post(name,data){const r=await page.request.post('/api/'+name,{data,headers:token?{Authorization:'Bearer '+token}:{}});assert.equal(r.status(),200,await r.text());return r.json();}
    token=(await post('login',{role:'personal',password:'demo-bank'})).token;
    const escaped='<img src=x onerror=alert(1)>';
    await post('preferences-update',{accountAlias:'ACCOUNT'.repeat(5)+'ABCDE',notifications:true});
    await post('payee-create',{name:escaped,alias:'F'.repeat(40)});
    const transfer=await post('transfer-preview',{recipient:'R'.repeat(40),amount:123456});await post('transfer-confirm',{id:transfer.id});
    const plan=await post('work-create',{name:'W'.repeat(60),steps:[{kind:'transfer',recipient:'P'.repeat(40),amount:100}]});
    const card=await post('card-payment-preview',{merchant:'M'.repeat(40),amount:1000,category:'other'});await post('card-payment-confirm',{id:card.id});
    await page.goto('/');await page.getByRole('heading',{name:'나의 금융',exact:true}).waitFor();
    const check=async label=>{await page.evaluate(async()=>{await document.fonts.ready;await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,label);};
    const navigate=async (button,heading)=>{
      await page.getByRole('button',{name:button,exact:true}).click();
      await page.getByRole('heading',{name:heading,exact:true}).waitFor();
    };
    await check('long account alias/home');
    await navigate('계좌 조회','내 계좌');await check('long recipients/ledger');
    await navigate('카드','카드');await check('long merchant/card');
    await navigate('이체','가상 이체');await page.getByRole('button',{name:'받는 분',exact:true}).click();await check('long payee alias');
    assert.equal(await page.locator('#main img').count(),0);assert.match(await page.locator('#main').innerText(),/<img src=x onerror=alert\(1\)>/);
    await page.getByRole('button',{name:'전체',exact:true}).click();await page.getByRole('button',{name:'내 업무·양식',exact:true}).click();await page.getByRole('button',{name:'열기·재개',exact:true}).click();await page.getByRole('heading',{name:'W'.repeat(60),exact:true}).waitFor();await check('long plan name');
    assert.deepEqual(errors,[]);console.log('PASS: 320px 최대 길이 별칭·받는 분·가맹점·업무명, HTML 문자 그대로 표시');
  }catch(error){console.log(await pageState(browser));throw error;}
  finally{await browser?.close();await server.close();}
}
async function pageState(browser){const page=browser?.contexts()[0]?.pages()[0];return page?await page.evaluate(()=>({text:document.body.innerText,width:[innerWidth,document.documentElement.scrollWidth],scroll:[...document.querySelectorAll('*')].filter(e=>e.scrollWidth>e.clientWidth+2).slice(-12).map(e=>({tag:e.tagName,cls:e.className,client:e.clientWidth,scroll:e.scrollWidth})),overflow:[...document.querySelectorAll('*')].filter(e=>e.getBoundingClientRect().right>innerWidth+1).slice(0,12).map(e=>({tag:e.tagName,cls:e.className,right:Math.round(e.getBoundingClientRect().right)}))})):{};}
main().catch(error=>{console.error(error);process.exitCode=1;});
