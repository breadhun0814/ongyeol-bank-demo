/* Windows launcher contract: a fake CLI records arguments, never downloads. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const {spawnSync}=require('node:child_process');

assert.equal(process.platform,'win32','Windows 실행기 검사입니다.');
const root=path.resolve(__dirname,'..'),directory=fs.mkdtempSync(path.join(os.tmpdir(),'ongyeol-launcher-'));
const shell=path.join(process.env.SystemRoot,'System32/WindowsPowerShell/v1.0/powershell.exe'),systemPath=[path.dirname(shell),path.join(process.env.SystemRoot,'System32'),process.env.SystemRoot].join(';');
try{
 fs.copyFileSync(path.join(root,'Start-LocalAI.ps1'),path.join(directory,'Start-LocalAI.ps1'));
 fs.writeFileSync(path.join(directory,'Start-Demo.ps1'),'[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)\n@{mode=$env:BANK_AI_MODE;chat=$env:BANK_CHAT_MODEL;embedding=$env:BANK_EMBED_MODEL}|ConvertTo-Json -Compress\n$global:LASTEXITCODE=0\n','utf8');
 const env={...process.env,PATH:systemPath,LOCALAPPDATA:path.join(directory,'empty-localappdata'),BANK_AI_MODE:'off',BANK_CHAT_MODEL:'',BANK_EMBED_MODEL:'',BANK_LAUNCHER_LOG:path.join(directory,'pulls.txt')};
 function run(args=[],overrides={},expected=0){const result=spawnSync(shell,['-NoProfile','-ExecutionPolicy','Bypass','-File',path.join(directory,'Start-LocalAI.ps1'),...args],{env:{...env,...overrides},encoding:'utf-8',windowsHide:true,timeout:20000});assert.equal(result.status,expected,result.stdout+'\n'+result.stderr);return result;}
 const normal=JSON.parse(run().stdout.trim());assert.deepEqual(normal,{mode:'local',chat:'qwen3:4b',embedding:'qwen3-embedding:0.6b'});assert(!fs.existsSync(env.BANK_LAUNCHER_LOG));
 assert.equal(JSON.parse(run([],{BANK_CHAT_MODEL:'my-local-model',BANK_EMBED_MODEL:'my-local-embedding'}).stdout.trim()).chat,'my-local-model');
 run(['-DownloadModels'],{},1);assert(!fs.existsSync(env.BANK_LAUNCHER_LOG));
 run([],{BANK_CHAT_MODEL:'cloud-model'},1);run([],{BANK_EMBED_MODEL:'cloud-embedding'},1);
 const bin=path.join(directory,'bin');fs.mkdirSync(bin);fs.writeFileSync(path.join(bin,'ollama.cmd'),'@echo off\r\necho %*>>"%BANK_LAUNCHER_LOG%"\r\nexit /b 0\r\n','ascii');
 run(['-DownloadModels'],{PATH:bin+';'+systemPath});assert.deepEqual(fs.readFileSync(env.BANK_LAUNCHER_LOG,'utf8').trim().split(/\r?\n/),['pull qwen3:4b','pull qwen3-embedding:0.6b']);
 fs.unlinkSync(env.BANK_LAUNCHER_LOG);run([],{PATH:bin+';'+systemPath});assert(!fs.existsSync(env.BANK_LAUNCHER_LOG),'normal launch must not call pull even with a CLI');
 fs.writeFileSync(path.join(bin,'ollama.cmd'),'@echo off\r\necho %*>>"%BANK_LAUNCHER_LOG%"\r\nexit /b 7\r\n','ascii');
 const failed=run(['-DownloadModels'],{PATH:bin+';'+systemPath},1);assert(!failed.stdout.includes('"mode"'),'download failure must stop before starting the app');assert.deepEqual(fs.readFileSync(env.BANK_LAUNCHER_LOG,'utf8').trim().split(/\r?\n/),['pull qwen3:4b']);
 console.log('PASS: Windows 로컬 AI 실행기 · CLI 없는 기존 서비스 경로·명시한 경우만 모델 받기·사용자 로컬 모델 유지·cloud 이름 거절 (가짜 CLI, 실제 다운로드 없음)');
 const demo=path.join(directory,'Start-Demo.ps1');
 fs.copyFileSync(path.join(root,'Start-Demo.ps1'),demo);
 const fakePython=path.join(bin,'demo python.cmd'),pythonLog=path.join(directory,'python.txt');
 fs.writeFileSync(fakePython,'@echo off\r\necho %*>>"%BANK_PYTHON_LOG%"\r\nexit /b 0\r\n','ascii');
 const runDemo=python=>spawnSync(shell,['-NoProfile','-ExecutionPolicy','Bypass','-File',demo],
   {env:{...env,BANK_PYTHON:python,BANK_PYTHON_LOG:pythonLog},encoding:'utf8',windowsHide:true,timeout:20000});
 const missing=runDemo(path.join(directory,'missing-python.exe'));
 assert.equal(missing.status,1,missing.stdout+missing.stderr);
 assert.match(missing.stderr,/BANK_PYTHON/);
 assert(!fs.existsSync(pythonLog));
 const selected=runDemo(fakePython);
 assert.equal(selected.status,0,selected.stdout+selected.stderr);
 const calls=fs.readFileSync(pythonLog,'utf8').trim().split(/\r?\n/);
 assert.equal(calls.length,3);
 assert.match(calls[0],/^-c /);
 assert.match(calls[1],/^-m pip install /);
 assert.equal(calls[2],'-m backend');
 console.log('PASS: 데모 실행기의 별도 Python 경로·존재하지 않는 경로 거절');
}finally{
 assert.equal(path.dirname(path.resolve(directory)),path.resolve(os.tmpdir()));assert(path.basename(directory).startsWith('ongyeol-launcher-'));
 fs.rmSync(directory,{recursive:true,force:true,maxRetries:10,retryDelay:100});
}
