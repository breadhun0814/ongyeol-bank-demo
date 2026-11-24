// Compatibility entry point. Business logic is served exclusively by FastAPI.
import {spawn,spawnSync} from 'node:child_process';
import {existsSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
const local=fileURLToPath(new URL(process.platform==='win32'?'./.venv/Scripts/python.exe':'./.venv/bin/python',import.meta.url));
const python=process.env.BANK_PYTHON || (existsSync(local)?local:'python');
const child=spawn(python,['-m','backend'],{cwd:fileURLToPath(new URL('.',import.meta.url)),stdio:'inherit',windowsHide:true});
child.on('error',error=>{console.error('Python API를 시작할 수 없습니다. README의 가상환경 설치 절차를 확인해 주세요.',error.message);process.exitCode=1;});
let stopping=false;
for (const signal of ['SIGINT','SIGTERM']) process.on(signal,()=>{
  stopping=true;
  if (process.platform==='win32' && child.pid) spawnSync('taskkill',['/pid',String(child.pid),'/T','/F'],{windowsHide:true,stdio:'ignore'});
  else child.kill(signal);
});
child.on('exit',code=>{process.exitCode=stopping?0:code??1;});
