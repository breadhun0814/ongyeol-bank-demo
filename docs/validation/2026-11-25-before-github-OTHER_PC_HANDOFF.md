# 다른 컴퓨터에서 실행하고 개발 이어가기 · 0.5

오후 3시 이후의 최신 후속 작업은 [복수 입출금계좌·납부·목표저축·만기 알림](EVERYDAY_BANKING.md)이다. 기존 연결 원장은 유지하며 `20261125_everyday`로 새 테이블을 추가한다. 새 네 기능의 채팅은 규칙 도구 경로이고, AI 모드에서도 같은 영속 승인 그래프를 사용하며 실제 모델 추론이라고 표시하지 않는다. 아래 오후 3시의 358개/39묶음·20분 검사는 이전 소스다. 현재 PC의 최신 통합 결과는 VALIDATION.md 맨 위를 따른다. 이전 전달 ZIP을 이 최신 소스로 혼동하지 않는다.

오후 3시 후속 소스는 상품·AI 상담, 카드·혜택, 계좌·즉시 이체 관리를 함께 확장했다. [예적금 12종과 상담](PRODUCT_BANKING.md), [카드 4종·할인/취소와 계좌/이체](CARD_ACCOUNT_SERVICES.md)를 확인한다. 오후 3시 전달 당시 통합은 Python 358개·실제 로컬 AI 포함 39묶음이며, 소스와 다른 물리 PC에서 아직 재실행한 기록은 아니다. 미리보기 DB나 모델이 전달 소스에 포함됐다고 가정하지 않는다.

2026-11-25 로컬 후속 작업은 `47d0226d3d3d33449f3f40eeafaab644e8dba8b1`에서 시작했다. 오후 1시 전달본에는 검토·의도 비교 도구, 기업 원문 근거 v1.1, 원장/AI 승인 백업·복원, 상담 입력 보존, 보고서 인쇄와 실행기 수정이 있다. 아직 GitHub에 올리지 않았으므로 이 안내가 포함된 전달 소스와 인수인계서를 먼저 확인한다. GitHub만 다시 복제하면 이 로컬 변경은 포함되지 않는다. 이번 Python 3.13.15 실행 기록과 이전 3.13.18 환경의 기록은 VALIDATION.md에서 날짜별로 구분한다. 미검토 후보와 정답 준비·평가는 [의도 평가 안내](INTENT_EVALUATION.md)를 따른다.

2026-11-24 GitHub 전달 체크포인트다. 저장소는 비공개이며 권한 있는 GitHub 계정으로 받아야 한다. 소스·합성 화면·평가 실패/결과·검증 기록을 포함한다. 이전 PC의 원장·세션·문의 첨부 원본·AI 캐시·모델·가상환경은 GitHub에 없다.

## 1. 복제와 현재 버전 확인

Git과 Python 3.13을 준비하고 PowerShell에서 실행한다. 아래 예는 새 작업 폴더에서 시작한다. 이미 저장소에 수정한 파일이 있다면 먼저 상태를 확인하고 보존한다.

```powershell
git clone https://github.com/breadhun0814/ongyeol-bank-demo.git
Set-Location .\ongyeol-bank-demo
git branch --show-current
git log -1 --oneline
git status --short
python --version
```

기준 브랜치는 `main`, 앱 버전은 package.json의 `0.5.0`이다. 이미 복제한 작업 폴더에 수정 사항이 없다면 `git pull --ff-only origin main`으로 갱신한다. 저장소 루트의 `CONTINUE_PROMPT.md`를 다음 작업자에게 전달한다. `AI_Banking_Codex_Prompt.md`는 전체 요구사항이며 현재 구현 범위와 남은 작업은 `HANDOFF.md`와 `PLAN.md`에서 확인한다.

로컬에서만 추가한 변경을 받았다면 소스 ZIP을 별도의 새 폴더에 푼다. ZIP의 `SOURCE_MANIFEST.json`에는 기준 커밋과 포함 파일별 SHA-256이 있다. ZIP으로 받은 폴더에는 Git 이력이 없으므로 위 Git 명령 대신 매니페스트에서 기준 커밋을 확인한다. 기존 개발 폴더에 ZIP을 덮어쓰지 않는다. 합성 데모를 먼저 시작하고, 기존 원장이 필요할 때만 아래 DB 이전 절차를 사용한다.

