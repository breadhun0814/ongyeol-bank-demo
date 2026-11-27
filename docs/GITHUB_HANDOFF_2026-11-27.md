# GitHub 인수인계 · 2026-11-27

**비공개 저장소 breadhun0814/ongyeol-bank-demo · main · `handoff-2026-11-27-daily` · 앱 0.5.0**이 전달 기준이다. 구현 커밋은 `f88817aa9cf8c51b4afc779530dde701cd4fd667`이고 그 뒤 문서/전달 검증만 갱신한다. 이전 main 출발점은 `c6784c05dd5c60c5933c85dd0171181946c9a059`이다. 태그의 정확한 SHA는 `git rev-parse handoff-2026-11-27-daily^{commit}`으로 확인한다. 더 최신 main이 있으면 후속 변경을 보존한다. 외부 배포나 런타임 데이터 업로드는 포함하지 않는다.

## 먼저 읽기

1. [다른 PC 설치·복제·원장 보존·문제 해결](OTHER_PC_HANDOFF.md)
2. [현재 인수인계](../HANDOFF.md)와 [검증 범위](../VALIDATION.md)
3. [재개 순서](../PLAN.md)·[실행](../README.md)·[로컬 AI](../LOCAL_AI.md)
4. [새 채팅에 붙일 내용](../CONTINUE_PROMPT.md)

## 이번에 포함한 구현

| 기능 | 코드와 유지할 조건 |
| --- | --- |
| [매달 목표 자동모으기](GOAL_AUTOMATIC.md) | `backend/goal_automatic.py`, `goal_automatic_chat.py`, `goals.py`, `models.py`, 새 `20261127_goal_automatic.py` 마이그레이션. 선택 계좌·월 금액·첫 날짜·횟수를 별도 승인, 등록 무출금, 월말 원래 날짜 보정, 부족 회차 재시도 없음, 목표 잔여액까지만 이동, 목표 조건 변경 중지/재승인, 승인/실행 전체 이력 |
| [연결 업무·해지 전 점검](ACCOUNT_CONNECTIONS.md) | `backend/account_connections.py`, `checking.py`. 기본/잔액/출금 연결/기관/예적금/환급 카드/예약/반복/자동모으기 제한을 모두 설명. 실제 해지도 같은 판정 사용, 오래된 승인 409와 최신 안내, 해지 시 알림 중지/발생 이력 보존 |
| [예정 거래 달력](FINANCIAL_CALENDAR.md) | `backend/financial_calendar.py`, `financial_summary.py`, `recurring.py`. 현재 모의 월부터 다음 두 달, 50건 초과 전체 접근, 계좌별 잔액/부족 예상. 같은 날짜 순서는 만기 → 1회 예약 → 반복 → 적금 납입 → 납부 → 목표 자동모으기 |
| 월 적금 상품 상담 | `backend/everyday_chat.py`. 목표를 설명한 6개월/월 20만원 적금 추천·알려줘·보여줘·찾아줘를 실제 Qwen 상품 상담으로 연결. 목표 보관함 이자/명시 설정·취소·부정과 구분, 조회 무출금/가입 별도 승인 |
| 모호한 EML 거절 | `backend/business_records.py`, `tests/test_mail_integrity.py`. 중첩 본문 잘림·중복/충돌 선언·지원하지 않는 인코딩은 직접 복사 안내. 정상 한국어 본문 유지, 첨부 문구 제외, 기존 작성 내용/검토액/근거와 원장 보존 |
| 은행 화면 | `app.js`, `style.css`, 세 새 기능의 Chrome 검사. 모바일·글자 확대·키보드, 오래된 승인 폐기, 입력 보존·새 출금 계좌 명시 선택·이력 더 보기 초점 |

기존 개인/기업/직원/관리자, 입출금 최대 5개·납부·목표/만기 알림, 예적금 12종·체크카드 4종·개정/기존 계약 보존·출금 계좌/기관 연결·원본 근거·정산·문의/첨부 등도 유지한다. 명시 생활 금융 문장은 규칙 도구이며 일반 상품의 실제 모델 추출/RAG와 구분한다. 실제 은행·지로·문자/푸시를 연동한 서비스로 표시하지 않는다.

## 직접 검증한 입력과 결과

