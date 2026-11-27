# 2026-11-27 로컬 검증 기록 · GitHub 전달 전

**이 문서는 15시 이전 로컬 소스 ZIP/검증 상태의 역사 기록이다.** 현재 다른 PC 재개는 [GitHub 인수인계](GITHUB_HANDOFF_2026-11-27.md)와 [설치 안내](OTHER_PC_HANDOFF.md)를 따른다. 아래 미게시/미커밋 표현은 당시 상태이며 오늘 전달 태그와 혼동하지 않는다.

이 문서가 오늘 로컬 변경의 짧은 시작점이다. 앱 0.5.0, 브랜치 `codex/continuation-2026-11-27`, GitHub main 출발점 `c6784c0`. **오늘 변경은 미커밋·미게시이며 추가 업로드나 외부 배포는 하지 않았다.** main 복제만으로 오늘 변경을 얻었다고 가정하지 않는다.

## 포함한 기능

- [매달 목표 자동모으기](GOAL_AUTOMATIC.md): 선택 계좌·시작일·회차·월말 보정·별도 승인, 부족 회차 건너뛰기, 목표 잔여액까지만 이동, 조건 변경 중지/재승인, 승인/실행 이력과 예측.
- [계좌 연결 업무·해지 전 점검](ACCOUNT_CONNECTIONS.md): 해지 제한 사유 전체와 연결 관리 링크, 알림 중지 안내, 오래된 해지 승인 폐기와 최신 연결 재확인.
- [예정 거래 달력](FINANCIAL_CALENDAR.md): 현재 모의 월부터 다음 두 달, 날짜별 전체 회차·계좌별 예정 잔액·부족 예상, 조회 무출금, 키보드·모바일·글자 확대.
- EML의 잘린/모호한 본문·중복 선언·지원하지 않는 전송 인코딩을 거절하고 작성 내용/검토액/근거 보존.
- 월 저축 목표를 설명한 적금 추천/알려줘/보여줘/찾아줘가 자동모으기 설정 안내로 잘못 분류되던 문제 수정. 실제 상품 상담과 규칙 목표 도구를 구분하고 별도 승인 경계를 유지.

## 최신 실행 입력과 직접 검사

228파일 `196a787cd8d3efeab5be2bff4176998811a89a3efd6e4c2ee9e7a3e61a00ea8e`. Markdown·생성 영수증은 실행 입력 지문에서 제외하며 소스 ZIP의 전체 파일 SHA-256 매니페스트로 별도 확인한다.

**최신 수정본 전체 통과:** 12:24:05 KST, Python **600개·실제 로컬 AI 포함 56묶음**. [영수증](validation/2026-11-27-monthly-product-final-receipt.json)·[전체 결과](validation/2026-11-27-monthly-product-final-all-results.json).

**최신 수정본 135분 완료:** 14:29:56 KST, 26,337요청·4,042회차·은행 서버 재시작/복원 3회, 시작/종료 소스 일치. [결과](validation/2026-11-27-monthly-product-135min-results.json).

**최신 수정본 실제 AI 45분 완료:** 13:06:06 KST, 23회차·255요청·은행 서버 재시작/백업 복원 2회. 월 적금 표현 6종을 번갈아 질의하고 목표 보관함 조회와 구분했다. 기존/신규 예금 조건·카드 할인·hybrid 약관·각 대기 승인의 중복 없는 처리도 확인했다. 시작/종료 소스 일치. [결과](validation/2026-11-27-latest-local-ai-session-45min-results.json).

모바일 Chrome의 실제 모델 상담 → 상품 상세/계산 → 승인 전 무출금 → 별도 20만 원 가입 → 6회 계약 일정을 통과했다([결과](validation/2026-11-27-monthly-product-ui-results.json)). 합성 원장과 자동 검사이며 실제 은행 거래나 사용자 수동 완주는 아니다.

## 이전 기록과 구분

정오 이전 `89264d03`의 593개/56묶음·새 의존성 환경·원본 화면 60조합·기존 합성 원장 업그레이드·실제 11분 만료·45분 모델 세션은 당시 입력 결과다. 수정 전 `89264d03`의 180분도 35,054요청·재시작/복원 3회로 완료했다([이전 소스 결과](validation/2026-11-27-goal-calendar-180min-results.json)). 중간 `3d3feb51`은 597개/56묶음을 통과했으나 알려줘/보여줘 문제를 발견해 추가 수정했다. 그 소스의 135분 검사는 중단했고 raw running 스냅샷을 완료로 세지 않는다. 이전 성적을 현재 소스의 결과로 바꾸지 않는다.

## 다른 PC에서 시작

최종 로컬 소스 묶음 이름은 `ongyeol-bank-0.5.0-2026-11-27-local-final.zip`이다. ZIP 옆의 `.json`·`.roundtrip.json`·`.runtime.json`은 각각 묶음 해시·파일 왕복·같은 PC 원본 실행의 별도 영수증이다. ZIP 내부 `SOURCE_MANIFEST.json`으로 전체 파일을 검증한다. 이 자료는 GitHub 게시물이 아니다.

1. [OTHER_PC_HANDOFF.md](OTHER_PC_HANDOFF.md)의 설치/소스 ZIP 검증·원장 보존 절차를 따른다. Git 복제본·ZIP·기존 수정과 DB를 덮어쓰지 않는다.
2. [CONTINUE_PROMPT.md](../CONTINUE_PROMPT.md)를 새 채팅에 붙이고 [HANDOFF.md](../HANDOFF.md)·[VALIDATION.md](../VALIDATION.md) 맨 위의 현재 기준을 확인한다.
3. Python 원본 HTML 규칙 데모부터 실행한다. 개발 검사는 `node scripts/check-all.cjs`, 준비된 기존 Ollama가 있으면 `--local-ai`를 붙인다. 모델을 임의 재다운로드하지 않는다.
4. 이번 PC의 직접 결과를 이전 영수증과 따로 기록한다. 미검토 독립 사람 정답 12후보·실제 STT 재실행·새 학습·다른 물리 PC·운영 부하/실은행 연동을 완료로 표시하지 않는다. [PLAN.md](../PLAN.md)의 미완료 항목을 따른다.

현재 합성 미리보기: http://127.0.0.1:4181/ · 새 PC 기본 포트는 README 절차에 따른다. 실행 DB·첨부·AI 체크포인트·Qdrant·모델·가상환경·Node 패키지·dist는 소스 전달에 넣지 않는다. 데이터 이전이 필요할 때는 서버를 종료하고 [RUNTIME_BACKUP.md](RUNTIME_BACKUP.md)에 따라 별도 런타임 ZIP을 사용한다.
