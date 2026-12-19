@echo off
REM MIT License
REM Copyright (c) 2026 Online Tech Support LLC
REM One-time setup for Windows. Double-click this file.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1" %*
exit /b %ERRORLEVEL%
