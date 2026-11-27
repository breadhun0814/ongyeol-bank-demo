# GitHub 인수인계 기준 · 2026-11-26

**이 문서는 11월 26일 전달 태그의 역사 기록이다.** 이후 `main`의 `c6784c0`에 청구서 정정·송금 원문·EML 검증과 별도 안정성 검사가 추가됐다. 현재 재개 기준은 [HANDOFF.md](../HANDOFF.md)·[실행 안내](OTHER_PC_HANDOFF.md) 최상단이며, 아래의 495개/중단한 103분을 현재 main의 최종 결과로 혼동하지 않는다.

비공개 저장소 **breadhun0814/ongyeol-bank-demo**, **main**, 앱 **0.5.0**, 전달 태그 **handoff-2026-11-26-accounts-bills**가 기준이다. 태그의 정확한 SHA는 `git rev-parse handoff-2026-11-26-accounts-bills^{commit}`으로 확인한다. main이 그보다 앞서 있으면 후속 변경을 보존한다. 11월 26일 후속 시작점은 `19b2e007ee8dcd3129eee966bb9ae7afa8bc9b0a`이며 11월 25일 태그/예전 ZIP으로 새 작업을 덮어쓰지 않는다.

## 다른 PC에서 읽는 순서

1. [복제·설치·실행·데이터 이전·문제 해결](OTHER_PC_HANDOFF.md)
2. [현재 구현과 정확한 중단 상태](../HANDOFF.md)
3. [완료/실패·검증 범위·입력 지문](../VALIDATION.md)
4. [재개 순서와 사람/운영 미검증](../PLAN.md)
5. [새 채팅에 붙여 넣는 내용](../CONTINUE_PROMPT.md)

## 포함한 기능과 코드 지도

| 범위 | 안내 | 주요 구현 |
|---|---|---|
| 상품 금리/조건의 오늘·미래 개정, 판매 중지, 예약 취소, 기존 계약 보존 | [상품 조건 개정](PRODUCT_REVISIONS.md) | `backend/product_revisions.py`, `product_revision_schemas.py`, `products.py`, `card_products.py` |
| 예약/반복·저장 업무/양식의 출금 계좌, 업무별 기본 연결, 원 카드 환급/예적금 지급 계좌 | [출금 계좌](AUTOMATIC_ACCOUNTS.md) | `checking.py`, `recurring.py`, `work_plans.py`, `funding_accounts.py`, `savings.py`, `cards.py`, `financial_summary.py`, `ledger.py` |
| 가상 기관 연결·고객번호/월 중복 방지·CSV/합성 원본·동의/철회·자동 예약·전체 원본 이력 | [가상 납부](BILL_CONNECTIONS.md) | `bill_connections.py`, `bill_sources.py`, `bill_connection_schemas.py`, `bill_connections_chat.py`, `bill_payments.py` |
| 선택 계좌의 실제 출금 알림·해지 전 선언/자동 중지·발생 당시 계좌 보존 | [계좌별 알림](ACCOUNT_ALERTS.md) | `alerts.py`, `checking.py`, `domain.py`, `cards.py`, `savings.py` |
| 은행 UI·모바일 메뉴·100/200% 글자 크기·키보드·새 원본 이력 화면 | [확대 검사](validation/2026-11-26-scale-confirmed-readability.json) | `app.js`, `style.css` |

이전 상품몰 12종·체크카드 4종·계좌/이체·기업 정산/원문 근거·문의/첨부·목표/만기 알림도 포함한다. 실제 금융망/기관·메일·지로 호출은 없다. 서버의 소유권/정수 계산·최신 상태·별도 승인·중복 방지와 과거 계약/확인증 보존을 유지한다. 명시 계좌/새 생활/기관 문장은 rules 도구이며 일반 상품의 실제 모델 추출·임베딩/RAG와 구분한다.

## 현재 PC에서 실제 확인한 것

