@echo off
chcp 65001 >nul
cd /d "%~dp0"

if exist "launcher\dist\RotomLauncher.exe" (
  start "" "launcher\dist\RotomLauncher.exe" --auto
  exit /b 0
)

where pythonw >nul 2>&1
if %errorlevel%==0 (
  start "" pythonw "launcher\rotom_launcher.py" --auto
  exit /b 0
)

where python >nul 2>&1
if %errorlevel%==0 (
  python "launcher\rotom_launcher.py" --auto
  exit /b %errorlevel%
)

echo [안내] Python이 설치되어 있지 않아요.
echo GitHub Actions에서 빌드된 RotomLauncher.exe를 내려받아 실행하거나,
echo Python 3.10 이상을 설치한 뒤 다시 실행해 주세요.
pause
