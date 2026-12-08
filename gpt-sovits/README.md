# 한국어 로토무 GPT-SoVITS 학습 & 연동 가이드

이 폴더에는 내 GPU PC에서 **GPT-SoVITS v2**로 한국어 로토무 목소리를 학습하고, `ROTOM SYSTEM`의 `STT → AI → GPT-SoVITS TTS` 파이프라인에 바로 연결하기 위한 스크립트와 설정 템플릿이 들어 있습니다.

> **참고**: GPT-SoVITS 모델 학습·추론에는 NVIDIA CUDA GPU(권장 VRAM 8GB 이상)와 개인적으로 준비한 한국어 로토무 클린 음성 파일이 필요합니다. 학습용 음원은 비상업적 개인 연구·테스트 용도로만 사용해 주세요.

---

## 1. 준비물
- NVIDIA GPU PC (Windows 또는 Linux, VRAM 8GB 이상 권장)
- [GPT-SoVITS v2 공식 저장소](https://github.com/RVC-Boss/GPT-SoVITS) 설치 (Windows 통합 팩 또는 Conda 환경)
- `ffmpeg` (음원 정규화용)
- 배경음(BGM)·효과음이 제거된 한국어 로토무 대사 `.wav` 파일 (총 2~10분, 문장당 3~10초 권장)
  - BGM이 섞여 있다면 먼저 UVR5(MDX-Net / Vocal Remover)로 목소리만 분리해 주세요.

---

## 2. 데이터셋 정리 (`prepare_dataset.py`)
1. 분리한 한국어 로토무 `.wav` 파일들을 `gpt-sovits/raw_audio/` 폴더에 넣습니다.
2. 대사 텍스트를 `gpt-sovits/raw_audio/transcripts.tsv`에 `파일명<TAB>대사` 형식으로 적습니다.
   ```tsv
   rotom_001.wav	안녕하다로토! 오늘도 잘 부탁한다로토!
   rotom_002.wav	찌릿! 전기가 가득 충전됐다로토!
   ```
3. 아래 명령으로 32kHz 모노 16-bit WAV로 변환하고 GPT-SoVITS 학습용 `.list` 파일을 생성합니다.
   ```bash
   python gpt-sovits/prepare_dataset.py --input gpt-sovits/raw_audio --output gpt-sovits/dataset
   ```
   생성 결과:
   - `gpt-sovits/dataset/wavs/*.wav` (32kHz, 1ch, PCM 16-bit)
   - `gpt-sovits/dataset/rotom_ko.list` (`경로|rotom_ko|KO|대사`)
4. 가장 또렷하고 감정 표현이 자연스러운 4~7초 클립 하나를 골라 `gpt-sovits/ref/rotom_ko_ref.wav`로 복사해 둡니다.

---

## 3. GPT-SoVITS v2 학습 순서 (WebUI)
GPT-SoVITS 폴더에서 `go-webui.bat`(Windows) 또는 `python webui.py`(Linux)를 실행한 뒤 아래 순서대로 진행합니다.

1. **1-GPT-SoVITS-TTS → 1A-데이터셋 전처리**
   - 실험 이름: `rotom_ko`
   - 텍스트 라벨 파일 경로: `gpt-sovits/dataset/rotom_ko.list`
   - 오디오 폴더 경로: `gpt-sovits/dataset/wavs`
   - **원클릭 3종 세트(텍스트 BERT → SSL 특징 → Semantic 추출)** 실행
2. **1B-파인튜닝 학습**
   - **SoVITS 학습**: `batch_size=4~8`, `epoch=8~12` (짧은 캐릭터 음성 기준 과적합 방지)
   - **GPT 학습**: `batch_size=4~8`, `epoch=10~15`, `dpo_training=false`
3. 학습이 끝나면 아래 두 가중치 파일이 생성됩니다.
   - GPT 가중치: `GPT_weights_v2/rotom_ko-e15.ckpt`
   - SoVITS 가중치: `SoVITS_weights_v2/rotom_ko_e8_sXXX.pth`

---

## 4. 추론 서버 실행 & ROTOM SYSTEM 연결
1. `gpt-sovits/rotom_tts_config.example.json`을 `gpt-sovits/rotom_tts_config.json`으로 복사하고 본인 경로에 맞게 수정합니다.
2. 아래 명령으로 GPT-SoVITS v2 API 서버(`127.0.0.1:9880`)를 띄우고 한국어 로토무 가중치를 적용합니다.
   ```bash
   python gpt-sovits/start_rotom_tts.py --config gpt-sovits/rotom_tts_config.json
   ```
3. **ROTOM SYSTEM 연결**:
   - **로컬에서 ROTOM SYSTEM 실행 시**: `npm run dev` 실행 후 화면 상단 **GPT-SoVITS 설정**에서
     - TTS 엔진: **GPT-SoVITS (한국어 로토무)** 선택
     - 주소: `http://127.0.0.1:9880`
     - 기본 참조 음성(`ref_audio_path`)·대사(`prompt_text`) 입력, 필요하면 **감정별 참조 음성(`happy` / `playful` / `curious` / `alert`)**도 함께 등록 → **연결 테스트** → **설정 저장**
    - **웹 배포/미리보기에서 내 PC 서버로 연결 시**: Cloudflare Quick Tunnel로 HTTPS 주소를 발급받아 위 주소 칸에 입력합니다.
      ```bash
      cloudflared tunnel --url http://127.0.0.1:9880
      ```

---

## 5. Windows 자동 실행 & EXE 파일로 쓰기 (웹 없이 단독 실행 가능)
- **가장 빠른 방법 (`RotomLauncher.exe`)**:
  - GitHub 저장소의 **Actions → Build Windows RotomLauncher EXE**에서 자동 빌드된 `RotomLauncher-Windows-EXE` 아티팩트(`RotomLauncher.exe`)를 내려받아 실행하거나, 내 PC에서 `launcher/build_exe.bat`을 더블클릭해 직접 `.exe`를 만들 수 있습니다.
  - `.exe` 안에는 고정 로토무 참조 음성 5종(기본 + 감정 4종)이 내장되어 있습니다.
  - 실행하면 PC의 `GPT-SoVITS` 폴더(`api_v2.py`)와 내장 `runtime/python.exe`를 자동 탐색해 서버를 켜고, 웹 브라우저 없이 EXE 창 안에서 바로 한국어 문장을 로토무 목소리로 합성·재생할 수 있습니다.
  - **Windows 부팅 시 자동 실행** 체크박스를 켜면 PC를 켤 때 GPT-SoVITS가 자동으로 실행됩니다.
- **배치 파일로 바로 실행**: 저장소 최상단의 `ROTOM_자동실행.bat`을 더블클릭해도 바로 런처가 열립니다.