- Windows, Python 3.13.15, Node 24.22.3, pnpm 11.25.0, Chrome, 기존 Ollama 모델을 재사용했다. 새 모델 다운로드/학습·다른 물리 PC 설치가 아니다.
- **Python 495개·실제 로컬 AI 포함 50묶음**, 종료 코드 0. 입력 **215파일 `e9341ff6430e017b71ed1a6dc70c69f65a5186f686f7d81316a63433e84da846`**의 시작/완료 바이트가 같다. [전체/원본 보존 영수증](validation/2026-11-26-scale-sealed-validated-inputs.json), [전체 로그](validation/2026-11-26-scale-sealed-runner.log).
- **13화면/104개 크기 조합·키보드**와 [새 한글 경로 원본 HTML 50개/7묶음](validation/2026-11-26-scale-sealed-fresh-source.json)이 통과했다. 원본 경로/설정 파일 HTTP 접근 404도 확인했다. 자동 조작/일부 이미지 확인이며 독립 사용성/접근성 인증이 아니다.
- **180분 검사는 미완료다.** 사용자 중단 시 마지막 저장 **103.431분·20,021요청·2회 재시작/복원**이다. [중단 영수증](validation/2026-11-26-user-stopped-receipt.json)을 따른다. 별도 전체 회귀의 개별 3회 재시작 테스트들은 통과했지만, 이를 중단한 장시간 실행의 세 번째 재시작으로 합산하지 않는다.
- 실제 앱 모델은 `qwen3:4b`, 임베딩은 `qwen3-embedding:0.6b`다. 모델/처리 근거와 첫 실패는 VALIDATION.md의 소스별 절을 따른다. 개발 시나리오를 독립 정확도로 쓰지 않는다. 기존 Starlette/AnyIO 경고 1건이 남는다.

새 PC에서는 `node scripts/check-all.cjs`부터 직접 실행하고 모델이 준비된 경우 `--local-ai`를 붙인다. Node 없이 Python의 원본 화면도 실행할 수 있다. 선택적인 장시간 검사는 아래처럼 **새 출력 파일**로 실행한다.

```powershell
node scripts/check-soak.cjs --minutes 180 --interval-ms 2000 --mixed-advice --retail --everyday --output test-results/other-pc-soak-new.json
```

## 게시 전 Git 추출 검증

코드/인수인계 커밋 `cf9fd9258ca6087116748652f65cbf545aac59cd`의 새 Git 작업 폴더에서 **1,429파일 바이트/입력 지문 일치**와 원본 화면 Chrome 3묶음을 확인했다. [실제 영수증](validation/2026-11-26-git-checkout.json)을 따른다. 전달 마무리 커밋은 이 영수증·문서만 추가하며 동작 입력은 같다. 새 의존성/다른 물리 PC 설치나 중단한 180분 완료로 표현하지 않는다.

## GitHub에 넣지 않은 것과 데이터 이전

실행 SQLite 원장, 세션·대화·첨부·음성, AI 체크포인트/Qdrant·모델 가중치, `.venv`·`node_modules`·`dist`·비밀 설정·런타임 ZIP은 제외했다. 검증 자료는 임시 합성 DB에서 생성했다. 보호 원본은 내용 조회 없이 184,320바이트·SHA-256 `16bae3d5e0a816fa43c537545e7a98105691d8382a5803d6c299cb6d5a412d77`를 보존했다.

코드만 이어가면 새 합성 DB를 사용한다. 기존 실행 상태를 옮기려면 양쪽 서버를 중지하고 [런타임 백업](RUNTIME_BACKUP.md)으로 원장+그 절대 경로의 캐시를 별도 검증/새 경로 복원한다. 덮어쓰기·합치기·잠금 우회를 하지 않는다. 세션 24시간/미리보기 10분 만료 후에는 새 로그인/승인이 필요하다. 다른 PC에 모델과 의존성이 이미 있다고 가정하지 않는다.

## 다음 작업

사용자가 작업을 중단했으므로 이번 전달에서 새 기능을 더하지 않는다. 재개 시 현재 Git/AGENTS.md·변경·DB를 보존하고 규칙 데모→실제 로컬 AI→PLAN.md 순서로 검증한다. 미완료 180분 검사를 필요 시 새로 실행한다. 독립 사람 정답 12후보와 모델/LoRA 비교, 실제 STT 재실행·다른 물리 PC·운영 보안/부하·실은행 및 기관 정정 프로토콜은 별도 미완료다. 정답/점수를 대신 만들지 않는다. 이번 전달 이후 추가 업로드/외부 배포는 사용자의 다음 요청을 따른다.
