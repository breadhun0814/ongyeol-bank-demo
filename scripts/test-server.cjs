const {spawn,spawnSync}=require('node:child_process');
const {mkdtempSync,rmSync,existsSync}=require('node:fs');
const {tmpdir}=require('node:os');
const path=require('node:path');

exports.startTestServer=async function(options={}) {
  if (process.env.BANK_URL) return {url:process.env.BANK_URL,close:async()=>{}};
  const root=path.resolve(__dirname,'..');
  const directory=mkdtempSync(path.join(tmpdir(),'ongyeol-smoke-'));
  const local=path.join(root,'.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python');
  const child=spawn(process.env.BANK_PYTHON || (existsSync(local)?local:'python'),
    ['-m','uvicorn','backend.asgi:app','--host','127.0.0.1','--port','0','--no-proxy-headers'],
    {cwd:root,env:{...process.env,BANK_LOCAL_DEMO:'1',BANK_DB:options.database || path.join(directory,'bank.sqlite'),BANK_AI_MODE:process.env.BANK_TEST_AI_MODE || 'off'},windowsHide:true,stdio:['ignore','pipe','pipe']});
  let logs='';
  const exited=new Promise(resolve=>{child.once('exit',resolve);child.once('error',resolve);});
  let closed=false;
  async function close() {
    if (closed) return;
    closed=true;
    if (child.pid && child.exitCode===null && child.signalCode===null) {
      // Windows venv's python.exe is a redirector: close its worker as well.
      if (process.platform==='win32') spawnSync('taskkill',['/pid',String(child.pid),'/T','/F'],{windowsHide:true,stdio:'ignore'});
      else child.kill();
      await exited;
    }
    // Node created this exact temp directory; it contains only the owned test DB.
    if (path.dirname(path.resolve(directory))!==path.resolve(tmpdir()) || !path.basename(directory).startsWith('ongyeol-smoke-')) throw new Error('잘못된 테스트 폴더');
    rmSync(directory,{recursive:true,force:true,maxRetries:10,retryDelay:100});
  }
  try {
    const url=await new Promise((resolve,reject)=>{
      const timer=setTimeout(()=>reject(new Error('API 시작 시간 초과\n'+logs)),30000);
      function fail(error) {clearTimeout(timer);reject(error);}
      child.once('error',fail);
      child.once('exit',code=>fail(new Error('API 종료 '+code+'\n'+logs)));
      for (const stream of [child.stdout,child.stderr]) stream.on('data',chunk=>{
        logs+=chunk.toString();
        const match=logs.match(/Uvicorn running on (http:\/\/127\.0\.0\.1:\d+)/);
        if (match) {clearTimeout(timer);resolve(match[1]);}
      });
    });
    return {url,close};
  } catch(error) {await close();throw error;}
};
