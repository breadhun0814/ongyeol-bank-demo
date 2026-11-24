/* All default checks own temporary databases. No user runtime is reset. */
const {spawnSync}=require('node:child_process');
const {existsSync,mkdirSync,readFileSync,writeFileSync}=require('node:fs');
const {createHash}=require('node:crypto');
const path=require('node:path');

const root=path.resolve(__dirname,'..');
process.chdir(root);
if(process.env.BANK_URL)throw new Error('BANK_URL을 해제해 주세요. 통합 검사는 독립된 임시 DB와 서버를 사용합니다.');
const python=process.env.BANK_PYTHON||path.join(root,'.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python');
if(!existsSync(python))throw new Error('먼저 README의 Python 가상환경과 고정 의존성을 설치해 주세요.');
const chrome=process.env.BANK_CHROME||(process.platform==='win32'?'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe':undefined);
const env={...process.env,PYTHONIOENCODING:'utf-8',BANK_AI_MODE:'off',...(chrome?{BANK_CHROME:chrome}:{})};
const node=process.execPath;
const checks=[
  ['javascript','JavaScript 문법',node,['--check','app.js']],
  ['typescript','TypeScript 검사',node,['node_modules/typescript/bin/tsc','--noEmit']],
  ['build','Vite 프로덕션 빌드',node,['node_modules/vite/bin/vite.js','build']],
  ['python','Python 전체 회귀',python,['-m','pytest','-q','--tb=short']],
  ['migrations','이전 스키마 업그레이드·왕복',python,['scripts/check-migrations.py']],
  ['restart','원장 프로세스 재시작',node,['scripts/check-restart.cjs']],
  ['ai-restart','AI 승인 프로세스 재시작 · 규칙 대체',node,['scripts/check-ai-restart.cjs']],
  ['extended-restart','0.5 신규 업무 실제 재시작',node,['scripts/check-extended-restart.cjs']],
  ['work-restart','저장 업무·반복 이체 재시작',node,['scripts/check-work-restart.cjs']],
  ...[['smoke','기존 11개 은행 시연','smoke.cjs'],['ownership','소유권·문의 배정','tests/ownership-ui.cjs'],
      ['design','은행 디자인·상담·반응형','tests/design-ui.cjs'],['recurring','반복 이체','tests/recurring-ui.cjs'],
      ['work-plans','복합 업무·양식','tests/work-plans-ui.cjs'],['reconciliation','규칙·정산 정정','tests/reconciliation-ui.cjs'],
      ['business','기업 복수 청구서·입금·업무 양식','tests/business-ui.cjs'],['savings','가상 예금 가입·해지·만기','tests/savings-ui.cjs'],['cards','카드 업무','tests/cards-ui.cjs'],['ledger','거래 필터·즐겨찾기','tests/ledger-ui.cjs'],
      ['preferences','설정·알림·로그인 이력','tests/preferences-ui.cjs'],['recovery','응답 유실·재승인 복구 · 규칙 대체','tests/recovery-ui.cjs'],
      ['personal-tools','거래 표시·소비 분류·맞춤 알림','tests/personal-tools-ui.cjs'],['attachments','일반 문의·첨부·배정 다운로드','tests/attachments-ui.cjs'],
      ['evidence-request','문의 자료 보완 요청·제출','tests/evidence-request-ui.cjs'],
      ['voice-evidence','검토한 공유 전사 상담 근거','tests/voice-evidence-ui.cjs'],['content','최대 길이 콘텐츠·문자 표시','tests/content-ui.cjs'],['financial','금융 요약·계획 예측·복합 조회','tests/financial-ui.cjs']].map(([id,label,file])=>[id,label,node,[file]]),
  ...(process.argv.includes('--local-ai')?[['local-ai','실제 Ollama·임베딩·Qdrant 화면',node,['tests/local-ai-ui.cjs']],['local-ai-extensions','실제 로컬 AI의 새 계좌·기업·카드 범위',node,['tests/local-ai-extensions-ui.cjs']]]:[])
];
mkdirSync('test-results',{recursive:true});
const report={startedAt:new Date().toISOString(),localAIRequested:process.argv.includes('--local-ai'),node:process.version,checks:[]};
const listed=spawnSync('git',['ls-files','-c','-o','--exclude-standard','-z'],{cwd:root,encoding:'utf-8',windowsHide:true});
if(listed.status===0){
  const files=listed.stdout.split('\0').filter(file=>/\.(py|js|cjs|mjs|ts|tsx|css|html|json)$/.test(file)&&existsSync(file)).sort();
  const hash=createHash('sha256');for(const file of files){hash.update(file+'\0');hash.update(readFileSync(file));}
  report.sourceFingerprint={algorithm:'sha256 filename+NUL+bytes, sorted source/config/data files',fileCount:files.length,value:hash.digest('hex')};
}
function save(){writeFileSync('test-results/check-all-results.json',JSON.stringify(report,null,2)+'\n','utf-8');}
save();
for(const [id,label,command,args] of checks){
  const started=Date.now();
  const result=spawnSync(command,args,{cwd:root,env,encoding:'utf-8',windowsHide:true,maxBuffer:8*1024*1024});
  const log=(result.stdout||'')+(result.stderr||'')+(result.error?'\n'+result.error.message:'');
  const record={id,label,status:result.status===0?'passed':'failed',elapsedMs:Date.now()-started,exitCode:result.status,log:'test-results/check-'+id+'.log'};
  writeFileSync(record.log,log,'utf-8');report.checks.push(record);save();
  console.log((record.status==='passed'?'PASS':'FAIL')+' '+label+' · '+record.elapsedMs+'ms');
  if(result.status!==0){report.finishedAt=new Date().toISOString();report.passed=false;save();console.error(log);process.exit(1);}
}
report.finishedAt=new Date().toISOString();report.passed=true;save();
console.log('PASS: '+report.checks.length+'개 검사 묶음 · '+(report.localAIRequested?'실제 로컬 AI 포함':'모델 미사용 검사. 실제 모델은 --local-ai 옵션')+' · test-results/check-all-results.json');
