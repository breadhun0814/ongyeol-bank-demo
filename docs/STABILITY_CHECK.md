# 합성 업무 안정성 검사

<!-- github-handoff-2026-11-30-start -->
## 2026-11-30 GitHub 인수인계 · GitHub 전달본

다른 PC의 시작점은 비공개 `breadhun0814/ongyeol-bank-demo`의 **main / `handoff-2026-11-30-banking`**, 앱 **0.5.0**이다. 이전 기준 `e229c3e9cd2c37971237613e886e59cc8c5ce8e8`에 추가 카드 해지·예적금 연결 변경·예약 상세/수정·전체 메뉴 검색/즐겨찾기/최근 이용을 포함했다. 최신 안내는 [GitHub 인수인계](GITHUB_HANDOFF_2026-11-30.md)와 [새 채팅 문구](../CONTINUE_PROMPT.md)다. 아래의 미게시/진행 중/이전 폴더 표기는 **당시 기록**이며 이 전달 안내가 우선한다.

앱 입력은 **251파일 `c97c98e7519bf59e2a689609826a190ca5b2416923a0c130f41d78bcd02b1dd0`**. 이 PC의 전체64묶음(Python721개 포함), 혼합135분·34회차·4,938요청·재시작11회/복원5회를 통과했다. 기본45초 AI 연속 검사는41.65분에 규칙 대체로 실패했고 별도90초 설정의45분 검사는 통과했다. 기본값은45초 그대로이며 두 결과를 합산하지 않는다. GitHub에서 새로 복제한 구현 커밋 `298e7af5a3656bb9b4f514685acc10c2fbd4cb96`의 실행을 직접 확인했다. [복제본 결과](validation/2026-11-30-github-clone-results.json). 같은 PC이며 기존 Python/Chrome/Ollama와 패키지 캐시를 재사용했다. 이 복제본에서 집중 Python91개·기본 시연12개·새 화면4종·재시작/복원2종·실제 로컬AI2종을 통과했다. 이는 앞선 전체64묶음과 별도이며 성적을 합산하지 않는다.

DB·세션/첨부·AI캐시·모델·가상환경·node_modules·dist는 전달하지 않는다. 원본 DB를 보존하고 런타임 이전은 [별도 백업/복원](RUNTIME_BACKUP.md)을 따른다. 다른 물리 PC 설치·실제STT·독립 사람 정답12후보·새학습/실은행 운영 검증은 미완료다. 추가 GitHub 업로드·외부 배포는 다음 사용자 요청에 따른다. 갱신: 2026-11-30 13:45:43 KST.

<!-- github-handoff-2026-11-30-end -->

## 2026-11-30 현재 입력의 새 기능 검사

현재 로컬 미게시 입력은 251파일 `c97c98e7519bf59e2a689609826a190ca5b2416923a0c130f41d78bcd02b1dd0`이다. 최신 완료/진행/실패는 [현재 추가 검사 상태](validation/2026-11-30-extended-checks-status.json)와 [개발 인수인계](DEVELOPMENT_2026-11-30.md)를 따른다. 아래 2026-11-27 성적과 합산하지 않는다. 기본45초 AI 검사는 실패했고 90초는 별도 설정이다([관찰과 범위](LOCAL_AI_TIMEOUT_2026-11-30.md)).

새 연결 계좌·예약 변경·카드 해지·메뉴 설정을 포함한 실행기 원본은 `docs/validation/2026-11-30-runner-*.cjs`에 보관했다. 저장소 루트에서 실행하며 이 고정 입력을 검사한다. 다른 소스 지문이면 중단한다. 검사 중 앱 코드를 바꾸지 않고, 기존 결과 파일을 덮어쓰지 않는 새 이름을 지정한다. 실제 AI 검사는 이미 준비된 Ollama 모델을 사용한다. `.env`를 자동 로드하거나 모델을 내려받지 않는다.

```powershell
Remove-Item Env:BANK_URL -ErrorAction SilentlyContinue
$env:BANK_PYTHON = (Resolve-Path .\.venv\Scripts\python.exe).Path
New-Item -ItemType Directory -Force -Path .\test-results | Out-Null

# 규칙 도구: 약4분마다 혼합 업무, 그 사이 조회, 은행 서버 재시작/오프라인 복원
node docs/validation/2026-11-30-runner-check-bank-services-soak-2026-11-30.cjs . 135 test-results/services-135-new.json

# 실제 모델: 기본값과 같은45초 설정, 로컬 모드가 대체되면 엄격한 기준에서 실패
$env:BANK_AI_TIMEOUT = '45'
node docs/validation/2026-11-30-runner-check-bank-ai-services-session-2026-11-30.cjs . 45 test-results/ai-default45-new.json

# 비교가 필요할 때 별도90초 설정으로 실행. 위 실패를 지우거나 대신하지 않는다.
$env:BANK_AI_TIMEOUT = '90'
node docs/validation/2026-11-30-runner-check-bank-ai-services-session-timeout90-2026-11-30.cjs . 45 test-results/ai-timeout90-new.json
```

