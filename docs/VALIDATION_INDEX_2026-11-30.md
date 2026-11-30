# 2026-11-30 현재 입력 검증 기록 색인

<!-- github-handoff-2026-11-30-start -->
## 2026-11-30 GitHub 인수인계 · GitHub 전달본

다른 PC의 시작점은 비공개 `breadhun0814/ongyeol-bank-demo`의 **main / `handoff-2026-11-30-banking`**, 앱 **0.5.0**이다. 이전 기준 `e229c3e9cd2c37971237613e886e59cc8c5ce8e8`에 추가 카드 해지·예적금 연결 변경·예약 상세/수정·전체 메뉴 검색/즐겨찾기/최근 이용을 포함했다. 최신 안내는 [GitHub 인수인계](GITHUB_HANDOFF_2026-11-30.md)와 [새 채팅 문구](../CONTINUE_PROMPT.md)다. 아래의 미게시/진행 중/이전 폴더 표기는 **당시 기록**이며 이 전달 안내가 우선한다.

앱 입력은 **251파일 `c97c98e7519bf59e2a689609826a190ca5b2416923a0c130f41d78bcd02b1dd0`**. 이 PC의 전체64묶음(Python721개 포함), 혼합135분·34회차·4,938요청·재시작11회/복원5회를 통과했다. 기본45초 AI 연속 검사는41.65분에 규칙 대체로 실패했고 별도90초 설정의45분 검사는 통과했다. 기본값은45초 그대로이며 두 결과를 합산하지 않는다. GitHub에서 새로 복제한 구현 커밋 `298e7af5a3656bb9b4f514685acc10c2fbd4cb96`의 실행을 직접 확인했다. [복제본 결과](validation/2026-11-30-github-clone-results.json). 같은 PC이며 기존 Python/Chrome/Ollama와 패키지 캐시를 재사용했다. 이 복제본에서 집중 Python91개·기본 시연12개·새 화면4종·재시작/복원2종·실제 로컬AI2종을 통과했다. 이는 앞선 전체64묶음과 별도이며 성적을 합산하지 않는다.

DB·세션/첨부·AI캐시·모델·가상환경·node_modules·dist는 전달하지 않는다. 원본 DB를 보존하고 런타임 이전은 [별도 백업/복원](RUNTIME_BACKUP.md)을 따른다. 다른 물리 PC 설치·실제STT·독립 사람 정답12후보·새학습/실은행 운영 검증은 미완료다. 추가 GitHub 업로드·외부 배포는 다음 사용자 요청에 따른다. 갱신: 2026-11-30 13:45:43 KST.

<!-- github-handoff-2026-11-30-end -->

현재 앱 입력은 **251파일 `c97c98e7519bf59e2a689609826a190ca5b2416923a0c130f41d78bcd02b1dd0`**이다. 같은 Windows PC의 합성 개발 검사이며 기존 의존성/모델을 재사용했다. 다른 PC·다른 입력의 결과와 합산하지 않는다. 최신 작업 위치와 변경 범위는 [개발 인수인계](DEVELOPMENT_2026-11-30.md)를 먼저 읽는다.

## 전체와 새 기능

| 검사 | 결과 원본 | 범위 |
| --- | --- | --- |
| 현재 입력 전체 | [요약 영수증](validation/2026-11-30-navigation-final-receipt.json) / [64묶음 개별 상태](validation/2026-11-30-navigation-final-all-results.json) | 전체64묶음에 Python721개 실행과 실제 로컬 모델 검사가 포함된다. 시작/종료 지문이 같다. 두 숫자를 별도 실행 건수로 합산하지 않는다. |
| 실제 모델 묶음 | 위 개별 상태의 `local-ai`, `local-ai-extensions`, `local-ai-restart`, `local-ai-runtime-backup`, `product-ai`, `product-revision-ai`, `funding-ai` | 준비된 qwen3:4b·임베딩/검색을 사용한7묶음. 모든64묶음이 모델 평가라는 뜻은 아니다. |
| 전체 메뉴·예적금 연결·예약·카드 해지 화면 | [빌드 없는 사본 실행](validation/2026-11-30-navigation-buildless-results.json) | 원본 HTML/12개 기본 시연과 새 화면. 외부의 기존 Python/Chrome/Playwright/모델 재사용. 새 물리 PC 설치 검증은 아니다. |
| 이전 버전과 호환 | [실제 e229 합성 DB 백업/새 경로 복원](validation/2026-11-30-cross-version-services-results.json) | 실제 이전 버전 코드가 만든 합성 DB와 대기 승인을 현재 코드로 복원한다. 사용자 원본 DB는 조회하지 않았다. |
| 실제 승인 만료 | [11분 대기](validation/2026-11-30-real-expiry-services-results.json) | 시스템 시계/만료 필드를 강제로 바꾸지 않고660초 대기. 만료 거절·무출금·새 승인·재시작을 확인했다. |
| 화면 이동/응답 유실 | [26메뉴·4종 응답 유실](validation/2026-11-30-menu-journey-recovery-results.json) | 서버 처리 후 최초 응답을 끊고 재시도해 중복 변경/출금이 없는지 확인했다. |
| 고객 분리 | [고객2 업무와 고객1 보존](validation/2026-11-30-second-customer-services-results.json) | 새 업무·만기·원 결제 환급·설정 저장과 다른 고객 자산/설정 분리. 독립 보안 감사가 아니다. |