## 2. 먼저 모델 없이 실행

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:BANK_AI_MODE = 'off'
.\.venv\Scripts\python.exe -m backend
```

브라우저에서 `http://127.0.0.1:4173/`을 연다. Python 고정 의존성의 최소 버전은 3.12이며 2026-11-24 개발 PC의 3.13.18과 2026-11-25 현재 PC의 3.13.15에서 각각 확인했다. 첫 설치에는 인터넷이 필요하다. Git에는 `dist/`가 없지만 서버가 원본 index.html·app.js·style.css를 제공하므로 이 절차로 실행할 수 있다. 첫 실행은 새 `bank-api.sqlite`에 합성 계정을 만든다. 비밀번호는 모두 `demo-bank`이며 화면 역할 선택기가 입력한다.

`Start-Demo.ps1`도 가상환경 생성·설치와 서버 시작을 수행한다. 스크립트 실행이 제한된 환경에서는 아래처럼 해당 자식 프로세스에만 실행 정책을 지정한다. PC의 영구 실행 정책을 변경하지 않는다.

```powershell
$env:BANK_AI_MODE = 'off'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Start-Demo.ps1
```

`.env`는 자동으로 읽지 않는다. `.env.example`을 참고해 PowerShell `$env:`로 설정한다. 4173을 이미 사용하면 `$env:PORT = '4174'`처럼 변경하고 표시된 주소를 연다. 서버는 Ctrl+C로 종료한다.

## 3. 로컬 AI 사용

Ollama를 설치·실행하고 `ollama list`로 모델을 확인한다. 다음 두 모델이 없을 때만 내려받는다. 가중치는 GitHub에 들어 있지 않으며 설치 시간과 용량은 새 PC 환경에 따라 다르다.

```powershell
ollama list
ollama pull qwen3:4b
ollama pull qwen3-embedding:0.6b
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Start-LocalAI.ps1
```

기존 서버를 종료한 뒤 시작한다. 이 실행기는 local 모드를 지정한다. 유료 API 키·Docker가 필요하지 않다. 모델/서비스가 준비되지 않으면 앱은 규칙 대체와 사유를 표시하며 유료 API로 전환하지 않는다. AI 채팅의 처리 기록에서 실제 local 추론과 rules 경로를 구분한다. 자세한 시연·실패 기록은 `LOCAL_AI.md`를 따른다.

## 4. 개발 빌드와 검사

2026-11-24 로컬 재현에서 작업본의 추적 파일과 무시하지 않는 새 소스만 별도 폴더에 복사했다. Python 3.13.18, Node 24.22.3과 pnpm 11.25.0을 사용했고, 비어 있던 패키지 저장 폴더에 잠금 파일대로 Node 패키지 24개를 내려받았다. 그 시점 소스에서 원본 HTML 시연 11개, 빌드 후 기본 검사 26묶음, Python 184개가 통과했다. 이 검사는 같은 PC의 새 환경에서 진행했다. [검증 기록](../VALIDATION.md)

개발 PC에서는 Node 24.22.3·pnpm 11.25.0·Chrome을 사용했다. Node 24와 pnpm을 준비한 뒤 실행한다. pnpm이 없으면 Node의 npm으로 `npm install --global pnpm@11.25.0`을 실행할 수 있다.

```powershell
pnpm install --frozen-lockfile
pnpm run build
.\.venv\Scripts\python.exe -m pytest -q
$env:BANK_CHROME = 'C:\Program Files\Google\Chrome\Application\chrome.exe'
Remove-Item Env:BANK_URL -ErrorAction SilentlyContinue
node scripts/check-all.cjs
```

Chrome 경로가 다르면 실제 설치 경로를 지정한다. 생활 금융 후속 소스의 Windows 검사 구성은 기본 38묶음이며 모델 준비 후 `node scripts/check-all.cjs --local-ai`로 실제 AI 세 묶음을 더해 41묶음을 실행한다. Python은 384개다. 오후 1시 소스의 301개/35묶음, 오후 3시 소스의 358개/39묶음과 구분한다. Windows 전용 실행기 한 묶음은 다른 운영체제에서 제외된다. 실제 실행 결과는 전달 소스의 검사 출력을 따른다. 결과와 새 로그는 `test-results/`에 저장되며 Git에서 제외한다. 통합 검사는 별도 임시 DB를 사용한다.

개발 PC의 기존 결과는 `VALIDATION.md`와 `docs/validation/`에 보존했다. Python 161개·실제 AI 포함 27묶음, 업그레이드·새 가상환경·별도 빌드·Windows 시작기·프로세스 종료 복구 기록이 있다. 이것은 **다른 물리 PC의 설치나 독립 사용자의 수동 평가 결과가 아니다.** 로그의 옛 절대 경로는 측정 당시 위치이며 새 PC에서 그대로 실행할 경로가 아니다.

## 5. 기존 원장·대화를 함께 옮길 때만