이 명령의 환경 변수는 실행한 PowerShell 프로세스에 적용된다. 비교 후에는 원래 값으로 돌리고 사용자 미리보기 서버를 시작할 때 사용할 값을 직접 확인한다. 현재 설정으로 이미 실행 중인 서버의 제한 시간이 이 명령으로 바뀌지는 않는다. 기본값으로 새 서버를 실행하려면 `Remove-Item Env:BANK_AI_TIMEOUT -ErrorAction SilentlyContinue`를 사용한다.

각 검사는 소유한 새 임시 합성 DB와 캐시를 사용한다. 원본 사용자 DB를 지정하지 않는다. 실제 모델 검사는 상품 추천·비교·가입/원문 조회의 로컬 모드와 명시 연결 변경·예약 수정·카드 해지의 규칙 모드를 구분한다. 규칙 검사와 모델 검사의 요청 수/회차/시간을 합산하지 않는다. 실행기 SHA-256은 별도 전달 매니페스트로도 확인하며, 실행기 파일 이름이 바뀌어도 원래 바이트는 수정하지 않는다.

이 검사는 운영 부하 한계나 독립 사람 정답 정확도 평가가 아니다. 종료 시 `passed`, `finishedAt`, 실제 경과 시간, 시작/종료 지문, 개별 회차와 재시작/복원을 확인한다. 실패/중단/진행 기록도 보존한다. 새 PC의 결과는 이 PC 성적을 복사하지 않고 직접 기록한다.

## 이전 입력의 기록 · 2026-11-27

**2026-11-27 GitHub 전달:** main·`handoff-2026-11-27-daily`, 앱 0.5.0. 실행 입력 228파일 `196a787cd8d3efeab5be2bff4176998811a89a3efd6e4c2ee9e7a3e61a00ea8e`에서 600개/실제 AI 포함 56묶음·실제 AI 45분·혼합 거래 135분 통과. [최신 GitHub 인수인계](GITHUB_HANDOFF_2026-11-27.md)를 기준으로 새 PC에서 직접 실행한다. 아래의 미게시 로컬/ZIP 기록은 전달 전의 과거 상태다. DB·캐시·모델·의존성·dist는 제외한다.

<!-- current-2026-11-27-start -->
**2026-11-27 최신 로컬 기준:** 실행 입력 228파일 `196a787cd8d3efeab5be2bff4176998811a89a3efd6e4c2ee9e7a3e61a00ea8e`. 월 적금 상품 상담과 목표 자동모으기를 구분하는 후속 수정이다. Python 600개·실제 로컬 AI 포함 56묶음 통과. 최신 소스 135분 검사도 완료했다. 최신 소스 실제 AI 45분도 완료했다. 아래 593개·45분 모델 세션·180분/중간 ZIP은 수정 전 입력 기록이며 최신 소스 결과와 합산하지 않는다. GitHub 미게시·동일 PC 합성 QA다. 범위/영수증은 [HANDOFF.md](../HANDOFF.md) 맨 위를 따른다.

<!-- current-2026-11-27-end -->

## 최신 196a787c 소스의 재현 명령

먼저 README의 Python/Node 의존성을 준비하고 저장소 루트에서 실행한다. 아래 결과 이름이 이미 있다면 새 이름을 쓴다. 각 검사는 별도의 임시 합성 DB를 만들며 기존 미리보기 서버를 사용하지 않는다. 실제 AI 두 명령은 이미 설치한 Ollama 모델이 필요하고 새 모델을 받지 않는다. 장시간 검사는 필요한 검증 범위에 맞춰 실행하며, 이전 PC의 완료 영수증을 새 PC 실행 결과로 대신하지 않는다.

