@echo off
setlocal EnableExtensions DisableDelayedExpansion
rem ColorsChat 8-Ball. Use an existing interpreter from PATH, without elevation.
set "PYTHON_MANAGER_AUTOMATIC_INSTALL=false"
set "PYLAUNCHER_ALLOW_INSTALL="
set "PYLAUNCHER_ALWAYS_INSTALL="
set "option="
if not "%~2"=="" goto usage
if "%~1"=="--check" set "option=--check"
if not "%~1"=="" if not defined option goto usage
set "tool=%~dp0contact8.py"
if not exist "%tool%" goto missing
for %%P in (py.exe) do set "launcher=%%~$PATH:P"
if not defined launcher goto python
"%launcher%" -3 -I -B -c "import sqlite3, sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
if errorlevel 1 goto python
"%launcher%" -3 -I -B "%tool%" install windows %option%
exit /b %errorlevel%

:python
for %%P in (python.exe) do set "launcher=%%~$PATH:P"
if not defined launcher goto needpython
"%launcher%" -I -B -c "import sqlite3, sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
if errorlevel 1 goto needpython
"%launcher%" -I -B "%tool%" install windows %option%
exit /b %errorlevel%

:usage
echo Usage: install-windows.cmd [--check] 1>&2
exit /b 2

:missing
echo Extract the complete 8-Ball ZIP. Keep contact8.py beside this installer. 1>&2
exit /b 1

:needpython
echo 8-Ball needs Python 3.10 or newer with SQLite. See https://www.python.org/downloads/windows/ 1>&2
exit /b 1
