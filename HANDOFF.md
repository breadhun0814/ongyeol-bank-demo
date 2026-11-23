# 온결은행 개발 인수인계

## 다른 PC에서 시작

1. 비공개 저장소에 접근할 수 있는 동일 GitHub 계정으로 로그인한다.
2. PowerShell에서 다음 명령을 실행한다. Node.js 24를 사용한다.

```powershell
git clone https://github.com/breadhun0814/ongyeol-bank-demo.git
Set-Location ongyeol-bank-demo
node server.mjs
```

3. 브라우저에서 http://127.0.0.1:4173/ 을 연다. 첫 실행은 시연 데이터를 자동 생성한다. React 빌드, 샘플 초기화, Playwright 검사와 5분 시연은 [README](README.md)를 따른다.
4. 새 Codex 작업에서 이 저장소를 열고 [원본 요구사항](AI_Banking_Codex_Prompt.md), 이 문서, [PLAN](PLAN.md) 순서로 읽은 다음 다음 개발 항목을 구현한다.

## 현재 상태

- `server.mjs`는 Node.js 내장 SQLite, 역할별 API, 업무 원장, 미리보기·확정, 모의 시계와 대화를 관리한다.
- `main.tsx`와 Vite는 React 화면 뼈대를 제공한다. 현재 업무 화면은 `app.js`를 사용하고, 빌드 없이도 기본 HTML로 실행된다.
- `policy.mjs`는 거래일을 기준으로 가상 약관 버전을 선택한다. `evaluate-policy.mjs`의 합성 키워드 평가 Recall@3는 4/5였다.
- 개인 가상 이체·예약·문의·정정·서류, 기업 입금 대조·보고서, 직원 답변, 관리자 데이터 반영, 역할별 채팅 기록을 시연할 수 있다.
- 최근 TypeScript 검사, Vite 빌드와 Chrome 검사 11개가 통과했다. 최신 검사에서는 임시 SQLite와 실제 서버 핸들러를 브라우저 요청에 직접 연결했다.
- 데이터는 데모 역할별 단일 합성 고객을 사용한다. 시연 중 생성된 SQLite 및 패키지 설치 결과는 새 PC에서 재생성한다.

## 다음 개발 순서

1. FastAPI·Pydantic·SQLAlchemy·Alembic으로 API와 데이터 모델을 이전한다. 기존 `smoke.cjs` 계약을 유지하면서 고객·기업 소유권과 문의 배정, 영속적 멱등성 키를 도입한다.
2. Qdrant와 임베딩, 한국어 실제 모델 및 LangChain·LangGraph를 연결한다. 권한 검사와 원장 확정은 서버에 두고, 모델 미설정 시 규칙 기반 데모를 유지한다.
3. 복합 업무·양식, 정산 규칙 편집과 수정 이력, 반복 이체, 계좌·카드·상품의 나머지 기능, 실제 STT를 완료한다.
4. 템플릿 계열별 합성 학습·평가 데이터를 나누고, LoRA와 키워드·벡터·하이브리드 검색을 실행해 결과와 실패 사례를 기록한다.

후속 Codex 시작 문장 예시

> 저장소의 AI_Banking_Codex_Prompt.md, HANDOFF.md, README.md를 읽고 현재 검증된 화면과 API 동작을 보존하면서 남은 항목을 구현해. 변경 후 빌드와 smoke.cjs를 실행하고, 실제로 실행한 검사와 남은 항목을 기록해.