```powershell
Remove-Item Env:BANK_URL -ErrorAction SilentlyContinue
$env:BANK_PYTHON = (Resolve-Path .\.venv\Scripts\python.exe).Path
New-Item -ItemType Directory -Force -Path .\test-results | Out-Null

# 실제 모델 월 적금 표현 6종·목표 조회/승인/부정 구분
node docs/validation/2026-11-27-monthly-product-ai-runner.cjs . test-results/recheck-monthly-product-ai.json

# 실제 모델 45분: 월 적금 표현 순환·기존/신규 상품/카드·hybrid 근거·재시작/복원
node docs/validation/2026-11-27-latest-local-ai-session-45min-runner.cjs . test-results/recheck-local-ai-45min.json 45

# 규칙 모드 135분: 개인/기업/직원·예약·납부·목표·달력·백업 복원
$env:BANK_TEST_AI_MODE = 'off'
node scripts/check-soak.cjs --minutes 135 --interval-ms 2000 --mixed-advice --retail --everyday --goal-automatic --output test-results/recheck-mixed-135min.json
```

`status: passed`·`passed: true`·요청한 실제 경과 시간과 시작/종료 소스 지문을 함께 확인한다. `running` 스냅샷·중단·실패를 완료로 세지 않는다. 실행 입력이 달라지면 이전 성적을 새 소스에 붙이지 않는다. 월 적금 회귀는 6개월/월 20만 원 조건과 조회 무출금, 목표 설정의 별도 승인·취소·부정을 확인한다. 45분은 약 2분 간격의 합성 질문이며 운영 한계 부하나 독립 정답 정확도 평가가 아니다.

## 2026-11-27 정오 이전 소스 · 89264d03

실행 입력은 228파일 `89264d034add0a2077beb375b9d523c74c4fa1380cf25541b5d89ec415bf482c`다. 같은 PC의 기존 환경과 새 Python/Node 폴더에서 각각 593개·실제 로컬 AI 포함 56묶음을 통과했다. 아래 과거 소스의 장시간 결과와 합산하지 않는다.

새 `--goal-automatic`은 `--everyday`와 함께 사용한다. 기존 혼합 업무에 별도 목표의 월 자동모으기 6회·보관액 600원·일자별 달력 전체 집계·연결 업무의 활성 상태·모호한 EML 거절을 추가한다. 같은 날짜 실제 실행/예정 잔액과 목표 보관액이 일치해야 한다. 원래 수동 목표는 1원 모으기/꺼내기 후 보관액 0원, 별도 자동 목표는 600원으로 구분한다. 모델 미사용 규칙 검사다.

```powershell
Remove-Item Env:BANK_URL -ErrorAction SilentlyContinue
$env:BANK_TEST_AI_MODE = 'off'
node scripts/check-soak.cjs --minutes 180 --interval-ms 2000 --mixed-advice --retail --everyday --goal-automatic --output test-results/soak-goal-calendar-new.json
```

이 지문의 1분 예비 실행은 480요청과 실제 재시작/복원 3회를 통과했다([결과](validation/2026-11-27-goal-calendar-trial1min-results.json)). 이후 이 89264d03 지문의 180분은 35,054요청·재시작/복원 3회로 완료했다([이전 소스 결과](validation/2026-11-27-goal-calendar-180min-results.json)). 최신 196a787c의 별도 135분 성적과 합산하지 않는다. 첫 예비 실행은 검사 도구의 EML 요청 필드를 잘못 지정해 422로 실패했고 `payload`로 바로잡았다. 앱 코드를 이 실패로 수정하지 않았다.

별도 45분 실제 로컬 AI 세션은 약 2분 간격으로 개정 예금의 금리/정수 이자, 기존 보유 카드 v1과 신규 상품 v2 할인, hybrid 약관 원문을 질의한다. 은행 서버 재시작 2회 중 한 번은 CLI 백업/새 경로 복원이며 대기 중인 실제 모델의 승인을 1회만 처리한다. Ollama 서비스/모델 자체를 재시작하거나 새 가중치를 받는 검사가 아니다. 23회차·209요청·45분을 완료했다([실제 모델 세션 결과](validation/2026-11-27-local-ai-session-45min-results.json)). 독립 사람 정답·모델 정확도·운영 한계 부하 점수로 세지 않는다.

이전 버전 합성 원장의 대기 승인을 복원한 뒤 실제 660,009ms를 기다려 만료 거절·무출금·새 승인/중복 1회도 확인했다([결과](validation/2026-11-27-real-expiry-upgrade-results.json)). 이는 모의 날짜를 11분 옮긴 시험이 아니다. 정확한 최신 상태는 [VALIDATION.md](../VALIDATION.md) 맨 위를 따른다.

## 과거 전달 소스

2026-11-27 00:52 KST에 새벽 전달 소스의 실행 사본 `d5ff8a33`에서 **60분·11,645요청·재시작 및 복원 3회**가 통과했다. [새벽 전달 사본 결과](validation/2026-11-27-nightly-final-60min-results.json)

