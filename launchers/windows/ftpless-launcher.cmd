@echo off
title ftpless
where ftpless >nul 2>&1
if %errorlevel%==0 (
    call ftpless
) else (
    call "%~dp0..\..\ftpless.cmd"
)
echo.
pause
