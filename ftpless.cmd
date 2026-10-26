@echo off
setlocal
set "ROOT=%~dp0"
set "PYTHONPATH=%ROOT%src;%PYTHONPATH%"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
chcp 65001 >nul 2>&1

if exist "%ROOT%.venv\Scripts\python.exe" (
    "%ROOT%.venv\Scripts\python.exe" -m ftpless %*
    goto :done
)

where py >nul 2>&1
if %errorlevel%==0 (
    py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>&1
    if not errorlevel 1 (
        py -3 -m ftpless %*
        goto :done
    )
)

where python >nul 2>&1
if %errorlevel%==0 (
    python -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>&1
    if not errorlevel 1 (
        python -m ftpless %*
        goto :done
    )
)

echo ftpless: Python 3.9+ was not found.
echo   Install it with:  winget install Python.Python.3.12
echo   or download from https://www.python.org/downloads/windows/
endlocal & exit /b 9009

:done
endlocal & exit /b %errorlevel%
