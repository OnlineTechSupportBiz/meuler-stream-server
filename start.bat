@echo off
REM MIT License
REM Copyright (c) 2026 Online Tech Support LLC
REM Double-click to start Meuler. Asks for your TikTok handle the first time.
setlocal
cd /d "%~dp0"

if not exist "data" mkdir "data"
if exist "data\handle.txt" set /p MEULER_TIKTOK_USER=<"data\handle.txt"
if "%MEULER_TIKTOK_USER%"=="" (
    set /p MEULER_TIKTOK_USER=Enter your TikTok handle ^(without the @^): 
    >"data\handle.txt" echo %MEULER_TIKTOK_USER%
)

call "%~dp0meuler.bat" serve
