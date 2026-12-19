@echo off
REM MIT License
REM Copyright (c) 2026 Online Tech Support LLC
REM Meuler Stream Server launcher for Windows. Same options as ./meuler:
REM   meuler.bat serve --user YOUR_HANDLE
REM   meuler.bat login --user YOUR_HANDLE
REM   meuler.bat --help
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Meuler is not set up yet. Running setup first...
    call "%~dp0setup.bat" -NoPause
    if errorlevel 1 (
        pause
        exit /b 1
    )
)

".venv\Scripts\python.exe" meuler.py %*
set "CODE=%ERRORLEVEL%"
if not "%CODE%"=="0" (
    echo.
    echo Meuler stopped with an error ^(code %CODE%^). See the message above.
    pause
)
exit /b %CODE%
