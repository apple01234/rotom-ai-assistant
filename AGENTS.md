# 프로젝트 메모

## 이 앱
- **ROTOM SYSTEM**: 포켓몬 로토무를 컴퓨터에 이식한 컨셉의 개인 AI 데스크톱 비서 HUD 앱.
- **메인 화면(`/`)**:
  - 중앙: 로토무 코어(표정·눈 깜빡임·터치 반응), 방사형 오디오 비주얼라이저, 4방향 상태 콜아웃, 실시간 `STT → ROTOM AI → TTS` 파이프라인 진행 바.
  - 좌측: 시계·날짜, 시스템 진단 그래프(CPU/GPU/VRAM/온도/디스크), 네트워크, 음성 파형 위젯.
  - 우측: 로토무 대화 콘솔(마이크 녹음 STT, 음성 파일 업로드 STT, 스트리밍 AI 응답, GPT-SoVITS/Gemini 음성 합성 토글, 빠른 질문, 대화 비우기).
  - 모달(`GPT-SoVITS 설정`): 로토무 말투 스타일(기본/시스템 분석가/다정한 파트너), STT 모드(AI 고정밀/브라우저), TTS 엔진(GPT-SoVITS/Gemini), GPT-SoVITS v2 서버 주소·기본/감정별 참조 음성(happy/playful/curious/alert)·속도·자동 폴백 설정 및 연결 테스트.
- **저장 데이터**:
  - `rotom_messages` 표에 대화 기록과 표정 상태 저장.
  - `settings` 표의 `rotom_voice_config` 키에 STT/GPT-SoVITS 음성 설정 저장.
- **로컬 GPT-SoVITS 학습 키트(`gpt-sovits/`)**: GPU PC에서 한국어 로토무 음성을 학습하고 `api_v2.py`를 연결하는 스크립트(`prepare_dataset.py`, `start_rotom_tts.py`, `README.md`) 포함.
- **GitHub 저장소**: `https://github.com/apple01234/rotom-ai-assistant` (공개 저장소, 후속 기능은 PR로 관리).
