@echo off
cd /d "%~dp0"
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% -c "import sys;sys.exit(sys.version_info < (3,10))"
if errorlevel 1 (
 echo Python 3.10 or newer is required. Visit https://www.python.org/downloads/
 pause
 exit /b 1
)
if not exist .env copy .env.example .env >nul
echo 1. Start local demo
echo 2. Configure sponsor services and launch
echo 3. Launch with saved settings
choice /c 123 /n /m "Choose 1, 2 or 3: "
if errorlevel 3 goto launch
if errorlevel 2 goto setup
%PY% replay.py --local
goto end
:setup
if not exist .venv\Scripts\python.exe %PY% -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto end
echo Save your keys in Notepad and close it to continue.
start "" /wait notepad.exe "%CD%\.env"
:launch
if exist .venv\Scripts\python.exe set "PY=.venv\Scripts\python.exe"
%PY% replay.py
:end
pause
