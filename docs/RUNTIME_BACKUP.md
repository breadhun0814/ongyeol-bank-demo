# 원장·대기 승인을 오프라인으로 옮기기

서버를 종료한 뒤 실행하는 로컬 도구다. 거래·세션·문의 첨부·음성·AI 승인 상태가 담긴 원장과 **그 DB 절대 경로에 대응하는 AI 체크포인트·Qdrant 캐시**를 한 ZIP에 담는다. 코드·Python 환경·모델 가중치는 포함하지 않는다. 무료 로컬 작업이며 네트워크에 전송하지 않는다.

이 ZIP은 **암호화하지 않은 개인 실행 데이터**다. 소스 전달 ZIP과 구분하여 보관하고 GitHub에 올리지 않는다. 권장 파일 이름 `*.ongyeol-runtime.zip`은 Git 제외 목록에도 있다. 파일별 SHA-256은 손상 확인용이며 보내는 사람의 신원을 인증하지 않는다.

## 1. 이전 PC에서 백업

해당 원장을 사용하는 서버를 모두 종료한다. `BANK_DB`를 따로 사용했다면 실제 사용한 파일 경로를 지정한다. 기본 경로 예시는 다음과 같다. `--confirm-stopped`는 종료를 자동 수행하는 옵션이 아니라 직접 종료했음을 확인하는 표시다.

```powershell
.\.venv\Scripts\python.exe scripts/runtime-backup.py create --database .\bank-api.sqlite --output .\transfer.ongyeol-runtime.zip --confirm-stopped
.\.venv\Scripts\python.exe scripts/runtime-backup.py verify --input .\transfer.ongyeol-runtime.zip
```

원본 DB와 체크포인트는 SQLite 백업 API로 복사한다. 남아 있는 WAL의 확정 데이터도 포함하고 복사본을 단일 DB 파일로 정리한다. AI 캐시가 있으면 체크포인트가 있어야 하며, `.lock`·WAL·SHM은 아카이브에 넣지 않는다. 일반 원장 무결성·참조 무결성과 복사한 SQLite의 무결성을 검사한다. 기존 출력 파일은 덮어쓰지 않는다.

현재 버전 서버와 도구는 같은 DB 옆의 `.<DB 파일 이름>.ongyeol.lock`으로 서로의 실행을 차단한다. **이전 버전 서버는 이 잠금을 사용하지 않으므로 반드시 직접 종료한다.** Qdrant가 이미 열린 경우도 거절하지만, 이 검사가 모든 이전 서버의 실행을 탐지한다고 가정하지 않는다. 잠금 파일이 남아 있어도 OS 잠금이 풀렸다면 정상 실행할 수 있다. 파일을 지워 잠금을 우회하지 않는다.

## 2. 새 PC에서 검증·새 경로 복원

소스와 고정 Python 의존성을 준비한다. 서버는 아직 시작하지 않는다. 아래 예시의 새 상위 폴더를 먼저 만들고 백업 ZIP을 전달한 뒤 실행한다.

```powershell
New-Item -ItemType Directory -Path .\restored-demo
.\.venv\Scripts\python.exe scripts/runtime-backup.py verify --input .\transfer.ongyeol-runtime.zip
.\.venv\Scripts\python.exe scripts/runtime-backup.py restore --input .\transfer.ongyeol-runtime.zip --database .\restored-demo\bank-api.sqlite
$env:BANK_DB = (Resolve-Path .\restored-demo\bank-api.sqlite).Path
$env:BANK_AI_MODE = 'off'
.\.venv\Scripts\python.exe -m backend
```

DB와 AI 캐시 중 하나라도 대상이 이미 있으면 거절한다. 기존 DB에 합치거나 덮어쓰지 않는다. 새 DB 절대 경로의 해시로 캐시 위치를 계산하므로 이전 PC의 폴더 이름을 그대로 복사할 필요가 없다. 출력 JSON의 `database`와 `cache`로 실제 복원 경로를 확인한다. 서버 시작 시 필요한 스키마 업그레이드를 수행한다.

기존 세션의 유효 기간은 24시간, 금융 미리보기는 10분이다. 만료되면 다시 로그인하거나 새 미리보기를 승인한다. 백업이 만료를 연장하지 않는다. 은행 서버는 한 프로세스로 실행한다. 다른 버전에서 직접 SQL을 변경하거나 여러 서버로 같은 저장소를 여는 작업은 이 도구의 지원 범위가 아니다.

먼저 잔액·거래·문의 첨부·대기 업무를 확인한 뒤 로컬 AI를 준비한다. STT의 대기 작업은 서버 시작 시 재개할 수 있고 중단 당시 실행 중이던 작업은 재시도가 필요하다. 원본 백업은 별도로 보존한다.

## 제한과 검사 범위

- `node scripts/check-runtime-backup.cjs --local-ai`는 별도 합성 DB와 설치된 Ollama를 사용한다. 원본과 새 경로의 Qdrant 데이터 내용, 하이브리드 근거, 대기 승인·세션·첨부를 비교하고 중복 승인 한 건만 원장에 반영되는지 확인한다. `--local-ai`를 생략하면 규칙 대체 경로를 실행한다.

- ZIP의 파일 목록·크기·해시·이름 충돌을 확인한다. 절대 경로·상위 경로 이동·링크·Windows 예약 이름·암호화 ZIP을 거절한다. 원본 캐시의 심볼릭 링크와 Windows 폴더 연결(junction)도 거절한다. 파일 5,000개, 개별 512MB, 전체 2GB까지 지원한다.
- 검증 후 임시 폴더에서 복원본을 준비한다. 최종 DB는 같은 볼륨의 하드 링크로 기존 파일을 대체하지 않고 게시한다. 하드 링크를 지원하는 로컬 파일시스템(NTFS 등)이 필요하다. 지원하지 않는 USB/공유 폴더에서는 로컬 NTFS 경로에 먼저 복원한다. 백업 ZIP은 일반 파일로 별도 매체에 복사할 수 있다.
- 캐시 복원 실패 시 이번 호출이 새로 만든 캐시만 정리한다. 정상 예외의 중간 결과와 기존 대상은 구분한다. 전원 차단·디스크 고장 도중의 완전한 원자적 복구는 보장하지 않는다. 실패 뒤에는 원본을 유지하고 새 경로에서 다시 진행한다.
- `tests/test_runtime_backup.py`는 합성 원장·고정 응답의 AI·실제 SQLite/Qdrant로 복원과 실패 경계를 검사한다. 복원한 문서 벡터를 다시 생성하지 않고 재사용하는지도 확인한다. 고정 응답은 실제 모델 정확도 근거가 아니다.
- `node scripts/check-runtime-backup.cjs`는 실제 서버와 CLI 프로세스를 종료·시작하며 한글 경로, 기존 세션·첨부 바이트·대기 승인과 중복 승인 1회 반영을 검사한다. 같은 PC의 합성 데이터 검사이며 다른 물리 PC의 설치·실제 데이터 복구 완료를 뜻하지 않는다.

사용자 기존 DB에는 이 도구를 실행하지 않았고, 개발 검사는 독립된 임시 원장으로 수행했다.
