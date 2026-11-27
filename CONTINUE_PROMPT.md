# 다른 PC의 새 채팅에 붙여 넣기

```text
비공개 GitHub 저장소 breadhun0814/ongyeol-bank-demo의 main에서 온결은행 0.5.0을 이어서 개발해줘. 먼저 작업 폴더, Git 상태, 적용되는 AGENTS.md를 확인하고 기존 변경과 런타임 데이터를 보존해줘. 저장소가 없으면 권한 있는 GitHub 계정으로 새 폴더에 복제해줘.

docs/BANKING_PORTFOLIO_HANDOFF.md → docs/OTHER_PC_HANDOFF.md → HANDOFF.md → VALIDATION.md → PLAN.md → LOCAL_AI.md 순서로 읽고 실제 구현과 대조해줘. handoff-2026-11-27-daily는 이전 전달 태그니까 최신 main이나 로컬 변경을 되돌리지 마.

먼저 규칙 모드로 로컬 서버를 실행해 /portfolio와 /?chat=1을 확인해줘. Python 3.13 권장, 개발 도구 Node 24·pnpm 11.25.0·Chrome을 사용해. Ollama qwen3:4b와 qwen3-embedding:0.6b가 있으면 실제 로컬 AI도 검증해줘. 유료 API로 전환하지 마. 이번 PC에서 직접 실행한 결과와 이전 PC의 검사 결과를 구분해줘.

실행 DB·세션·첨부·모델·AI 캐시는 Git에 없어. 옮겨야 하면 원본을 보존하고 docs/RUNTIME_BACKUP.md 절차로 서버를 종료한 상태에서 원장과 해당 캐시를 함께 복원해줘. 운영 보안이나 모델 정확도를 검증한 것처럼 표현하지 마. 새 작업은 별도 브랜치에서 구현·검증하고 인수인계서를 갱신해줘.
```
