@echo off
cd /d "%~dp0"
echo Requires Node.js 22.12 or newer. Open http://localhost:15210 when ready.
call npx @alook/app onboard
pause
