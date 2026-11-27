# 온결은행 0.5.0 · 은행 기능과 포트폴리오 인수인계

비공개 저장소 `breadhun0814/ongyeol-bank-demo`의 `main`에서 이어간다. 기존 작업 폴더는 상태부터 확인한다. 새 PC의 실행·검사 결과는 이 PC의 기록과 구분한다.

## Windows에서 실행

```powershell
git clone https://github.com/breadhun0814/ongyeol-bank-demo.git
Set-Location ongyeol-bank-demo
git log -1 --oneline
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:BANK_DB = Join-Path $PWD 'bank-api.sqlite'
$env:BANK_AI_MODE = 'off'
.\.venv\Scripts\python.exe -m backend
```

- 기존 복제본이 있으면 먼저 `git status --short`를 확인한다. 로컬 작업을 보존한 뒤 깨끗한 `main`에서만 `git pull --ff-only origin main`을 실행한다.
- Python 3.13 권장, 최소 3.12. 시연 서버에서 [포트폴리오](http://127.0.0.1:4173/portfolio)와 [챗봇 데모](http://127.0.0.1:4173/?chat=1)를 연다. 포트 변경 시 URL의 포트도 바꾼다. 기본 실행은 루프백을 사용한다.
- 원본 HTML 실행에는 `dist`가 필요하지 않다. 프런트엔드 빌드와 자동 검사는 Node 24, pnpm 11.25.0, Chrome을 준비하고 `pnpm install --frozen-lockfile` 및 `pnpm build`를 실행한다.
- 실제 로컬 AI는 `ollama list`로 `qwen3:4b`, `qwen3-embedding:0.6b`를 확인한 뒤 서버를 멈추고 `BANK_AI_MODE=auto`로 다시 시작한다. 채팅의 **응답 방식**에서 로컬 AI 상태를 확인한다. 누락된 모델의 설치와 캐시 이전 절차는 [다른 PC에서 이어가기](OTHER_PC_HANDOFF.md)와 [로컬 AI 설정](../LOCAL_AI.md)을 참고한다. `.env`는 자동으로 읽지 않는다.

## 챗봇 시연

| 업무 | 화면과 질문 |
|---|---|
| 계좌 개설 | **개인 고객 → 계좌 → 입출금계좌 관리**. `입출금계좌 “생활비 통장” 개설해줘`로 미리보기와 승인을 확인한다. |
| 내부 이체·입출금 확인증 | 개인 고객 2의 시연 계좌번호를 확인하고 개인 고객으로 돌아간다. **이체 → 즉시 이체 → 온결은행 내부 이체**에서 송금한다. `이번 달 내부 이체 송금 내역 보여줘` 다음 `지난달은?`을 입력한다. 고객 2에서는 `최근 내부 이체 입금 확인증 보여줘`로 수취 기록을 연다. |
| 예약·반복 이체 | **이체 → 1회 예약 → 계좌번호로 예약·반복 이체**. 내부 수취인을 회비로 저장한 뒤 `매달 25일에 즐겨찾기 “회비”로 5만 원 보내줘`로 일정 미리보기를 확인한다. 관리자 모의 시계는 합성 원장에서만 진행한다. |
| 복수 카드 | **카드 → 추가 체크카드 관리**에서 교통카드를 발급하고 `교통카드만 잠가줘`로 그 카드만 잠긴 것을 확인한다. `내 카드 목록 보여줘`로 카드별 설정을 조회한다. |
| 결제 이의제기·환급 | **카드 → 가상 결제 체험 → 이 결제에 이의제기**. 시연 직원이 배정된 건을 결제 이상 의심으로 검토하고 환급을 별도로 승인한다. 개인 고객으로 돌아와 `이의제기 환급됐어`라고 묻는다. |
| 신규 수취인 보호·보안 센터 | **전체 → 설정**에서 보호를 켠 뒤 `즐겨찾기 “회비” 수취인 확인`을 요청한다. 수정한 즐겨찾기는 다시 확인한다. 같은 화면의 보안 센터에서 개별·전체 세션 종료를 체험한다. |
| 기업 정산·약관 | 기업 담당자로 전환해 `D-101 D-102 정산 미리보기`를 요청한다. 개인 고객에서는 `예약 이체 실패 약관을 설명해줘`로 검색 근거를 확인한다. |

원장·권한·승인은 서버에서 처리한다. 로컬 모델 추론을 거치는 상담과 명시적 문장을 서버 규칙으로 처리하는 업무를 구분한다.

## 검증과 다음 PC의 확인

이 PC에서 업로드 대상 소스의 Python 630개, 실제 로컬 AI 포함 통합 58묶음을 통과했다. Git 스테이지 별도 추출본에서도 빌드와 실행 DB 없이 기본 Chrome 시연 12개와 모바일 은행 시연을 확인했다. 기존 단계의 10분 반복 검사 2,348요청에는 내부 이체 30회와 재시작·복원 3회가 포함된다. 포트폴리오 개편은 Chrome 320·390·768·1440px에서 검증했다. [검증 기록](../VALIDATION.md)과 [통합 검사 결과](validation/banking-portfolio-handoff-results.json)를 참고한다.

```powershell
$env:BANK_PYTHON = (Resolve-Path '.\.venv\Scripts\python.exe').Path
pnpm test
pnpm test:all-local-ai
```

두 번째 명령은 Ollama와 모델이 준비된 경우 실행한다. 이 검사는 동일 PC의 합성 개발 QA 범위다. 다른 PC 설치, 독립적 모델 평가, 실은행 연결과 운영 부하는 별도로 확인해야 한다.

## 데이터 이전

Git에는 실행 DB, 대화·세션, 첨부·음성, 모델, AI 체크포인트/Qdrant, 의존성, 빌드 결과가 포함되지 않는다. 기존 데이터가 필요하면 양쪽 서버를 종료하고 [런타임 백업·복원](RUNTIME_BACKUP.md)으로 원장과 해당 캐시를 함께 이전한다. 폴더별 실행 상태와 Git 변경을 먼저 확인하고 기존 원장은 보존한다.
