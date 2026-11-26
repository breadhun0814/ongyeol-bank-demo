# 무료 로컬 음성 인식 · 다음 구현 메모

## 발화 자료 분리 준비

- Google FLEURS 한국어 공식 분할을 사용한다. 공개 자료의 이용 조건은 CC BY 4.0이며 배포자가 학습용과 평가용 화자를 구분한다. [Google FLEURS 데이터 카드](https://huggingface.co/datasets/google/fleurs)
- 로컬 `work/stt-review-test`에 공식 test 행 16~21의 원본 6개와 검토용 16kHz 모노 PCM16 사본을 저장했다. 파일별 SHA-256과 샘플 수는 `manifest.json`에 있다. 이전에 본 사례 1883은 제외했다. 검토 표시는 모두 비어 있다.
- Python 기본 WAV 모듈은 공개 원본의 float WAV 형식에서 실패했다. 첫 기록을 `decode-initial.txt`에 남기고 별도 PCM16 파일로 변환했다. 원본은 보존했다.
- 학습 분할 미리보기는 스캔 용량 제한으로 실패해 공식 압축 파일과 발화 목록으로 전환했다. 최초 TSV 읽기는 문장 속 따옴표를 CSV 구분자로 처리해 실패했다. 따옴표를 문자로 읽도록 수정한 뒤 `scripts/prepare-stt-training-subset.py`로 발화 64개를 로컬 `work/stt-train-64`에 추렸다. 공식 시험 382행과 발화 ID·정규화 문장 중복이 없고, 시험 검토용 음성 6개와 해시도 겹치지 않는 것을 확인했다.
- [오프라인 음성 원문 검토](stt-review.html)에 시험용 `manifest.json`과 `*-pcm16.wav`를 선택한다. 검토자는 음성을 듣고 직접 원문을 입력한다. 양식의 저장·불러오기와 파일 해시 검증은 Chrome에서 확인했다. 공개 자료의 전사와 모델 예측은 이 검토 화면에 실리지 않는다.

## 별도 LoRA 개발 실행

- 앱의 faster-whisper 환경과 학습 환경을 분리한다. 개발 학습은 원본 `openai/whisper-base`의 Transformers용 safetensors, 공개 학습 분할과 CUDA 환경을 사용한다. 로컬 모델 내려받기를 확인한 버전은 `e37978b90ca9030d5170a5c07aadb050351a65bb`다. [공식 Whisper 모델 파일](https://huggingface.co/openai/whisper-base/tree/e37978b90ca9030d5170a5c07aadb050351a65bb)
- Windows CUDA 개발 환경은 `python -m venv .venv-stt-lora`로 격리한다. 그 환경의 Python으로 `-m pip install torch==2.9.0 --index-url https://download.pytorch.org/whl/cu128`, 이어서 `-m pip install -r requirements-stt-lora.txt`를 사용한다. 앱 실행과 CPU 전사에는 이 학습 환경을 설치할 필요가 없다. [Windows용 PyTorch 설치 조합](https://pytorch.org/get-started/previous-versions/)
- `scripts/train_stt_lora.py <모델 폴더> <학습 분할 폴더> <새 결과 폴더> --steps 8`은 실제 학습 손실, 환경과 자료 해시, 저장된 어댑터 해시를 기록한다. 학습 손실을 전사 정확도나 개선율로 해석하지 않는다.
- 이 PC의 RTX 4060, Python 3.12, PyTorch 2.9.0+cu128, Transformers 4.57.1, PEFT 0.18.0에서 8단계 시운전과 64단계 개발 학습을 각각 완료했다. 로컬 `work/stt-lora-dev`와 `work/stt-lora-dev64`에 손실 로그·훈련 자료 지문·어댑터를 따로 보존했다. 64단계 어댑터의 SHA-256은 `6c692af6c6d734b489004d23d08a50cb5890753de3407b94483eecaf5ee83c0b`이며 학습 분할 음성으로 기본 모델과 저장한 어댑터가 모두 전사를 생성하는 것을 확인했다. 앱의 기본 faster-whisper 모델은 계속 사용한다.
- `scripts/evaluate-stt-lora.py <모델 폴더> <학습 분할 폴더> <시험 폴더> <검토 JSON> <학습 결과 폴더> <새 결과 JSON>`은 시험 음성과 검토 SHA-256, 학습 자료와의 중복, 학습 기록과 어댑터 해시를 확인한다. 비어 있는 검토 JSON으로 실행하면 점수 파일을 만들기 전에 종료되는 것을 검사했다. 실제 사람 검토가 제출되기 전까지 시험 점수를 계산하지 않는다.

## 앱 실행과 재현

Python 환경을 은행 앱과 분리해 설치한다. 환경 변수에는 다운로드한 모델의 **로컬 폴더 경로**와 해당 별도 환경의 Python 실행 파일을 지정한다. 앱의 전사 요청 자체는 모델을 내려받지 않는다.

```powershell
python -m venv .venv-stt
.\.venv-stt\Scripts\python.exe -m pip install -r requirements-stt.txt
$env:BANK_STT_PYTHON = (Resolve-Path '.\.venv-stt\Scripts\python.exe').Path
$env:BANK_STT_MODEL_DIR = '받아 둔 Whisper 모델의 로컬 폴더 절대 경로'
.\.venv\Scripts\python.exe -m backend
```

개인 메뉴의 전사 화면에서 WAV를 요청하고 상태를 새로고침한다. 실제 Chrome 검사에는 `BANK_STT_FIXTURE`에 16비트 PCM 테스트 WAV의 절대 경로를 지정하고 `node tests/local-transcription-ui.cjs`를 실행한다. 공개 FLEURS 한국어 id 1883을 16kHz 모노 PCM16으로 변환한 검사본의 SHA-256은 `5933f48f2db7c39ca9447608fb2c30aade0db015f17cb6c2e63bbc4af51b9404`이다. 오디오·모델은 저장소에 포함하지 않는다.

전사용 Python을 시작하지 못했다는 메시지가 보이면 `& $env:BANK_STT_PYTHON --version`으로 경로를 확인한다. 옮겨 온 가상환경이 이전 Python 설치를 참조한다면 이 PC에서 별도 가상환경을 만들고 `requirements-stt.txt`의 패키지를 설치한 뒤 그 실행 파일을 지정한다.

## 2026-11-24 로컬 CPU 사전 실행

- 앱과 별도인 작업 폴더의 Python 3.12.14 가상환경에서 faster-whisper 1.2.1, CTranslate2 4.9.1, CPU int8을 실행했다. 의존성 기본 해석에 포함된 PyAV 19.0.2는 `metadata_errors` 인자를 받지 않아 첫 파일 디코딩에 실패했다. PyAV 15.1.0으로 바꾼 뒤 파일을 정상 디코딩했다. 은행 앱 requirements는 수정하지 않았다. [faster-whisper](https://github.com/SYSTRAN/faster-whisper)
- 모델은 `Systran/faster-whisper-base`의 커밋 `ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66`이다. `model.bin` SHA-256은 `d01c3014881c9c6f3133c182f3d2887eb6ca1c789a7538c5c007196857a0a6a9`이다. 다운로드한 파일 경로를 명시하고 `local_files_only=True`, `HF_HUB_OFFLINE=1`로 실행했다. [모델 카드](https://huggingface.co/Systran/faster-whisper-base)
- Wikimedia Commons의 첫 후보 다운로드는 HTTP 429로 실패했다. 대체 공개 자료는 Google FLEURS `ko_kr/test` 첫 행(id 1883, CC BY 4.0) WAV 한 건이다. SHA-256은 `e6bc095e55046de927d7c937f036f96ebb506570648ad9ae7c6576febfc4746a`이다. 길이 12.48초이며, 모델 로드부터 텍스트 소비까지 2.156초, 구간 0.85~10.85초를 관찰했다. [FLEURS 데이터 카드](https://huggingface.co/datasets/google/fleurs)
- 원문 연도 2011을 첫 전사에서 2021로 잘못 인식했다. 오류를 수정하거나 숨기지 않았다. 숫자·계좌 안내는 사람이 검토해야 한다. 따로 생성한 2초 PCM 무음에서는 텍스트 구간이 0개였다. 이 결과는 호환성·실제 추론 확인이며, 음성 모델 정확도나 실사용 속도의 일반화 근거가 아니다. 앱의 업로드·권한·시간 이동 연동, 긴 음성·다른 화자 평가와 LoRA는 아직 실행하지 않았다.

위 기록은 2026-11-24의 사전 실행이다. 이후 온결은행의 개인 음성 전사와 문의 구간 공유를 연결하고 공개 한국어 음성으로 Chrome에서 검증했다. 기존 상담 타임스탬프 시연에는 합성 자료도 남아 있다. 실제 사용자 음성과 문의 첨부를 테스트에 사용하거나 외부로 보내지 않았다.

## 먼저 검증할 경로

### 60초 파일 경계 검증

- 12.48초의 공개 FLEURS 사례 1883을 네 번 배치하고 사이에 무음을 넣어 16kHz 모노 PCM16의 정확히 60초짜리 파일을 만들었다. 해시는 `f5a32188bdda4955054bc393979314674a7281aa7a722329e7c3e6b110b8ea2a`다.
- 초기 CPU 작업자는 56.234초 후 9개 구간을 반환했다. 다른 검사가 병행되던 때의 관찰값이다. 첫 구간 `1.87~20.86초`는 발화 사이를 넘어갔다. 원래 파일의 네 사본마다 구간이 온전히 들어 있는지 확인하는 진단 조건을 충족하지 못했다. [작업자 최초 출력](validation/stt-fleurs-repeated-60s-worker-initial.json)
- 초기 Chrome 검사는 비동기 전사가 완료되기 전에 상태 확인을 멈춰 실패했다. 로그는 `test-results/stt-60s-browser-initial-failure.log`이다. Chrome 검사에서 완료 또는 실패 상태를 기다리도록 수정했다.
- 700ms 무음 기준과 이전 구간 디코딩 문맥 해제만 적용한 실험에는 마지막 사본의 경계를 넘는 구간이 남았다. 단어 단위 시각 추정을 함께 켠 후보를 앱 작업자에 적용했다. [두 설정의 개발 재실행](validation/stt-60s-vad-development.json)
- 변경한 실제 작업자에서 12.48초 음성은 구간 1개, 2초 무음은 0개, 동일 60초 음성은 25.758초 후 구간 7개였다. 60초 음성의 구간 전부가 네 발화 구간 안에 들어갔으며 네 발화 모두에 결과가 있었다. 마지막 반복에서 2011년을 2021년으로 잘못 인식했다. 이 측정은 같은 개발 예시의 경계 확인이며 화자나 정확도를 일반화하지 않는다. [앱 작업자 실행 결과](validation/stt-worker-validated-segment-options.json)

현재 Python 은행 서버와 연결하기에는 별도 가상환경의 faster-whisper CPU/int8 실험부터 시작하는 것이 타당하다. GPU 구성에 앞서 설치·한국어 전사·구간 시각을 확인할 수 있다는 판단이며, 이 PC의 속도나 정확도를 측정한 추천은 아니다.

faster-whisper 공식 문서는 Python 3.9 이상, PyAV의 오디오 디코딩, CPU/int8 실행과 구간 시작·끝 시각을 제공한다. 이름으로 모델을 지정하면 내려받기가 발생할 수 있으므로 첫 설치와 모델 확보를 별도 단계로 관리한다. 은행 기본 requirements.txt에는 아직 추가하지 않는다. 구현 전에 실제 배포할 모델의 카드·라이선스·파일 해시를 고정한다. [공식 README](https://github.com/SYSTRAN/faster-whisper)

CTranslate2는 Windows x86-64 Python wheel과 Visual C++ 런타임 요구를 안내한다. Python 최소 버전만 보고 현재 은행의 Python 3.13·고정 의존성과 호환된다고 단정하지 말고, 별도 환경에서 wheel 설치와 import를 확인한다. [공식 설치 문서](https://opennmt.net/CTranslate2/installation.html)

GPU 설치는 검증 뒤에 진행한다. 확인 시점 faster-whisper README는 CUDA 12·cuDNN 9를 안내하지만 CTranslate2 설치 페이지에는 cuDNN 8 안내가 남아 있다. 사용하려는 정확한 패키지 버전과 릴리스 정보를 다시 확인하고 실제 GPU 실행으로 검증해야 한다. 이번 은행 검사의 Ollama 추론 성공은 이 STT 조합의 호환성 증거가 아니다. [faster-whisper GPU 안내](https://github.com/SYSTRAN/faster-whisper#gpu), [CTranslate2 GPU 안내](https://opennmt.net/CTranslate2/installation.html)

대안인 whisper.cpp는 CPU 실행과 Windows 빌드를 지원한다. 공식 whisper-cli 예시는 16-bit WAV 입력을 안내하므로 파일 형식과 변환 단계를 별도로 다룬다. Python 패키지 설치가 막힐 때 비교할 후보이며, 이번에 빌드·전사·속도 비교는 하지 않았다. [공식 저장소](https://github.com/ggml-org/whisper.cpp)

## 은행 앱에 붙일 순서

1. 권리가 확인된 한국어 테스트 음성과 사람이 검토한 원문을 준비한다. 짧은 발화·숫자/이름·긴 침묵·잡음·무음 파일을 구분하고 원본 해시와 길이를 기록한다. 실제 고객 자료는 이 개발 자료에 섞지 않는다.
2. 은행 프로세스와 분리한 로컬 실험에서 CPU 전사부터 완료한다. 모델 이름·정확한 버전/해시·장치·처리 시간·실패를 원본 그대로 저장한다. 출력 구간을 끝까지 소비한 뒤 성공으로 기록한다.
3. 전사 결과는 원본 파일 ID, 음성 안의 start/end 초, 텍스트, 모델 정보와 실행 상태로 저장한다. 파일의 녹음 시각·업로드 시각·메시지 발송 시각은 서로 다른 필드다. 값이 없으면 미확인으로 남긴다. 화자 분리는 별도 구현 전까지 추정하지 않는다.
4. 소유 고객과 현재 배정 직원의 자료 접근을 기존 문의 권한과 연결한다. 일반 첨부 다운로드를 전사 동의로 간주하지 않고, 사용자가 음성을 선택하여 전사 시작을 누르는 흐름을 만든다. 원본과 전사 결과를 함께 검토하고 문의로 넘길 범위를 수정할 수 있게 한다.
5. 긴 전사는 은행 원장 쓰기 트랜잭션 밖에서 작업으로 실행한다. 대기·실행·실패·재시도 상태를 표시하고, 모델 부재·해독 실패·빈 전사·시간 초과를 성공 결과로 대체하지 않는다. 승인이나 돈 이동을 음성 추출 결과만으로 실행하지 않는다.
6. 상담 근거의 구간 버튼이 실제 음성 재생 위치로 이동하는지 확인한다. 현재 합성 전사를 실제 전사와 같은 출처로 표시하지 않는다. 검색 색인은 검토·공유한 범위에만 추가한다.

업로드·백그라운드 전사·구간 재생·문의 공유와 현재 배정에 따른 접근을 구현했다. 고객 검토 표시가 붙은 공유 구간만 상담 검색에 포함한다. 담당 직원은 문의에서 ‘채팅에서 전사 근거 보기’를 열 수 있으며 재배정 뒤에는 이전 답변과 재시도에도 현재 권한을 적용한다. 긴 음성과 환경별 성능 검증, 독립 원문 검토 및 LoRA 비교 점수는 후속 범위다.

## 완료 판단에 남길 기록

설치 성공, 모델 로드, 실제 한국어 전사, 무음/오류 처리, 소유권·재배정 권한, 재시작 후 작업 상태, 원본 위치 재생을 각각 확인한다. 사람 정답과 전사의 문자 오류율, 이름·금액 오류 사례, 음성 길이 대비 처리 시간은 실제 측정한 뒤에만 작성한다. CPU/GPU 결과를 섞지 않고, 같은 음성을 보며 수정한 결과와 별개 자료의 첫 결과를 구분한다.

유료 전사 API 없이 로컬 추론을 구성할 수 있는 후보들이다. 전기·장비·저장 공간은 별도로 필요하며 한국어 정확도·실시간 처리·다른 PC 설치는 현재 검증되지 않았다. 기존 0.5 은행 데모는 이 후속 구성을 설치하지 않아도 실행된다.
