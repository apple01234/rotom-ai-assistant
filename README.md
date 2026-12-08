# ROTOM SYSTEM — 로토무 AI 데스크톱 비서 HUD

포켓몬 로토무를 컴퓨터에 이식한 컨셉의 인터랙티브 AI 데스크톱 어시스턴트 HUD입니다.
**STT(음성 인식) → ROTOM AI(한국어 로토무 대화) → TTS(GPT-SoVITS 한국어 로토무 / Gemini 음성 합성)** 전체 음성 파이프라인을 지원합니다.

## 주요 기능
- **STT → AI → TTS 실시간 음성 파이프라인**:
  - 마이크 녹음 또는 오디오 파일(`.wav`, `.mp3`, `.webm`)을 AI STT(`stt-async-v6`)로 인식하거나 브라우저 음성인식으로 즉시 입력합니다.
  - 인식된 문장을 로토무 AI가 `~로토!` 말투로 스트리밍 답변합니다.
  - 학습된 **GPT-SoVITS v2 한국어 로토무 서버**로 음성을 합성하며, 서버가 꺼져 있을 때는 기본 AI 음성(Gemini TTS)으로 자동 전환할 수 있습니다.
  - 화면 중앙 하단에서 `STT → ROTOM AI → TTS` 단계별 진행 상태와 응답 시간(ms)을 실시간으로 확인할 수 있습니다.
- **로토무 코어 & 방사형 오디오 비주얼라이저**: 대기·녹음·분석·발화 상태와 감정에 따라 표정과 76개 스펙트럼 바가 실시간으로 반응합니다.
- **데스크톱 HUD 텔레메트리**: 시계, 시스템 진단(CPU/GPU/VRAM/온도/디스크), 네트워크, 음성 파형 오실로그래프 위젯을 제공합니다.
- **로컬 한국어 로토무 GPT-SoVITS 학습·실행 키트**: `gpt-sovits/` 폴더에 데이터셋 변환(`prepare_dataset.py`), 서버 런처(`start_rotom_tts.py`), 상세 한국어 학습 가이드(`gpt-sovits/README.md`)가 포함되어 있습니다.

## 실행 방법
```bash
npm install
npm run dev
```

한국어 로토무 목소리를 GPT-SoVITS로 직접 학습하고 연결하는 방법은 [gpt-sovits/README.md](gpt-sovits/README.md)를 참고해 주세요.