2026-11-25 후속 소스에는 [오프라인 백업·새 경로 복원 도구](RUNTIME_BACKUP.md)가 있다. 해당 소스를 받았다면 서버를 종료하고 이 도구로 원장과 해당 AI 캐시를 함께 옮길 수 있다. 아래는 이전 버전이나 수동 이전 시의 절차다. 백업 ZIP은 소스 ZIP과 별도로 보관하고 GitHub에 올리지 않는다.

코드 개발만 이어갈 때는 새 합성 DB로 시작해도 된다. 이전 시연의 거래·세션·첨부·AI 승인까지 보존하려는 경우 다음 순서를 따른다. 이 자료는 GitHub에 올리지 않고 별도로 전달한다.

1. 이전 PC의 은행 서버를 종료한다. 사용한 `BANK_DB` 파일과 `ai-cache/`를 함께 백업한다. 실행 중인 SQLite/내장 Qdrant 폴더를 복사하지 않는다.
2. 새 PC에서도 서버를 종료한다. 백업 DB를 **기존 파일과 다른 경로**로 복사하고 `$env:BANK_DB`를 해당 파일로 지정한다. 다른 DB를 덮어쓰지 않는다.
3. AI 캐시는 `ai-cache/<DB 절대 경로의 SHA256 앞 16자리>/`에 있다. 아래 명령을 각 PC의 프로젝트 루트에서 실행하면 현재 `BANK_DB`에 대응하는 위치를 알 수 있다. 기본 DB를 사용했다면 BANK_DB가 비어 있어도 된다.

```powershell
$bankCacheKey = .\.venv\Scripts\python.exe -c "import os,hashlib; from pathlib import Path; print(hashlib.sha256(str(Path(os.environ.get('BANK_DB','bank-api.sqlite')).resolve()).encode()).hexdigest()[:16])"
Join-Path (Join-Path $PWD 'ai-cache') $bankCacheKey
```

4. 이전 PC에서 찾은 캐시 폴더의 **내용 전체**(checkpoints.sqlite·qdrant 등)를 새 PC에서 계산한 캐시 폴더에 복사한다. 새 대상 폴더가 이미 있으면 충돌 원인을 확인하고 합치거나 덮어쓰지 않는다. PC/폴더 경로가 달라지면 해시가 달라지므로 이전 이름 그대로만 복사해서는 AI 승인 복구에 충분하지 않다.
5. 새 DB와 캐시가 준비된 뒤 서버를 시작한다. Alembic이 스키마를 업그레이드한다. 이전 DB·캐시 백업은 그대로 보존하고 계좌 잔액·거래·대기 업무를 확인한다. 세션은 발급 뒤 24시간, 미리보기는 10분이므로 만료된 경우 다시 로그인하거나 새 승인을 받아야 한다. 모델 가중치는 별도로 준비한다.

같은 DB나 Qdrant를 여러 서버/워커가 동시에 열지 않는다. 내장 저장은 단일 서버 기준이며 원장과 AI 체크포인트를 하나의 파일처럼 취급하지 않는다. 데이터가 없는데 기억으로 이전 거래나 상담 원문을 다시 만들지 않는다.

이 전달 준비에서 같은 PC의 서로 다른 한글·공백 경로로 합성 DB와 기본 해시 캐시를 복사했다. 기존 세션·대기 LangGraph 승인을 복구하고, 승인 재시도에도 이체가 한 번만 반영되며 원본 DB가 유지되는 것을 확인했다. 결과는 `validation/path-relocation-results.json`이다. 물리적으로 다른 PC에서 설치·복구를 완료했다는 뜻은 아니다.

## 6. 다음 구현과 주의할 경계

현재 기능·권한·정수 원장·승인·멱등성은 `HANDOFF.md`, 남은 순서는 `PLAN.md`를 따른다. 현재 로컬 후속 변경에는 기업 배분 추천, 정기 적금, 공개 문서 개정에 따른 정정 안내와 실제 음성 전사·문의 구간 공유가 포함된다. 음성의 별도 학습 환경 및 검토·비교 단계는 [로컬 음성 문서](LOCAL_STT_NEXT.md)에 기록한다.

기존 14개 확장 문장은 보정에 사용한 개발 자료다. 사람 정답 검토 도구는 `human-review.html`이며 기본 정답은 비어 있다. 사람이 검토해도 이 자료를 독립 시험으로 다시 쓰지 않는다. 별도로 준비한 [새 합성 후보 JSON](../evaluation/intent-review-candidates-2026-11-24.json)은 같은 양식에서 불러올 수 있다. 후보 12개는 사람 검토와 시험 자료 확정 전이다. 최초 실패와 중간 결과를 보존하고 새 평가·학습 결과를 꾸며 쓰지 않는다. 앞으로 GitHub에 추가 업로드하거나 외부 배포할 때는 사용자의 해당 요청을 확인한다.
