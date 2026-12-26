@echo off
rem Kirat launcher for Windows. Tries the py launcher, then python, then python3.
set "KIRAT_DIR=%~dp0"
where py >nul 2>&1
if not errorlevel 1 (
    py -3 "%KIRAT_DIR%kirat.py" %*
    exit /b %errorlevel%
)
where python >nul 2>&1
if not errorlevel 1 (
    python "%KIRAT_DIR%kirat.py" %*
    exit /b %errorlevel%
)
where python3 >nul 2>&1
if not errorlevel 1 (
    python3 "%KIRAT_DIR%kirat.py" %*
    exit /b %errorlevel%
)
echo Kirat needs Python 3.9 or newer. Install it from https://python.org 1>&2
exit /b 127
