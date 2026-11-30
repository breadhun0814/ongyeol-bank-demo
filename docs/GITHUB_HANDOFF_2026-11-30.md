# GitHub 인수인계 · 2026-11-30

<!-- public-portfolio-2026-11-30-start -->
## 2026-11-30 공개 포트폴리오 게시

사용자 요청으로 저장소를 **Public**으로 전환했다. [온결은행 포트폴리오](https://breadhun0814.github.io/ongyeol-bank-demo/)에서 소개·기능·화면·기술 설계·검증 범위와 독립된 챗봇 체험을 제공한다. 배포 소스는 **`gh-pages`** 브랜치, 사이트 최신 디자인 커밋은 `e4669873d55b636a04c09b6dfc9b950985a1ab00`다. **main은 원본 은행 앱 개발**, gh-pages는 정적 공개 페이지다. 아래 비공개/미게시 표기는 당시 기록이며 현재 공개 상태는 이 안내가 우선한다.

기본 체험은 다운로드 없는 **규칙 기반**이다. 선택한 방문자만 WebGPU용 **Qwen2.5 1.5B**를 내려받아 실제 모델 설명을 사용한다. 가중치 약869MB·추가 실행 파일/메모리가 필요하며, 부정확한 답변/기기 제한을 표시한다. 실제 거래가 아닌 합성 데이터 시연이며 상품 조건·가상 거래 확정은 별도 규칙으로 처리한다. 실제 DB·세션·첨부·키·모델 가중치를 사이트나 Git에 넣지 않는다.

공개 이력의 일반 키/런타임 파일 검사, 새 시연 핵심14개 검사, 320/390px 화면, 실제 로컬/공개 HTTPS 브라우저 추론을 확인했다. 게시 리소스11개가 Git blob과 일치했다. 같은 PC의 검사이며 독립 모델 정확도/모든 기기 호환성을 보장하지 않는다. [공개 페이지 운영·다음 작업](PUBLIC_PORTFOLIO_2026-11-30.md)을 먼저 읽고 기존 은행 앱의 721개/64묶음·AI45초 지연 결과와 합산하지 않는다.

<!-- public-portfolio-2026-11-30-end -->

## 2026-11-30 GitHub 인수인계 · GitHub 전달본

다른 PC의 시작점은 비공개 `breadhun0814/ongyeol-bank-demo`의 **main / `handoff-2026-11-30-banking`**, 앱 **0.5.0**이다. 이전 기준 `e229c3e9cd2c37971237613e886e59cc8c5ce8e8`에 추가 카드 해지·예적금 연결 변경·예약 상세/수정·전체 메뉴 검색/즐겨찾기/최근 이용을 포함했다. 최신 안내는 [GitHub 인수인계](GITHUB_HANDOFF_2026-11-30.md)와 [새 채팅 문구](../CONTINUE_PROMPT.md)다. 아래의 미게시/진행 중/이전 폴더 표기는 **당시 기록**이며 이 전달 안내가 우선한다.

앱 입력은 **251파일 `c97c98e7519bf59e2a689609826a190ca5b2416923a0c130f41d78bcd02b1dd0`**. 이 PC의 전체64묶음(Python721개 포함), 혼합135분·34회차·4,938요청·재시작11회/복원5회를 통과했다. 기본45초 AI 연속 검사는41.65분에 규칙 대체로 실패했고 별도90초 설정의45분 검사는 통과했다. 기본값은45초 그대로이며 두 결과를 합산하지 않는다. GitHub에서 새로 복제한 구현 커밋 `298e7af5a3656bb9b4f514685acc10c2fbd4cb96`의 실행을 직접 확인했다. [복제본 결과](validation/2026-11-30-github-clone-results.json). 같은 PC이며 기존 Python/Chrome/Ollama와 패키지 캐시를 재사용했다. 이 복제본에서 집중 Python91개·기본 시연12개·새 화면4종·재시작/복원2종·실제 로컬AI2종을 통과했다. 이는 앞선 전체64묶음과 별도이며 성적을 합산하지 않는다.

DB·세션/첨부·AI캐시·모델·가상환경·node_modules·dist는 전달하지 않는다. 원본 DB를 보존하고 런타임 이전은 [별도 백업/복원](RUNTIME_BACKUP.md)을 따른다. 다른 물리 PC 설치·실제STT·독립 사람 정답12후보·새학습/실은행 운영 검증은 미완료다. 추가 GitHub 업로드·외부 배포는 다음 사용자 요청에 따른다. 갱신: 2026-11-30 13:45:43 KST.


## 전달 기준과 기능

- 저장소는 비공개 그대로다. 기준 태그는 `handoff-2026-11-30-banking`이며 main의 최신 전달본을 사용한다. 이전 태그/로컬ZIP으로 덮어쓰지 않는다. 구현 기준 커밋: `298e7af5a3656bb9b4f514685acc10c2fbd4cb96`.
- 전체 메뉴26개를 이름/키워드/한글 초성으로 찾고 고객별 즐겨찾기6개·최근8개를 저장/삭제한다. 메뉴 설정은 금융 버전/대기 승인을 바꾸지 않는다.
- 예적금 연결 변경은 원 계약/가입 당시 계좌/과거 원장을 유지하고 승인 후의 납입·중도 해지·만기 지급에만 새 계좌를 적용한다.
- 예약 한 건의 날짜·금액·출금 계좌를 상세에서 미리보고 별도로 승인한다. 받는 분/다른 회차/원 등록/변경 이력은 유지한다. 수정 전 취소 승인은 바뀐 예약을 취소할 수 없다. 번호 상담은 같은 고객/날짜/버전의 최신 목록에서만 선택한다.
- 추가 카드 해지는 새 결제/설정 변경을 막고 과거 결제 취소의 원 출금 계좌 환급을 유지한다. status 없는 옛 카드는 사용 중으로 해석한다.
- 기존 상품몰·상품 AI 상담·복수 계좌·즉시/내부/반복 이체·납부·목표저축·만기/잔액 알림·달력·기업 정산·직원 문의 배정/고객 보호 경계를 함께 보존했다. 대출은 이번 범위가 아니다.

자세한 기능은 [메뉴](NAVIGATION.md), [예적금 연결](SAVINGS_ACCOUNT_LINK.md), [예약 관리](SCHEDULE_MANAGEMENT.md), [카드 해지](EXTRA_CARD_CLOSURE.md)를 읽는다.

## 다른 PC에서 시작

기존 작업이 있으면 `git status --short`, AGENTS.md, DB/모델/캐시부터 확인하고 보존한다. 변경이 있는 폴더에 강제 pull/reset/ZIP 덮어쓰기를 하지 않는다. 필요하면 새 경로에 복제한다. 비공개 저장소 권한이 있는 본인 GitHub 계정으로 인증하며 공개로 바꾸지 않는다.

```powershell
git clone https://github.com/breadhun0814/ongyeol-bank-demo.git
Set-Location ongyeol-bank-demo
git status --short
git log -1 --oneline
git show -s --oneline handoff-2026-11-30-banking
git switch -c codex/continue-after-2026-11-30 handoff-2026-11-30-banking
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:BANK_DB = Join-Path $PWD 'other-pc-demo.sqlite'
if (Test-Path -LiteralPath $env:BANK_DB) { throw '이미 있는 DB입니다. 보존하고 다른 새 경로를 지정하세요.' }
$env:BANK_AI_MODE = 'off'
$env:PORT = '4173'
.\.venv\Scripts\python.exe -m backend
```

Python3.13 권장(최소3.12). `/portfolio`, `/`, `/?chat=1`을 `http://127.0.0.1:4173`에서 연다. 포트가 사용 중이면 새 포트를 지정하고 다른 서비스를 종료하지 않는다. Git 복제에는 실행 DB가 없으며 위 새 합성 DB를 만든다. 반복 실행 시 기존 파일을 초기화하지 말고 사용할 DB를 직접 선택한다. `.env`는 자동 로드되지 않는다. 직접 ASGI 대신 `python -m backend`의 loopback 로컬 시연 진입점을 사용한다. Git worktree의 옛 절대 경로·4186 포트·다른 PC의 `.venv`는 새 PC에 자동으로 생기지 않는다.

화면 원본은 dist 없이 실행한다. 개발 빌드/Chrome 검사는 별도 터미널에서 Node24·pnpm11.25.0·Chrome을 준비한다.

```powershell
pnpm install --frozen-lockfile
pnpm run build
$env:BANK_PYTHON = (Resolve-Path .\.venv\Scripts\python.exe).Path
$env:BANK_CHROME = 'C:\Program Files\Google\Chrome\Application\chrome.exe'
Remove-Item Env:BANK_URL -ErrorAction SilentlyContinue
node scripts/check-all.cjs
```

pnpm에 `--ignore-workspace`를 붙이지 않는다. 준비된 Ollama `qwen3:4b`, `qwen3-embedding:0.6b`가 있으면 서버를 종료한 뒤 `BANK_AI_MODE=auto`로 다시 실행하거나 `node scripts/check-all.cjs --local-ai`를 사용한다. 누락된 모델/유료 API를 임의로 받거나 교체하지 않는다. 실제 local 추출과 새 업무의 명시 rules 승인 경로를 구분한다. GPU/CPU 전환 관찰과 기본45초 실패/별도90초 통과는 [AI 지연 기록](LOCAL_AI_TIMEOUT_2026-11-30.md)을 따른다. 정확한 전환 원인과 단독 Ollama 사용은 입증하지 않았다.

## DB와 환경 이전

사용자 원본 DB는 내용 조회/초기화 없이184,320바이트, SHA-256 `16bae3d5e0a816fa43c537545e7a98105691d8382a5803d6c299cb6d5a412d77`로 보존했다. GitHub에는 포함하지 않는다. DB가 필요하면 [RUNTIME_BACKUP](RUNTIME_BACKUP.md)에 따라 서버 종료·DB와 해당 AI캐시/첨부를 함께 별도 백업·검증·존재하지 않는 새 경로 복원 후 재시작한다. 원본/기존 대상에 덮어쓰지 않는다. 모델 가중치와 Python/Node 설치는 GitHub 복제로 준비되지 않는다. 모델 digest와 설치 경로는 실제 새 PC에서 기록한다.

## 검증과 남은 순서

| 범위 | 직접 결과 |
| --- | --- |
| 현재 앱 입력 전체 | [64묶음 영수증](validation/2026-11-30-navigation-final-receipt.json), Python721개/실제 모델7묶음 포함. 다른 입력 성적과 합산하지 않는다. |
| 혼합135분 | [34회차·4,938요청](validation/2026-11-30-services-soak-135-results.json), 재시작11회/오프라인 복원5회. 조회 간격을 둔 합성 검사이며 운영 한계 부하 시험이 아니다. |
| AI 기본45초 | [41.65분에 실패](validation/2026-11-30-ai-services-session-45-results.json). 규칙 대체1건과 원문/경고를 보존했다. |
| AI 별도90초 | [실제45분 통과](validation/2026-11-30-ai-services-session-45-timeout90-results.json), 15회차·825요청·재시작/복원 각3회. 기본45초 통과로 바꾸지 않는다. |
| GitHub 새 복제본 | [이번 별도 실행](validation/2026-11-30-github-clone-results.json). 같은 PC의 새 폴더이며 새 물리 PC 설치가 아니다. |
| 추가 검사/실패 이력 | [검증 색인](VALIDATION_INDEX_2026-11-30.md): 실제11분 만료, e229 합성 DB 이전,26메뉴, 응답 유실/중복1회, 고객2 분리, 자체 화면/소스 검토. |

AI 모드 수는 API의 ai.mode 기록이며 모든 답변이 자유 생성이라는 뜻이 아니다. 조건·계산·원문은 서버 도구를 함께 사용한다. 독립 정확도 점수로 합산하지 않는다. 아래 순서로 이어간다.

1. 새 PC의 소스 지문과 규칙 데모/새 기능을 [직접 확인 순서](OTHER_PC_NEW_FEATURE_CHECKLIST.md)대로 실행하고 그 PC 결과를 따로 기록한다.
2. 준비된 실제 로컬 AI의 모델/실제 배치/응답 지연을 확인하고 기본45초 장시간 실패를 재현·개선한다. 90초 별도 통과로 해결 처리하지 않는다.
3. 독립 사람이 정답12후보를 검토한 뒤에만 별도 평가한다. 현재 실제STT 환경은 미준비이며 새 학습·다른 물리 PC/실은행 운영 검증은 미완료다.
4. 사용자 피드백에 따라 다음 기능을 정하고 구현/검증/인수인계를 갱신한다. 지난 오후1시 요청을 다른 날짜의 작업 마감으로 자동 연장하지 않는다.

첫 실행/기존 DB 복원/오류 대처의 상세 안내는 [다른 PC 안내](OTHER_PC_HANDOFF.md), 새 채팅 시작 문구는 [CONTINUE_PROMPT](../CONTINUE_PROMPT.md)다. 이전 로컬 ZIP은 게시 전 문서를 담은 보존본이다. GitHub 복제본/Download ZIP에는 로컬 SOURCE_MANIFEST가 없어도 정상이며 `source-fingerprint.cjs`의 앱 입력과 실제 실행으로 확인한다.
