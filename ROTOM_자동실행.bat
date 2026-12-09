@echo off
chcp 65001 >nul
cd /d "%~dp0"

if exist "RotomLauncher.exe" (
  start "" "RotomLauncher.exe"
  exit /b 0
)

if exist "launcher\dist\RotomLauncher.exe" (
  start "" "launcher\dist\RotomLauncher.exe"
  exit /b 0
)

where pythonw >nul 2>&1
if %errorlevel%==0 (
  start "" pythonw "launcher\rotom_launcher.py"
  exit /b 0
)

where python >nul 2>&1
if %errorlevel%==0 (
  python "launcher\rotom_launcher.py"
  exit /b %errorlevel%
)

echo [안내] Python이 설치되어 있지 않아요.
echo GitHub Releases에서 최신 RotomLauncher.exe를 내려받아 바로 실행해 주세요:
echo https://github.com/apple01234/rotom-ai-assistant/releases/latest
pause
