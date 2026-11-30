/* All default checks own temporary databases. No user runtime is reset. */
const {spawnSync}=require('node:child_process');
const {existsSync,mkdirSync,writeFileSync}=require('node:fs');
const {fingerprint}=require('./source-fingerprint.cjs');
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
  ...(process.platform==='win32'?[['launchers','Windows 로컬 AI 실행기·명시 다운로드',node,['scripts/check-launchers.cjs']]]:[]),
  ['python','Python 전체 회귀',python,['-m','pytest','-q','--tb=short']],
  ['migrations','이전 스키마 업그레이드·왕복',python,['scripts/check-migrations.py']],
  ['restart','원장 프로세스 재시작',node,['scripts/check-restart.cjs']],
  ['ai-restart','AI 승인 프로세스 재시작 · 규칙 대체',node,['scripts/check-ai-restart.cjs']],
  ['extended-restart','0.5 신규 업무 실제 재시작',node,['scripts/check-extended-restart.cjs']],
  ['work-restart','저장 업무·반복 이체 재시작',node,['scripts/check-work-restart.cjs']],
  ['runtime-backup','오프라인 백업·새 경로 복원·승인·첨부',node,['scripts/check-runtime-backup.cjs']],
  ['savings-link-restart','예·적금 연결 변경·납입/만기 재시작·복원',node,['scripts/check-savings-link-restart.cjs']],
  ['schedule-management-restart','예약 수정·옛 취소 거절·회차 보존 재시작/복원',node,['scripts/check-schedule-management-restart.cjs']],
  ['goal-automatic-restart','목표 자동모으기·대기 승인 재시작/복원',node,['scripts/check-goal-automatic-restart.cjs']],
  ['everyday-restart','복수 계좌·납부·목표·만기 알림 재시작/복원',node,['scripts/check-everyday-restart.cjs']],
  ['account-routing-restart','선택 출금 계좌·예약·반복·AI/저장 업무 승인 재시작/복원',node,['scripts/check-account-routing-restart.cjs']],
  ['bill-connections-restart','기관 동의·원본·자동 예약·수동 재승인 재시작/복원',node,['scripts/check-bill-connections-restart.cjs']],
  ...[['smoke','기존 11개 은행 시연','smoke.cjs'],['ownership','소유권·문의 배정','tests/ownership-ui.cjs'],
      ['design','은행 디자인·상담·반응형','tests/design-ui.cjs'],['recurring','반복 이체','tests/recurring-ui.cjs'],
      ['chat-drafts','상담 작성문·은행 입력 유지·계정 분리','tests/chat-drafts-ui.cjs'],
      ['products','금융상품몰·비교·계산·계약·가입 상담','tests/products-ui.cjs'],
      ['card-products','카드 상품·할인·실제 출금·취소·상담','tests/card-products-ui.cjs'],
      ['retail-services','내부 이체·카드 사용 제어·이의제기·보안 센터','tests/retail-services-ui.cjs'],
      ['extra-card-closure','추가 카드 해지·승인·기존 결제 환급 보존','tests/extra-card-closure-ui.cjs'],
      ['savings-link','예·적금 연결 변경·과거 거래와 별도 승인','tests/savings-link-ui.cjs'],
      ['schedule-management','예약 수정·날짜/금액/출금 계좌·원 등록 보존','tests/schedule-management-ui.cjs'],
      ['navigation','전체 메뉴 검색·고객별 즐겨찾기·최근 이용·키보드','tests/navigation-ui.cjs'],
      ['account-services','계좌 상세·즉시 한도·수취인·메모·확인증','tests/account-services-ui.cjs'],
      ['financial-calendar','날짜별 예정 거래·전체 회차·키보드·확대 표시','tests/financial-calendar-ui.cjs'],
      ['account-connections','계좌 연결 업무·해지 전 확인·동시 변경', 'tests/account-connections-ui.cjs'],
      ['goal-automatic','목표 매달 자동모으기·승인·실행·중지·반응형','tests/goal-automatic-ui.cjs'],
      ['everyday','복수 계좌·납부·목표저축·만기 알림·반응형','tests/everyday-ui.cjs'],
      ['product-revisions','관리자 상품 개정·예약·기존 계약·판매 중지','tests/product-revisions-ui.cjs'],
      ['account-routing','예약·반복 이체·저장 업무의 출금 계좌 선택','tests/account-routing-ui.cjs'],
      ['funding','카드·새 예적금 출금 연결과 기존 환급·계약 보존','tests/funding-ui.cjs'],
      ['bill-connections','가상 납부 기관·CSV·원본·자동 동의/철회','tests/bill-connections-ui.cjs'],
      ['account-alerts','선택 계좌 맞춤 알림·해지 중지·이력·대상 변경','tests/account-alerts-ui.cjs'],
      ['print','보고서 원문·인쇄 PDF·미확정 입력 제외','tests/print-ui.cjs'],
      ['work-plans','복합 업무·양식','tests/work-plans-ui.cjs'],['reconciliation','규칙·정산 정정','tests/reconciliation-ui.cjs'],
      ['business','기업 복수 청구서·입금·업무 양식','tests/business-ui.cjs'],['savings','가상 예금 가입·해지·만기','tests/savings-ui.cjs'],['cards','카드 업무','tests/cards-ui.cjs'],['ledger','거래 필터·즐겨찾기','tests/ledger-ui.cjs'],
      ['advice-analysis','기업 원문 배분 근거·수정·보고서','tests/advice-analysis-ui.cjs'],
      ['preferences','설정·알림·로그인 이력','tests/preferences-ui.cjs'],['recovery','응답 유실·재승인 복구 · 규칙 대체','tests/recovery-ui.cjs'],
      ['personal-tools','거래 표시·소비 분류·맞춤 알림','tests/personal-tools-ui.cjs'],['attachments','일반 문의·첨부·배정 다운로드','tests/attachments-ui.cjs'],
      ['evidence-request','문의 자료 보완 요청·제출','tests/evidence-request-ui.cjs'],
      ['voice-evidence','검토한 공유 전사 상담 근거','tests/voice-evidence-ui.cjs'],['intent-review','후보 검토 양식·평가 사전검사','tests/intent-review-ui.cjs'],['content','최대 길이 콘텐츠·문자 표시','tests/content-ui.cjs'],['financial','금융 요약·계획 예측·복합 조회','tests/financial-ui.cjs']].map(([id,label,file])=>[id,label,node,[file]]),
  ...(process.argv.includes('--local-ai')?[['local-ai','실제 Ollama·임베딩·Qdrant 화면',node,['tests/local-ai-ui.cjs']],['local-ai-extensions','실제 로컬 AI의 새 계좌·기업·카드 범위',node,['tests/local-ai-extensions-ui.cjs']]]:[])
];
if(process.argv.includes('--local-ai'))checks.push(['next-banking','추가 카드·내부 예약·환급·수취인 보호',node,['tests/next-banking-ui.cjs']]);
if(process.argv.includes('--local-ai'))checks.push(['local-ai-restart','실제 로컬 AI 승인 프로세스 재시작',node,['scripts/check-ai-restart.cjs','--local-ai']]);
if(process.argv.includes('--local-ai'))checks.push(['local-ai-runtime-backup','실제 로컬 AI 승인·근거의 새 경로 복원',node,['scripts/check-runtime-backup.cjs','--local-ai']]);
if(process.argv.includes('--local-ai'))checks.push(['product-ai','실제 로컬 AI 상품 상담·비교·가입',node,['scripts/check-product-ai.cjs']]);
if(process.argv.includes('--local-ai'))checks.push(['product-revision-ai','실제 로컬 AI의 개정 상품과 기존 적용 조건 구분',node,['scripts/check-product-revision-ai.cjs']]);
if(process.argv.includes('--local-ai'))checks.push(['funding-ai','실제 로컬 AI 상품 상담의 새 출금 기본값과 명시 계좌 보존',node,['scripts/check-funding-ai.cjs']]);
mkdirSync('test-results',{recursive:true});
const report={startedAt:new Date().toISOString(),localAIRequested:process.argv.includes('--local-ai'),node:process.version,checks:[]};
report.sourceFingerprint=fingerprint(root);
function save(){writeFileSync('test-results/check-all-results.json',JSON.stringify(report,null,2)+'\n','utf-8');}
save();
let checksPassed=true;
for(const [id,label,command,args] of checks){
  const started=Date.now();
  const result=spawnSync(command,args,{cwd:root,env,encoding:'utf-8',windowsHide:true,maxBuffer:8*1024*1024});
  const log=(result.stdout||'')+(result.stderr||'')+(result.error?'\n'+result.error.message:'');
  const record={id,label,status:result.status===0?'passed':'failed',elapsedMs:Date.now()-started,exitCode:result.status,log:'test-results/check-'+id+'.log'};
  writeFileSync(record.log,log,'utf-8');report.checks.push(record);save();
  console.log((record.status==='passed'?'PASS':'FAIL')+' '+label+' · '+record.elapsedMs+'ms');
  if(result.status!==0){checksPassed=false;console.error(log);break;}
}
report.finishedSourceFingerprint=fingerprint(root);
report.sourceMatches=report.sourceFingerprint.value===report.finishedSourceFingerprint.value;
report.finishedAt=new Date().toISOString();
report.passed=checksPassed&&report.sourceMatches;
save();
if(!report.sourceMatches)console.error('검사 중 소스가 바뀌었습니다. 새 소스로 검사를 다시 실행해 주세요.');
if(report.passed)console.log('PASS: '+report.checks.length+'개 검사 묶음 · '+(report.localAIRequested?'실제 로컬 AI 포함':'모델 미사용 검사. 실제 모델은 --local-ai 옵션')+' · test-results/check-all-results.json');
else process.exitCode=1;
