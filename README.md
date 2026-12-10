# ROTOM SYSTEM — 로토무 AI 데스크톱 비서 HUD

포켓몬 로토무를 컴퓨터에 이식한 컨셉의 인터랙티브 AI 데스크톱 비서입니다.
웹 HUD([https://rotomoo.baze.cloud](https://rotomoo.baze.cloud))와 **Windows 단독 실행 파일(`RotomLauncher.exe`)**을 모두 지원하며, **고정 한국어 로토무 음성(기본 + 감정 4종)**과 **BAZE AI(`gpt-6-luna` / `gpt-6.1-sol` / `claude-sonnet-5-5` + `stt-async-v6`)**를 연결해 동작합니다.

## 바로 사용해 보기
- **웹 앱**: https://rotomoo.baze.cloud
- **Windows EXE 최신 릴리즈**: [GitHub Releases (`RotomLauncher.exe`)](https://github.com/apple01234/rotom-ai-assistant/releases/latest)

## Windows EXE 주요 기능
- **키 입력 없이 즉시 BAZE AI 연결**: 기본적으로 게시된 `https://rotomoo.baze.cloud`에 자동 연결되어 실행 즉시 한국어 음성 인식(`stt-async-v6`)과 로토무 AI 대화를 쓸 수 있습니다. (원하면 설정에서 BAZE AI API 직접 연결로 전환 가능)
- **GPT-SoVITS 자동 설치·부트 게이트**: 실행 시 PC에 GPT-SoVITS가 없으면 공식 Windows 통합 팩(약 6.3 GB)을 실시간 진행바와 이어받기(HTTP Range)로 자동 다운로드·압축 해제·기동하며, 준비가 100% 완료되면 메인 **ROTOM SYSTEM 사이버 HUD**가 열립니다.
- **애니메이션 로토무 얼굴 & 사이버 HUD**: 눈 깜빡임·표정 전환(신남/집중/장난/긴급)·클릭 스파크 반응·52개 방사형 비주얼라이저·실시간 시계/메모리·대화 콘솔 내장.
- **고정 로토무 목소리 5종 내장**: `rotom_ko_ref.wav`와 감정별 4종 클립이 EXE 안에 기본 포함되어 있습니다.

## 로컬 웹 HUD 개발 실행
```bash
npm install
npm run dev
```

한국어 로토무 목소리 데이터셋(`gpt-sovits/dataset/`)과 GPT-SoVITS 학습·연동 상세 안내는 [gpt-sovits/README.md](gpt-sovits/README.md)를 참고해 주세요.
