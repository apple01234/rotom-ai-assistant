# 프로젝트 메모

## 이 앱
- **ROTOM SYSTEM**: 포켓몬 로토무를 컴퓨터에 이식한 컨셉의 개인 AI 데스크톱 비서 HUD 앱.
- **메인 화면(`/`)**:
  - 중앙: 로토무 코어(표정·눈 깜빡임·터치 반응), 방사형 오디오 비주얼라이저, 4방향 상태 콜아웃, 실시간 `STT → ROTOM AI → TTS` 파이프라인 진행 바.
  - 좌측: 시계·날짜, 시스템 진단 그래프(CPU/GPU/VRAM/온도/디스크), 네트워크, 음성 파형 위젯.
  - 우측: 로토무 대화 콘솔(마이크 녹음 STT, 음성 파일 업로드 STT, 스트리밍 AI 응답, GPT-SoVITS/Gemini 음성 합성 토글, 빠른 질문, 대화 비우기).
  - 모달(`음성 설정`): TTS 엔진 기본값은 **ElevenLabs**(웹에서 바로 동작, 키 `ELEVENLABS_API_KEY`는 서버에서만 사용). 앱에 든 로토무 클립 5개(`public/rotom-voice/`)로 ElevenLabs 목소리 복제(Starter 이상 요금제 필요)·목소리/모델 선택·들어 보기 가능, 실패 시 Gemini 음성으로 자동 전환. 그 외: 로토무 말투 스타일(기본/시스템 분석가/다정한 파트너), STT 모드(AI 고정밀/브라우저), TTS 엔진(ElevenLabs/GPT-SoVITS/Gemini), GPT-SoVITS v2 서버 주소·기본/감정별 참조 음성(happy/playful/curious/alert)·속도·자동 폴백 설정 및 연결 테스트.
- **저장 데이터**:
  - `rotom_messages` 표에 대화 기록과 표정 상태 저장.
  - `settings` 표의 `rotom_voice_config` 키에 STT/TTS 음성 설정 저장(ElevenLabs 목소리 ID·모델 포함, 예전 설정은 한 번 ElevenLabs로 옮김).
- **로컬 GPT-SoVITS 학습 키트(`gpt-sovits/`)**: 사용자가 첨부한 한국어 로토무 보컬(`audio_vocals_.wav`)을 32kHz 모노 참조 클립(`rotom_ko_ref.wav`, 감정별 4종)과 학습 데이터셋(`dataset/wavs/`, `rotom_ko.list`)으로 분리해 TTS 기본 고정 목소리로 등록함. `public/rotom-ref-voice.wav`로 화면에서 원본 미리듣기 가능.
- **Windows 자동 실행 데스크톱 앱(`launcher/rotom_launcher.py`, `rotom_core.py`, `rotom_canvas.py`)**: 실행 시 GPT-SoVITS 필수 다운로드·압축 해제·기동 진행바 부트 게이트를 통과해야만 메인 **ROTOM SYSTEM 사이버 HUD**가 열림. PC의 GPU/CPU·FP16 호환성에 맞춰 전용 `rotom_tts_infer.yaml`을 자동 생성하고, 한글 Windows 경로·UTF-8 인코딩·ffmpeg 배속 폴백을 처리하며, `127.0.0.1:9880`에 CORS+참조경로 매핑 브리지를 띄워 웹 HUD(`rotomoo.baze.cloud`)에서도 내 PC의 GPT-SoVITS로 바로 연결·합성됨. `엔진 로그` 창 제공. 기본값으로 `https://rotomoo.baze.cloud`에 연결되며 고정 한국어 로토무 음성 5종 내장. GitHub Actions(`.github/workflows/build-windows-exe.yml`) 및 GitHub Releases로 `RotomLauncher.exe` 자동 배포.
- **게시 주소 및 GitHub 저장소**: 웹 앱 `https://rotomoo.baze.cloud` / GitHub `https://github.com/apple01234/rotom-ai-assistant` (공개 저장소, 사용자 요청에 따라 항상 `main` 브랜치에서 직접 커밋·푸시하고 Windows 릴리즈 빌드를 함께 갱신함).