## 2026-11-26 재개 후 실행

| 실행 | 대상 | 확인 결과 |
| --- | --- | --- |
| 17:28 KST 시작, 180분 | 청구서 정정 이전의 별도 소스 사본 `8f80ea73` | 34,763요청·재시작 및 복원 3회 통과. [결과](validation/2026-11-26-soak-180min-results.json) |
| 19:22 KST 시작, 60분 | 청구서 정정·공개 문서 화면 포함 사본 `90b9304e` | 11,640요청·재시작 및 복원 3회 통과. [결과](validation/2026-11-26-soak-60min-results.json) |
| 20:09 KST 시작, 90분 | 짧은 약관 조회와 서버 원문 표시 포함 사본 `c034222f` | 17,422요청·재시작 및 복원 3회 통과. [결과](validation/2026-11-26-soak-90min-results.json) |
| 21:40 KST 시작, 19분 | 실제 AI 통합 52묶음을 통과한 최종 사본 `bbc385a6` | 3,757요청·재시작 및 복원 3회 통과. [결과](validation/2026-11-26-soak-final-19min-results.json) |

각 실행은 표에 기재한 소스 사본과 임시 원장을 사용한다. 13:34 KST 중단 기록의 103.431분과 요청 수는 재개 후 성적에 포함하지 않는다.

90분 사본과 20:33 KST 로컬 작업본의 지문 대상 파일을 바이트 단위로 대조했다. 차이는 이후 실제 AI 재시작·복원을 추가한 `scripts/check-ai-restart.cjs`, `scripts/check-runtime-backup.cjs`, 이를 묶는 `scripts/check-all.cjs` 세 파일이다. 90분 실행의 실제 전체 지문은 표에 표시한 사본의 지문을 사용한다.

2026-11-25 오후 3시 전달 소스는 `--mixed-advice --retail`의 **20분·3,776요청**을 **14:49:29 KST**에 통과했다. 입력은 178파일 `acdad15654b48573463ad680cce598b36be6137933a4bab60db2f49df4051dbb`로 전체 39묶음의 소스와 같다. 3회 재시작/오프라인 백업·한글 새 경로 복원, 할인 환급·메모 이체 각 8회, 기업 정산 12회, 다른 고객 조회 598회, 90일 예측/진행 3회와 만료 승인 재생성을 확인했다. [결과](validation/2026-11-25-retail-20min-final-results.json). 앞선 40분·7,513요청은 도중 소스 변경으로 최종 지문 검사가 실패했으며 [실패 기록](validation/2026-11-25-retail-40min-source-changed.json)을 통과로 세지 않는다. 아래 90분/30분은 이전 소스의 별도 성적이다.

빠른 전체 회귀는 `node scripts/check-all.cjs --local-ai`다. 별도 장시간 검사는 Node와 은행 Python 환경이 준비된 전용 터미널에서 다음처럼 실행한다. 실제 로컬 모델의 정확도나 운영 한계 부하를 측정하는 명령은 아니다.

전체 회귀의 `test-results/check-all-results.json`은 실행 시작과 종료의 `sourceFingerprint`, `finishedSourceFingerprint`와 두 값의 일치 여부인 `sourceMatches`를 보존한다. 실행 도중 소스가 달라지면 모든 하위 검사가 통과하더라도 전체 결과의 `passed`는 `false`다.

```powershell
Remove-Item Env:BANK_URL -ErrorAction SilentlyContinue
Remove-Item Env:BANK_TEST_AI_MODE -ErrorAction SilentlyContinue
node scripts/check-soak.cjs --minutes 2 --mixed-advice --output test-results/soak-new.json
```

상품·카드·계좌의 합성 흐름도 함께 실행하려면 `--retail`을 추가한다. 예: `node scripts/check-soak.cjs --minutes 20 --mixed-advice --retail --output test-results/soak-retail-new.json`. 상품 계산·납입 일정·관심상품 보존, 카드 즉시 할인·실제 출금·중복 취소 환급, 수취인 상세/메모 이체와 즉시 한도 거절을 기존 혼합 업무에 더한다. 메뉴와 실제 로컬 AI의 전체 검사는 별도의 통합 검사에서 수행한다.

`--everyday`는 선택 계좌 이체·알림, 목표저축과 가상 납부 원본·자동 승인·영수증도 확인한다. 세 범위를 포함한 180분 검사는 작업 중인 폴더의 소스를 별도 폴더에 복사해 아래처럼 실행한다. 기본 `.venv`를 사용할 수 없다면 현재 PC에서 실행 가능한 Python을 `BANK_PYTHON`에 지정한다.

