# 2026-11-26 로컬 첫 실패 발췌

## 야간 청구서 정정 화면 검사

`test-results/2026-11-26-correction-refresh-chrome.log`에서는 새로운 합성 청구서 3건을 등록한 뒤에도 기존 필터의 3건 합계를 기다려 중단됐다.

```text
locator.waitFor: Timeout 15000ms exceeded.
  - waiting for getByText('청구서 1 / 3건', { exact: true }) to be visible
```

`test-results/2026-11-26-correction-lost-response-chrome.log`에서는 정정 입력 메뉴와 이력의 문구가 같아 검사 선택자가 두 곳에 일치했다.

```text
    1) <summary>청구서 정정</summary>
    2) <strong>청구서 정정</strong>
```

각각 실제 합성 청구서 수와 정정 메뉴 선택자를 반영한 뒤 다시 실행해 통과했다.

합성 데이터로 수행한 각 첫 실행의 오류 행을 보존했다. 아래 항목은 필요한 줄만 옮긴 발췌다. 전체 로컬 출력은 각 항목의 `test-results/` 경로에 있다.

## 최대 길이 콘텐츠 Chrome 검사

`test-results/2026-11-26-first-content-ui-failure.log`

```text
locator.click: Timeout 15000ms exceeded.
  - waiting for getByRole('button', { name: '받는 분', exact: true })
```

## 실제 STT Chrome 검사

`test-results/2026-11-26-stt-first-environment-failure.log`

```text
전사 다시 시도

true !== false
```

## 공개 문서 정정 Chrome 검사

`test-results/2026-11-26-policy-chain-chrome.log`

```text
locator.click: Timeout 10000ms exceeded.
  name: 'TimeoutError'
```

## 납기일 이후 정정 청구서 Python 검사

`test-results/2026-11-26-correction-due-date.log`

```text
FAILED tests/test_bill_connections.py::test_corrected_csv_preserves_original_and_requires_new_payment_approval
1 failed, 42 passed, 1 warning in 16.73s
```

## 실제 로컬 AI 약관 줄임말 검사

첫 별도 호출 `ongyeol-actual-local-ai-launcher-20261126.log`는 `actual: 'clarify'`, `expected: 'done'`을 기록했다. 후속 진단 `test-results/2026-11-26-policy-shorthand-diagnostic.log`는 `hybrid` 검색에서 `TRANSFER-04-v2`를 확인했고 응답에 `모델 답변의 근거를 확인하지 못했습니다. 검색된 가상 안내의 원문입니다:`가 표시됐다.

## 실제 로컬 AI 새 경로 복원 검사

`test-results/2026-11-26-backup-real-local.log`에서 최초 SQLite 파일 바이트 비교가 실패했다.

```text
AssertionError [ERR_ASSERTION]: Expected values to be strictly equal:
+ 'bcfa23c6d1a9b7231de6a0d66776effb1e2f18ada5a9500a63cfc6fa2533beb6'
- '1ba587ef489a506eaa9b2cab6851596c0ca62cd8e02d7e36eca9caa6761bca2b'
```
