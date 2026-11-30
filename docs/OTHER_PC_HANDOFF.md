# 다른 컴퓨터에서 이어가기 · GitHub 2026-11-30

<!-- public-portfolio-2026-11-30-start -->
## 2026-11-30 공개 포트폴리오 게시

사용자 요청으로 저장소를 **Public**으로 전환했다. [온결은행 포트폴리오](https://breadhun0814.github.io/ongyeol-bank-demo/)에서 소개·기능·화면·기술 설계·검증 범위와 독립된 챗봇 체험을 제공한다. 배포 소스는 **`gh-pages`** 브랜치, 사이트 최신 디자인 커밋은 `659266d3d4e490afcdc527441338ba9540ced4f5`다. **main은 원본 은행 앱 개발**, gh-pages는 정적 공개 페이지다. 아래 비공개/미게시 표기는 당시 기록이며 현재 공개 상태는 이 안내가 우선한다.

기본 체험은 다운로드 없는 **규칙 기반**이다. 선택한 방문자만 WebGPU용 **Qwen2.5 1.5B**를 내려받아 실제 모델 설명을 사용한다. 가중치 약869MB·추가 실행 파일/메모리가 필요하며, 부정확한 답변/기기 제한을 표시한다. 실제 거래가 아닌 합성 데이터 시연이며 상품 조건·가상 거래 확정은 별도 규칙으로 처리한다. 실제 DB·세션·첨부·키·모델 가중치를 사이트나 Git에 넣지 않는다.

공개 이력의 일반 키/런타임 파일 검사, 새 시연 핵심14개 검사, 320/390px 화면, 실제 로컬/공개 HTTPS 브라우저 추론을 확인했다. 게시 리소스11개가 Git blob과 일치했다. 같은 PC의 검사이며 독립 모델 정확도/모든 기기 호환성을 보장하지 않는다. [공개 페이지 운영·다음 작업](PUBLIC_PORTFOLIO_2026-11-30.md)을 먼저 읽고 기존 은행 앱의 721개/64묶음·AI45초 지연 결과와 합산하지 않는다.

<!-- public-portfolio-2026-11-30-end -->

<!-- github-handoff-2026-11-30-start -->
## 2026-11-30 GitHub 인수인계 · GitHub 전달본

다른 PC의 시작점은 비공개 `breadhun0814/ongyeol-bank-demo`의 **main / `handoff-2026-11-30-banking`**, 앱 **0.5.0**이다. 이전 기준 `e229c3e9cd2c37971237613e886e59cc8c5ce8e8`에 추가 카드 해지·예적금 연결 변경·예약 상세/수정·전체 메뉴 검색/즐겨찾기/최근 이용을 포함했다. 최신 안내는 [GitHub 인수인계](GITHUB_HANDOFF_2026-11-30.md)와 [새 채팅 문구](../CONTINUE_PROMPT.md)다. 아래의 미게시/진행 중/이전 폴더 표기는 **당시 기록**이며 이 전달 안내가 우선한다.

앱 입력은 **251파일 `c97c98e7519bf59e2a689609826a190ca5b2416923a0c130f41d78bcd02b1dd0`**. 이 PC의 전체64묶음(Python721개 포함), 혼합135분·34회차·4,938요청·재시작11회/복원5회를 통과했다. 기본45초 AI 연속 검사는41.65분에 규칙 대체로 실패했고 별도90초 설정의45분 검사는 통과했다. 기본값은45초 그대로이며 두 결과를 합산하지 않는다. GitHub에서 새로 복제한 구현 커밋 `298e7af5a3656bb9b4f514685acc10c2fbd4cb96`의 실행을 직접 확인했다. [복제본 결과](validation/2026-11-30-github-clone-results.json). 같은 PC이며 기존 Python/Chrome/Ollama와 패키지 캐시를 재사용했다. 이 복제본에서 집중 Python91개·기본 시연12개·새 화면4종·재시작/복원2종·실제 로컬AI2종을 통과했다. 이는 앞선 전체64묶음과 별도이며 성적을 합산하지 않는다.

DB·세션/첨부·AI캐시·모델·가상환경·node_modules·dist는 전달하지 않는다. 원본 DB를 보존하고 런타임 이전은 [별도 백업/복원](RUNTIME_BACKUP.md)을 따른다. 다른 물리 PC 설치·실제STT·독립 사람 정답12후보·새학습/실은행 운영 검증은 미완료다. 추가 GitHub 업로드·외부 배포는 다음 사용자 요청에 따른다. 갱신: 2026-11-30 13:45:43 KST.

<!-- github-handoff-2026-11-30-end -->

<!-- active-development-2026-11-30-start -->
**2026-11-30 현재 개발:** `work/ongyeol-bank-navigation-2026-11-30` / `codex/banking-navigation-2026-11-30`, 로컬 미게시. 카드 해지·예적금 연결 변경·예약 상세/수정·전체 메뉴 개선을 포함한다. 입력 251파일 `c97c98e7519bf59e2a689609826a190ca5b2416923a0c130f41d78bcd02b1dd0`. 현재 입력 전체 **Python 721개·실제 AI 포함 64묶음**을 직접 통과했다. [현재 결과](validation/2026-11-30-navigation-final-receipt.json). [로컬 AI 지연 기록](LOCAL_AI_TIMEOUT_2026-11-30.md): 기본45초의 연속 검사는 41.65분에 규칙 대체가 발생해 실패했다. 별도90초 재검사와 구분하고 기본값 통과로 표시하지 않는다. 별도90초 설정의 실제45분은 통과했다. [최신 개발 인수인계](DEVELOPMENT_2026-11-30.md)를 먼저 읽는다. 아래는 이전 입력 기록이다.

<!-- active-development-2026-11-30-end -->

<!-- services-2026-11-30-start -->
**2026-11-30 오후 후속:** 현재 `work/ongyeol-bank-services-2026-11-30` / `codex/savings-service-2026-11-30`에서 예·적금 연결 계좌 변경을 구현 중이다. 카드 해지 변경을 포함하며 로컬 미게시다. 현재 244파일 `63a4de3b0c7410b08f311b3b16a7de0e4fc686b14216b5d09bc70cd46aa11e4d`. 현재 입력의 전체 회귀는 **진행 중**이다. 앞선 645개/59묶음이나 중간 입력 성적을 현재 입력의 전체 완료 성적으로 옮겨 쓰지 않는다. [이번 후속 인수인계](SERVICES_HANDOFF_2026-11-30.md)를 먼저 읽는다. 아래 이전 결과와 구분한다.

<!-- services-2026-11-30-end -->

<!-- continuation-2026-11-30-start -->
**2026-11-30 로컬 후속:** main `e229c3e`를 보존해 이어갔고, 이 PC에서 기준 630개/58묶음을 직접 통과했다. 별도 브랜치 `codex/extra-card-closure-2026-11-30`의 추가 카드 해지는 아직 미게시다. 현재 240파일 `7d339b0461afceaf837562b921cebfd07c57345c549a2b9ae2d8f7e0ebf77a8d`. 최신 645개/실제 AI 포함 59묶음도 통과했다. [이번 재개 인수인계](CONTINUATION_2026-11-30.md)를 먼저 읽고 아래 과거 성적/태그와 구분한다.

11월 27일 전달 태그/로컬 ZIP은 이후 은행 기능과 이번 카드 해지보다 이전 소스다. 최신 main/로컬 수정을 과거 ZIP으로 덮어쓰지 않는다.

<!-- continuation-2026-11-30-end -->

현재 전달 기준은 **비공개 저장소 main · 앱 0.5.0**이다. 최신 은행 업무, 직접 체험 순서와 검증 범위는 [은행 기능·포트폴리오 인수인계](BANKING_PORTFOLIO_HANDOFF.md)를 먼저 읽는다. `handoff-2026-11-27-daily` 태그와 [이전 전달 기록](GITHUB_HANDOFF_2026-11-27.md)은 이전 소스의 재현에 사용한다.

아래 ZIP 안내와 이전 검사 기록은 당시 전달본의 범위다. 새 PC에서 실행한 결과는 이전 PC의 기록과 구분한다.

새 채팅에 붙일 내용은 [CONTINUE_PROMPT.md](../CONTINUE_PROMPT.md)를 따른다. 아래는 Windows PowerShell 기준이다.

## ZIP을 받은 경우

GitHub 복제가 권장 경로다. 이전에 받은 로컬 소스 ZIP을 쓸 경우 **없는 새 폴더**에 풀고 그 폴더에서 시작한다. 로컬 소스 ZIP에는 `.git`·실행 DB·모델·의존성·`dist`가 없다. 15시 이전 로컬 ZIP은 앱 소스는 같지만 인수인계 문구가 전달 전 상태다. GitHub Code → Download ZIP에는 `.git`과 `SOURCE_MANIFEST.json`이 없는 것이 정상이다. GitHub ZIP은 오늘 전달 태그/소스 지문과 아래 직접 실행으로 확인하며, 다음 매니페스트 명령은 로컬 소스 ZIP에만 적용한다. 아래 명령으로 `SOURCE_MANIFEST.json`에 기록한 모든 파일의 크기/해시를 확인할 수 있다. Git 복제본에 매니페스트가 없는 것은 정상이며 이 명령은 소스 ZIP용이다.

```powershell
@'
import hashlib, json
from pathlib import Path
root = Path.cwd().resolve()
manifest = json.loads((root / 'SOURCE_MANIFEST.json').read_text(encoding='utf-8'))
for item in manifest['files']:
    source = (root / item['path']).resolve()
    assert source.is_relative_to(root) and source.is_file(), item['path']
    data = source.read_bytes()
    assert len(data) == item.get('size', item.get('bytes')), item['path']
    assert hashlib.sha256(data).hexdigest() == item['sha256'], item['path']
print('PASS', len(manifest['files']), manifest['sourceFingerprint']['value'])
'@ | python -
```

실행은 아래 2절부터 진행한다. Git 개발 이력이 필요하면 권한 있는 원본 저장소를 별도 경로에 복제해 현재 전달 소스와 비교한다. 기존 Git 작업 폴더/DB를 ZIP으로 덮어쓰거나 `.git`이 없는 ZIP 폴더에서 바로 `git switch`가 된다고 가정하지 않는다. 새 PC의 직접 실행 결과를 기존 영수증과 구분해 기록한다.

## 1. 준비와 복제

Git과 Python 3.13을 준비한다. 최소 Python은 3.12이며 11월 27일 현재 PC의 새 가상환경은 기존 시스템 Python 3.13.15를 사용했다. 이전 환경의 3.13.18 기록과 구분한다. 화면을 먼저 실행하는 데 Node·GPU·유료 API 키는 필요하지 않다. 개발 빌드와 화면 자동 검사를 하려면 Node 24·pnpm 11.25.0·Chrome이 추가로 필요하다. 첫 의존성 설치와 모델 다운로드에는 인터넷이 필요하다.

```powershell
git clone https://github.com/breadhun0814/ongyeol-bank-demo.git
Set-Location .\ongyeol-bank-demo
git status --short
git log -1 --oneline
python --version
```

비공개 저장소 권한이 있는 본인 GitHub 계정으로 인증한다. 404·권한 오류라면 계정과 저장소 접근 권한을 먼저 확인하며 공개 저장소로 바꾸지 않는다. 기존 작업 폴더가 있으면 `git status`부터 확인하고 수정/미추적 파일을 보존한다. 깨끗한 기존 복제본만 `git pull --ff-only origin main`으로 갱신한다. 충돌하거나 다른 PC에서 수정한 파일이 있으면 덮어쓰지 말고 별도 폴더에 복제해 비교한다.

개발은 새 브랜치에서 한다. 아래 이름이 이미 있으면 새 이름을 고른다.

```powershell
git switch -c codex/continue-other-pc
```

main이 태그보다 앞서 있으면 후속 변경을 보존한다. 태그 시점만 별도로 재현할 때는 새 폴더/브랜치를 사용한다. 코드가 없는 예전 로컬 ZIP을 최신 main 위에 덮어쓰지 않는다.

## 2. 규칙 기반으로 먼저 실행

기존 DB가 있다면 시작 전에 [백업·새 경로 복원](RUNTIME_BACKUP.md)을 읽고 원본을 보존한다. 새 복제본에는 실행 DB가 없으며 첫 시작에 합성 DB를 만든다. 이전 DB를 삭제하거나 초기 시연 데이터로 덮어쓰지 않는다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:BANK_DB = Join-Path $PWD 'bank-api.sqlite'
$env:BANK_AI_MODE = 'off'
$env:PORT = '4173'
.\.venv\Scripts\python.exe -m backend
```

`http://127.0.0.1:4173/portfolio`에서 포트폴리오, `http://127.0.0.1:4173/`에서 데모를 연다. `dist/`가 없어도 `index.html`·`app.js`·`style.css`를 직접 제공한다. 역할 선택기에서 개인/개인2·기업/기업2·직원/직원2·관리자를 전환한다. 시연 비밀번호는 모두 `demo-bank`이며 UI가 입력한다. 서버 종료는 Ctrl+C다. 4173이 사용 중이면 시작 전 `$env:PORT='4174'`로 바꾸며 다른 서비스는 종료하지 않는다.

실행기 대안은 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Start-Demo.ps1`이다. 영구 실행 정책을 바꾸지 않는다. `.env`는 자동으로 읽지 않으므로 `.env.example`을 참고해 필요한 `$env:`를 설정한다. 이 PC의 4181 합성 미리보기와 옛 절대 경로는 새 PC의 실행 주소/경로가 아니다.

이미 만든 별도 Python 가상환경을 쓸 때는 실행기 호출 전에 `$env:BANK_PYTHON = (Resolve-Path '.\다른-가상환경\Scripts\python.exe').Path`처럼 실행 파일을 지정한다. 옮겨 온 `.venv`가 이전 PC의 Python을 가리키면 새 PC에서 만든 환경을 지정한다.

## 3. 기존 생활 금융 기능 확인

홈 상단의 **입출금계좌 관리 → 납부 → 목표저축 → 만기 알림**을 연다.

1. 계좌를 0원으로 추가하고 연결 계좌에서 소액을 옮긴다. 확정 전 무출금·양쪽 잔액·전체 합계·계좌별 내역/증명서를 확인한다.
2. 가상 청구서 3종을 명시적으로 불러와 선택 계좌에서 납부한다. 예약은 관리자의 모의 날짜 진행으로 실행하며 잔액 부족 실패 후 자동 재시도하지 않는다.
3. 목표를 0원으로 만들고 모으기·꺼내기를 확인한다. 보관액을 입출금 잔액이나 전체 자산에 중복 집계하지 않는다.
4. 예적금 가입 뒤 만기 30/7/1일 전 설정과 모의 날짜의 도달 기록을 확인한다. 문자·푸시나 실제 시계의 예약 실행이 아니다.
5. 목표 상세에서 매달 자동모으기의 계좌·금액·날짜·횟수를 별도로 승인한다. 월말·잔액 부족·목표 잔여액·목표 조건 변경 중지와 재승인·전체 이력을 확인한다.
6. 입출금계좌 내역의 연결 업무에서 해지 제한 전체와 관리 화면 이동, 다른 탭의 새 예약 뒤 오래된 해지 승인 거절/최신 안내를 확인한다.
7. 전체 메뉴의 예정 거래 달력에서 현재 모의 월과 다음 두 달, 같은 날짜 전체 회차·계좌별 잔액 부족·목표 보관액 예측을 확인한다. 조회 자체는 돈을 이동하지 않는다.

기본 계좌는 새 수동 업무의 초기 선택에 쓰이며 이미 승인한 일정·기존 계약·업무별 출금 연결을 바꾸지 않는다. [출금 계좌 연결](AUTOMATIC_ACCOUNTS.md)은 다음 카드 결제/새 가입·예약·반복의 업무별 기본값을 설정하며 기존 계약·예약·환급은 원 계좌를 유지한다. [맞춤 알림](ACCOUNT_ALERTS.md)은 대상 계좌를 별도로 선택한다. [납부 기관 연결](BILL_CONNECTIONS.md)에서 가상 기관·CSV 원본·자동 예약 동의/철회·전체 원본 이력을 확인한다. 상세·채팅 문장은 [생활 금융 안내](EVERYDAY_BANKING.md), 상품 12종·카드 4종은 [상품](PRODUCT_BANKING.md)·[카드/이체](CARD_ACCOUNT_SERVICES.md)를 따른다.

## 4. 무료 로컬 AI

기존 은행 서버를 종료하고 Ollama 서비스를 실행한다. 준비된 모델이 있으면 다시 내려받지 않는다. 없는 모델만 아래 `pull`로 준비한다.

```powershell
ollama list
ollama pull qwen3:4b
ollama pull qwen3-embedding:0.6b
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Start-LocalAI.ps1
```

Ollama 서비스와 모델이 이미 준비돼 있다면 CLI 없는 PATH에서도 실행기를 사용할 수 있다. 명시적으로 모델 받기를 요청하지 않으면 실행기가 임의 다운로드하지 않는다. 모델이 없거나 서비스에 연결되지 않으면 규칙 대체와 사유를 표시한다. 실제 local 추론·rules·서버 계산을 처리 기록에서 구분한다. 계좌·납부·목표·만기 알림과 연결 확인·달력의 명시 문장은 AI 선택 시에도 rules 도구 경로와 영속 승인 그래프이며 모델 추출로 표시하지 않는다.

유료 API 키·Docker는 필요하지 않다. 모델 가중치·GPU 설치·실제 STT·LoRA 학습은 GitHub 복제로 준비되지 않는다. 실제 음성과 학습은 [별도 STT 안내](LOCAL_STT_NEXT.md)를 따른다. 독립 의도 평가 후보 12개는 미검토이며 [평가 절차](INTENT_EVALUATION.md)에 따라 사람이 정답을 확정하기 전 점수를 만들지 않는다.

## 5. 개발 빌드와 검증

Node·pnpm·Chrome을 준비한 뒤 별도 터미널의 저장소 루트에서 실행한다. pnpm이 없으면 `npm install --global pnpm@11.25.0`으로 준비할 수 있다.

```powershell
pnpm install --frozen-lockfile
pnpm run build
$env:BANK_CHROME = 'C:\Program Files\Google\Chrome\Application\chrome.exe'
Remove-Item Env:BANK_URL -ErrorAction SilentlyContinue
Remove-Item Env:BANK_TEST_AI_MODE -ErrorAction SilentlyContinue
node scripts/check-all.cjs
```

pnpm 11.25.0은 저장소의 `pnpm-workspace.yaml`에서 Vite에 필요한 `esbuild` 빌드만 허용한다. 새 설치에서 `ERR_PNPM_IGNORED_BUILDS`가 나오면 이 설정 파일을 최신 소스와 함께 가져왔는지 확인한다. 저장소에 이미 있는 설정이다. 설치할 때 `--ignore-workspace`를 붙이면 이 설정을 읽지 않으므로 위의 기본 명령을 그대로 사용한다.


Chrome 설치 경로가 다르면 실제 경로를 지정한다. **11월 27일 현재 로컬 소스**는 Windows 기본 49묶음·Python 593개, `--local-ai`는 실제 모델/임베딩 7묶음을 더해 56묶음이다. 같은 PC의 기존 환경과 새 의존성 환경을 모두 확인했다. 아래 수치는 과거 소스별 기록이다. **11월 25일 게시 소스**의 Windows 기본 구성은 38묶음·Python 384개이며 `node scripts/check-all.cjs --local-ai`는 실제 모델 회귀 3묶음을 더해 41묶음이다. **11월 26일 계좌별 알림까지 포함한 로컬 소스**는 기본 45묶음·Python 495개, `--local-ai`를 붙이면 실제 모델 5묶음을 더해 50묶음이다. 앞선 상품 개정 403개/43묶음·출금 연결 446개/47묶음·기관 482개/49묶음은 각 이전 소스의 기록이다. 실제 실행 여부와 소스별 결과는 VALIDATION.md를 확인한다. Windows 실행기 검사는 다른 운영체제에서 제외한다. 각 검사는 자체 임시 합성 DB를 사용하며 `test-results/check-all-results.json`과 개별 로그를 만든다. 사용자 DB를 초기화해 검사하지 않는다.

특정 새 기능만 확인할 때는 `.\.venv\Scripts\python.exe -m pytest -q tests/test_checking.py tests/test_everyday_finance.py`, `node tests/everyday-ui.cjs`, `node scripts/check-everyday-restart.cjs`를 쓴다. 재시작 검사는 실제 서버 3회와 CLI 백업·한글 새 경로 복원을 포함한다.

11월 26일 이전 로컬 작업본의 20:41 KST 기록은 **Python 514개와 실제 로컬 AI 포함 52묶음**이다. 이 작업본에서 로컬 채팅·임베딩 모델과 공통 테스트 환경이 준비됐다면 아래 두 검사만 실행할 수 있다. 각 검사가 사용하는 원장은 별도로 생성한 합성 DB다.

```powershell
node scripts/check-ai-restart.cjs --local-ai
node scripts/check-runtime-backup.cjs --local-ai
```

빌드 없는 원본 화면 검사는 별도 폴더에 설치된 `@playwright/test` 패키지 경로를 `BANK_PLAYWRIGHT`에 지정해 실행할 수 있다. 전체 검사는 TypeScript 및 Vite 실행에도 저장소 의존성이 필요하므로 잠금 파일대로 설치한다. 최신 로컬 변경의 소스 지문과 결과는 [검증 기록](../VALIDATION.md)을 참고한다.

현재 PC의 최종 통과·실패·사용 모델·실행 환경과 새 PC의 직접 실행 결과를 구분해 기록한다. 같은 PC의 새 체크아웃/새 가상환경 검사는 다른 물리 PC 설치 완료나 독립 사용자 평가가 아니다. [검증 기록](../VALIDATION.md)을 읽고 실제 출력으로 결과를 갱신한다.

## 6. 기존 DB·대화까지 옮길 때만

코드만 개발할 때는 새 합성 DB로 충분하다. 잔액·거래·문의·첨부·음성·AI 대기 승인까지 옮길 때는 양쪽 서버를 종료하고 [오프라인 백업 절차](RUNTIME_BACKUP.md)를 따른다.

```powershell
# 이전 PC: 실제 사용한 DB 경로를 지정하고 서버를 먼저 종료
.\.venv\Scripts\python.exe scripts/runtime-backup.py create --database .\bank-api.sqlite --output .\transfer.ongyeol-runtime.zip --confirm-stopped
.\.venv\Scripts\python.exe scripts/runtime-backup.py verify --input .\transfer.ongyeol-runtime.zip
```

실행 데이터 ZIP을 소스와 별도로 안전하게 전달한다. 암호화하지 않은 개인정보일 수 있으므로 GitHub에 올리지 않는다. 새 PC에서도 서버를 시작하기 전에 아직 없는 DB 경로로 복원한다.

```powershell
New-Item -ItemType Directory -Path .\restored-demo
.\.venv\Scripts\python.exe scripts/runtime-backup.py verify --input .\transfer.ongyeol-runtime.zip
.\.venv\Scripts\python.exe scripts/runtime-backup.py restore --input .\transfer.ongyeol-runtime.zip --database .\restored-demo\bank-api.sqlite
$env:BANK_DB = (Resolve-Path .\restored-demo\bank-api.sqlite).Path
$env:BANK_AI_MODE = 'off'
.\.venv\Scripts\python.exe -m backend
```

기존 DB/캐시와 합치거나 덮어쓰지 않는다. 도구가 새 절대 경로의 해시 캐시로 체크포인트·Qdrant를 복원한다. 서버 시작 시 필요한 Alembic 업그레이드를 수행한다. 원본 백업은 보존한다. 내장 저장은 한 DB당 단일 서버다. `.lock` 파일을 지워 잠금을 우회하지 않는다. 세션 24시간·미리보기 10분의 만료는 연장되지 않으므로 만료 시 다시 로그인/재승인한다. NTFS 등 하드 링크를 지원하는 로컬 경로를 사용한다.

## 7. 자주 막히는 경우

| 상황 | 확인할 것 |
|---|---|
| GitHub 404·복제 실패 | 비공개 저장소 권한이 있는 본인 계정인지 확인 |
| `python` 없음/설치 실패 | Python 3.13과 실제 경로·인터넷·설치 로그 확인. 이전 PC의 가상환경을 복사해 재사용하지 않음 |
| 주소가 열리지 않음 | 서버 터미널 오류·표시된 포트 확인. 다른 프로세스가 쓰는 포트는 새 포트로 변경 |
| 모델 없이 AI가 규칙으로 나옴 | 먼저 정상 대체인지 처리 사유 확인. Ollama 서비스·모델 이름·기능 확인 |
| 새 메뉴가 안 보임 | 현재 Git 커밋과 브라우저 새로고침 확인. 오래된 `dist/`를 쓰면 `pnpm run build`로 재빌드 |
| 원장/캐시 사용 중 | 해당 DB의 기존 서버를 정상 종료. 잠금 파일·DB를 삭제하지 않음 |
| 이전 승인이 거절됨 | 만료·잔액·설정·계약 버전 변경 여부 확인 후 새 미리보기로 재승인 |
| 화면 검사가 실행되지 않음 | pnpm 잠금 설치·Chrome 실제 경로·BANK_URL 해제 확인 |

다음 작업은 [PLAN.md](../PLAN.md)를 따른다. 운영 보안·부하·독립 사람 검토·다른 물리 PC 설치와 실은행 연동을 완료했다고 가정하지 않는다. 새 PC에서 받은 소스를 보존하고 별도 브랜치에서 수정한다. 향후 추가 GitHub 업로드·외부 배포는 그때 사용자의 요청을 확인한다.