```powershell
node scripts/check-soak.cjs --minutes 180 --interval-ms 2000 --mixed-advice --retail --everyday --output test-results/soak-180-new.json
```

완료 기록에서 `status`와 `passed`, 세 차례의 `restarts`, 시작·종료 소스 지문을 대조한다. 새 중간 기록은 `activeTestElapsedMs`로 실제 업무 시작 뒤 경과를 보여준다. 출력에 재시작이 기록돼 있어도 `running`이면 완료 건수에 포함하지 않는다.

`--minutes`는 0.1~180, 기본 2분이다. 기본 요청 간격은 2초이며 `--interval-ms`로 100~10000ms를 지정한다. 기존 결과 파일은 덮어쓰지 않는다. 새 `--output` 이름을 지정한다. 검사 중인 소스나 설정을 바꾸면 종료 시 지문이 달라져 실패로 기록한다. 코드뿐 아니라 실행기·Python 요구사항·Node 잠금 파일 등도 검사 입력에 포함한다. 전체 회귀와 장시간 검사는 같은 `source-fingerprint.cjs`를 사용한다. 생성된 `docs/validation/` 기록·전달 매니페스트·환경 폴더와 Markdown 설명은 동작 입력 지문에서 제외하고, 전달 매니페스트가 문서를 포함한 전체 파일을 따로 검증한다. Git이 없는 전달 소스에서도 동일한 동작 입력을 확인한다.

검사는 `BANK_DB` 설정과 분리한 새 임시 합성 원장과 자체 서버를 사용한다. 규칙 대체 모드이며 실제 모델 다운로드·학습을 수행하지 않는다. 개인 2명·기업·직원·관리자의 5개 시연 계정에서 조회를 함께 요청하고 다음을 확인한다.

- 이체와 카드 취소의 동시 중복 승인에 금액이 한 번만 반영되는지, 변경된 이전 미리보기의 확정을 거절하는지.
- 기업의 2개 청구서·입금·원문 근거·일괄 정산과 미배분 잔액이 일치하는지.
- `--mixed-advice`를 선택하면 과거 금액만 있는 원문을 거절하고, 과거/이번 금액이 함께 있는 원문에서 이번 배분액을 등록·정산하는지.
- 다른 개인 고객의 잔액과 거래 범위가 유지되는지.
- 정기 예금과 반복 이체가 있는 상태에서 90일 예정 잔액과 실제 모의 날짜 진행 결과가 일치하는지.
- 요청 완료 후 세 차례의 서버 재시작/오프라인 백업·새 한글 경로 복원에서 세션·거래·대기 승인이 유지되는지.
- 오래 기다린 승인의 상태 변경/만료를 확인하고 새 미리보기를 거쳐 확정한 뒤 재시도에도 한 번만 반영되는지.

요청별 지연 시간은 관측 기록이며 일정 간격의 작은 합성 요청이다. 개발 검사가 같은 PC에서 함께 실행될 수 있어 전용 환경의 성능 비교나 최대 처리량 결과로 사용하지 않는다. 종료 뒤 이번 실행이 소유한 서버·임시 원장·해시 캐시를 정리한다. 중간 결과도 `running` 또는 `failed` 상태로 보존하며 완료 전에는 통과로 표시하지 않는다.

새 실행은 서버 시작 전부터 결과 파일을 만든다. 업무를 실제로 검사하기 시작한 시각과 경과 시간을 중간 기록에서 확인할 수 있다. 갱신할 때는 새 임시 파일에 JSON을 쓴 뒤 결과 파일을 교체하며, 완료 시 시작·종료 소스 지문을 함께 기록한다.

2026-11-25에는 앞선 v1 원문/백업/상담 소스에서 90분·16,200요청을 통과했다. 이후 규칙 v1.1·인쇄·실행기·폴더 연결 보완을 합친 최종 소스는 과거/이번 배분액 혼합 30분·5,437요청을 12:46:18 KST에 통과했고, Python 301개·실제 로컬 AI 포함 35묶음도 통과했다. 두 장시간 검사 모두 세 차례 재시작/복원, 다른 고객 범위, 중복 반영 방지와 오래된 승인 재생성을 확인했지만 소스 시점은 서로 다르다. 실제 결과·시작 지문·최초 실패는 VALIDATION.md에 기록한다. 독립 사용자의 수동 평가, 실제 고객 자료, 실제 운영 부하·보안 검증과 실제 다른 물리 PC 복구는 남아 있다.