전체 결과의 `log` 경로는 실행 당시 `test-results/` 이름이다. 보관본은 이 폴더의 `2026-11-30-navigation-final-check-<id>.log`로 찾는다. 원래 JSON/실패 로그를 통과 내용으로 고쳐 쓰지 않는다. 금융 모의 날짜와 실제 승인 대기 시간도 구분한다.

## 장시간 실행과 AI 지연

| 검사 | 결과 | 해석 |
| --- | --- | --- |
| 규칙 혼합135분 | [개별 결과](validation/2026-11-30-services-soak-135-results.json) | 실제135.0014분·34회차·4,938요청, 재시작11회/오프라인 복원5회로 통과했다. 시작/종료 지문이 같다. 약4분 간격 업무와 중간 조회이며 운영 한계 부하 시험이 아니다. |
| 기본45초 AI 연속 | [실패 결과](validation/2026-11-30-ai-services-session-45-results.json) | 45분 계획 중41.65분에 규칙 대체가 발생해 엄격한 로컬 모드 기준에서 실패했다. |
| 별도90초 AI 연속 | [별도 결과](validation/2026-11-30-ai-services-session-45-timeout90-results.json) | 실제45.0017분·15회차·825요청, 재시작/복원 각3회로 통과했다. 검사 프로세스 설정만90초며 기본45초 검사를 대체하지 않는다. |
| 현재 집계 | [진행/통과/실패 상태](validation/2026-11-30-extended-checks-status.json) | 개별 원본을 참조하는 상태표다. 진행 중 스냅샷을 완료로 처리하지 않는다. |

AI 모드 수는 API 응답의 `ai.mode` 기록이다. 상품 조건·원문 인용·금액 계산은 서버 도구를 함께 사용한다. 명시 연결 변경/예약 수정/카드 해지는 로컬 선택 상태에서도 규칙이며, 이를 모델 추출 점수로 쓰지 않는다. [지연 관찰](LOCAL_AI_TIMEOUT_2026-11-30.md)에는 최초 CPU 배치와 이후 GPU/CPU 전환 관찰, 원인 미확정/단독 사용 미입증을 함께 남겼다. [재현 명령](STABILITY_CHECK.md)과 [실행기 보관본 대조](validation/2026-11-30-as-run-runner-integrity.json)를 참고한다.

## 전달과 남은 검증

| 확인 | 기록 | 한계 |
| --- | --- | --- |
| 자체 소스 검토 | [소스 검토](validation/2026-11-30-source-review.json) | 독립 코드 리뷰/운영 보안 감사가 아니다. |
| 저장 화면 확인 | [에이전트 화면 검토](validation/2026-11-30-agent-visual-review.json) | 세 화면의 관찰이다. 실제 사람/보조기술 사용성 평가는 미실행이다. |
| 문서 링크 | [현재 링크 검사](validation/2026-11-30-navigation-doc-link-audit.json) | 현재 Markdown 파일 링크. 외부 사이트/앵커/본문 코드 경로와 보관된 과거 문서 링크는 범위 밖이다. |
| 전달 대상 | [소스 파일 검사](validation/2026-11-30-navigation-source-delivery-audit.json) | Git 추적/미추적 비제외 파일의 런타임 경로와 일반 키 패턴만 검사한다. 모든 개인정보/비밀을 찾는 보안 감사는 아니다. |
| STT 준비 | [이번 PC 준비 상태](validation/2026-11-30-stt-readiness.json) | 문서에 적힌 경로/환경 변수 기준 미준비. PC 전체 모델 검색이나 실제 전사는 하지 않았다. |

앱 입력 지문은 Markdown·생성된 `docs/validation/` 등을 제외한다. 문서·보관 기록을 포함한 실제 전달 파일 바이트는 별도 소스 패키지의 `SOURCE_MANIFEST.json`으로 확인해야 한다. worktree의 `.git` 연결, 기존 DB/캐시·세션/업로드·모델·가상환경/설치 의존성을 소스 사본에 포함하지 않는다. 다음 PC에서는 [새 기능 확인 순서](OTHER_PC_NEW_FEATURE_CHECKLIST.md)를 직접 수행한다.

독립 사람이 검토한 정답12후보·실제 STT·새 학습·새 물리 PC 설치·실은행 운영 검증은 미완료다. 기본45초 장시간 실패 원인도 남은 작업이다. 같은 PC에서 소스를 복사/압축 해제한 확인으로 이 항목을 완료 처리하지 않는다.
