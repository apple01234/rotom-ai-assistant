@echo off
chcp 65001 >nul
cd /d "%~dp0\.."

echo [1/2] PyInstaller 설치 확인 중...
python -m pip install --upgrade pip pyinstaller
if %errorlevel% neq 0 (
  echo [오류] PyInstaller 설치에 실패했어요. Python이 설치돼 있는지 확인해 주세요.
  pause
  exit /b 1
)

echo [2/2] RotomLauncher.exe 단일 실행 파일 빌드 중 (고정 로토무 음성 5종 내장)...
python -m PyInstaller ^
  --noconfirm ^
  --clean ^
  --onefile ^
  --windowed ^
  --name RotomLauncher ^
  --paths launcher ^
  --hidden-import rotom_core ^
  --hidden-import rotom_canvas ^
  --distpath launcher\dist ^
  --workpath launcher\build ^
  --specpath launcher ^
  --add-data "gpt-sovits\ref;rotom_ref" ^
  launcher\rotom_launcher.py

if %errorlevel% neq 0 (
  echo [오류] EXE 빌드에 실패했어요.
  pause
  exit /b 1
)

echo.
echo [완료] 아래 파일이 생성됐어요:
echo   %cd%\launcher\dist\RotomLauncher.exe
echo.
pause