실행 입력 **228파일 `196a787cd8d3efeab5be2bff4176998811a89a3efd6e4c2ee9e7a3e61a00ea8e`**. 원본 앱/서버·설정·마이그레이션·고정 검사 입력 지문이다. Markdown·생성 검증 영수증은 별도 파일 해시로 확인한다. 문서 전달 갱신 때문에 같은 소스의 성적을 다시 만들지 않았다.

| 완료 | 범위와 원본 |
| --- | --- |
| Python 600개·통합 56묶음 | 실제 로컬 AI/임베딩/RAG·재시작/복원 7묶음 포함. 시작/종료 소스 일치. [영수증](validation/2026-11-27-monthly-product-final-receipt.json)·[전체](validation/2026-11-27-monthly-product-final-all-results.json) |
| 실제 AI 45분 | 23회차·255요청·은행 서버 재시작/복원 2회. 월 적금 표현 6종·기존/신규 상품/카드·hybrid 약관·각 대기 승인 중복 없는 처리. [결과](validation/2026-11-27-latest-local-ai-session-45min-results.json) |
| 혼합 거래 135분 | 4,042회차·26,337요청·은행 서버 재시작/복원 3회. 목표 자동모으기 6회/600원·선택 계좌·달력 예측과 실제 결과·고객 분리. [결과](validation/2026-11-27-monthly-product-135min-results.json) |
| 실제 Chrome 상품 흐름 | 390px 로컬 Qwen 상담 → 상품 상세/계산 → 승인 전 무출금 → 20만원 확정 가입 → 6회 계약 일정. [결과](validation/2026-11-27-monthly-product-ui-results.json) |
| 전달 전 로컬 소스 ZIP | 1,976파일+매니페스트 해시/새 경로 왕복, dist/Node 의존성 없는 원본 HTML 기본 시연 11개·새 기능 3개·실제 상품 상담/가입까지 확인. [ZIP 실행](validation/2026-11-27-local-final-zip-runtime.json)·[14:56 전달 확인](validation/2026-11-27-local-final-delivery.json) |

기존 Ollama `qwen3:4b`·`qwen3-embedding:0.6b`를 재사용했다. Python 3.13.15·Node 24.22.3·pnpm 11.25.0·Chrome, 같은 PC에서 앞서 설치한 격리 Python/별도 Node 폴더를 사용했다. Starlette/AnyIO 사용 중단 경고 1건은 남는다. 같은 PC의 합성 자동 개발 QA이며 독립 모델 정확도나 다른 물리 PC 설치 완료가 아니다.

수정 전 `89264d03`의 593개/56묶음·180분 35,054요청·45분 209요청·실제 11분 만료/기존 합성 원장 업그레이드·중간 ZIP은 그 입력의 별도 기록이다. 중간 `3d3feb51`의 135분은 중단했으며 running 스냅샷을 완료로 세지 않는다. [소스별 안정성·최신 재현 명령](STABILITY_CHECK.md)을 따른다.

## 다른 PC 실행과 데이터

기존 작업 폴더/Git 변경·원장·모델·캐시를 보존한다. 없으면 권한 있는 GitHub 계정으로 새 폴더에 clone하고 새 브랜치에서 시작한다. 먼저 Python 3.13(최소 3.12)으로 requirements를 설치해 규칙 데모를 직접 실행한다. Python이 원본 HTML/JS/CSS를 제공하므로 앱을 여는 데 Node나 dist는 필요하지 않다. 개발 검사는 Node 24·pnpm 11.25.0·Chrome을 준비하고 `pnpm install --frozen-lockfile`을 사용한다. 기존 `pnpm-workspace.yaml`의 esbuild 허용 설정을 읽도록 `--ignore-workspace`를 붙이지 않는다. `.env`는 자동으로 읽지 않으므로 환경값을 명시한다.

`node scripts/check-all.cjs`는 Windows 기준 규칙 49묶음이고, 준비된 Ollama가 있으면 `--local-ai`로 56묶음을 직접 확인한다. 모델이 없으면 규칙 대체 사유를 유지하고 기존 모델을 임의 재다운로드하거나 유료 API로 전환하지 않는다. 현재 PC의 미리보기는 `127.0.0.1:4181`, 새 PC 기본 실행은 `127.0.0.1:4173`이다. 이전 PC 프로세스가 새 PC에도 켜져 있다고 가정하지 않는다.

