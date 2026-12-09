# ROTOM SYSTEM — 로토무 AI 데스크톱 비서 HUD

포켓몬 로토무를 컴퓨터에 이식한 컨셉의 인터랙티브 AI 데스크톱 비서입니다.
웹 HUD와 **Windows 단독 실행 파일(`RotomLauncher.exe`)**을 모두 지원하며, **고정 한국어 로토무 음성(기본 + 감정 4종)**과 **BAZE AI(`gpt-6-luna` / `gpt-6.1-sol` / `claude-sonnet-5-5` + `stt-async-v6`)**를 연결해 동작합니다.

## Windows EXE 바로 실행 (추천)
- **최신 릴리즈 내려받기**: [GitHub Releases (`RotomLauncher.exe`)](https://github.com/apple01234/rotom-ai-assistant/releases/latest)
- **GPT-SoVITS 자동 설치·부트 게이트**: 실행 시 PC에 GPT-SoVITS가 없으면 공식 Windows 통합 팩(약 6.3 GB)을 실시간 진행바와 이어받기(HTTP Range)로 자동 다운로드·압축 해제·기동하며, 준비가 100% 완료되면 메인 **ROTOM SYSTEM 사이버 HUD**가 열립니다.
- **애니메이션 로토무 얼굴 & 사이버 HUD**: 눈 깜빡임·표정 전환(신남/집중/장난/긴급)·클릭 스파크 반응·52개 방사형 비주얼라이저·실시간 시계/메모리·대화 콘솔 내장.
- **BAZE AI 연결**: 상단 **⚙ BAZE AI · 설정**에서 BAZE AI API 직접 연결 또는 배포된 BAZE 앱 주소 연결을 선택할 수 있습니다.
- **고정 로토무 목소리 5종 내장**: `rotom_ko_ref.wav`와 감정별 4종 클립이 EXE 안에 기본 포함되어 있습니다.

## 웹 HUD 실행 방법
```bash
npm install
npm run dev
```

한국어 로토무 목소리 데이터셋(`gpt-sovits/dataset/`)과 GPT-SoVITS 학습·연동 상세 안내는 [gpt-sovits/README.md](gpt-sovits/README.md)를 참고해 주세요.