저장소에는 실행 DB·첨부·음성·대화/세션·AI 체크포인트/Qdrant·모델·.venv·node_modules·dist가 없다. 첫 실행은 새 합성 DB를 만들 수 있다. 데이터 이전이 필요하면 양쪽 서버를 종료하고 [RUNTIME_BACKUP.md](RUNTIME_BACKUP.md)로 원장+해당 캐시를 별도 백업/검증·없는 새 경로 복원한다. 기존 DB를 덮어쓰거나 캐시를 합치지 않고 런타임 ZIP을 GitHub에 넣지 않는다. 세션 24시간·미리보기 10분이 만료되면 다시 로그인/승인한다.

보호 원본은 내용 조회 없이 184,320바이트·SHA-256 `16bae3d5e0a816fa43c537545e7a98105691d8382a5803d6c299cb6d5a412d77`를 유지했다. 검증에 쓴 합성 원장/백업과 보호 원본을 구분한다. 15시 이전 로컬 ZIP은 같은 앱 소스의 이전 문서 상태이며 현재 GitHub 전달의 최신 문서와 혼동하지 않는다.

## 다음 재개 순서와 미완료

1. 새 PC 환경·AGENTS/Git 상태와 소스 지문, 규칙 실행·핵심 거래를 직접 확인하고 결과를 새 기록으로 남긴다.
2. 준비된 모델이 있으면 실제 로컬 AI도 직접 확인한다. 위 이전 PC 성적을 새 PC 성적으로 사용하지 않는다.
3. PLAN의 독립 사람 정답 12후보는 아직 미검토다. 검토가 준비되면 의도 기본/LoRA 비교를 진행하고 정답/점수를 임의 작성하지 않는다.
4. 실제 STT 재실행·새 학습·다른 물리 PC·운영 보안/부하·실은행 연동/배포는 미확인이다. 구현된 모의 알림을 실제 문자/푸시로 표현하지 않는다. 대출 상환 시나리오 비교는 기존 요구에서 제외했다.
5. 이번 GitHub 전달 이후 추가 업로드나 외부 배포는 사용자가 별도로 요청할 때 진행한다.

## 이번 전달의 복제 검증

실제 GitHub main을 **새 경로에 복제**한 `d4e82821e146482de6c7925551f98ea62f80ba55`에서 집중 Python **80개**, 원본 HTML 기본 시연 **11개**, 자동모으기·연결 점검·달력 **3개 Chrome 검사**, 실제 Qwen의 월 적금 표현 **6종**, 실제 상품 상담 → 계산 → 승인 전 무출금 → 20만원 확정 가입 → 6회 계약 일정을 확인했다. **총 7개 검사 묶음**을 완료했고 시작/종료 소스 지문이 위 228파일 입력과 일치한다. 이후 커밋은 이 문서/검증 기록만 추가하며 앱 코드는 바꾸지 않는다.

새 복제 폴더에는 처음에 `.venv`·node_modules·dist·DB가 없었다. 같은 Windows PC의 기존 격리 Python·별도 Node/Playwright·Chrome·Ollama를 외부 경로로 재사용한 자동 합성 검사이며, 새 의존성 설치나 다른 물리 PC 검증은 아니다. [새 복제본 결과](validation/2026-11-27-github-fresh-clone-complete-results.json)·[보존 영수증](validation/2026-11-27-github-fresh-clone-receipt.json)·[실제 가입 화면](validation/2026-11-27-github-fresh-clone-results-monthly-ui-approval.png).

첫 실행은 앞선 6개 검사를 통과한 뒤 외부 월 적금 UI 실행기의 상대 경로를 잘못 지정해 ENOENT로 멈췄다. [첫 실패 기록](validation/2026-11-27-github-fresh-clone-results.json)·[로그](validation/2026-11-27-github-fresh-clone.log)를 보존했다. 앱 코드는 변경하지 않고 절대 경로로 해당 UI 검사만 다시 실행해 통과했다. 첫 실행 자체를 전체 통과로 바꾸지 않았고, 완료 결과는 두 호출의 7개 검사를 합친 영수증으로 구분한다.
