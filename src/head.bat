@echo off
rem = r"""
setlocal
title Progotify Storage Chor Finder
set "PY="
py -3 -c "import winreg" >nul 2>&1 && set "PY=py -3"
if not defined PY python -c "import winreg,sys;sys.exit(sys.version_info<(3,8))" >nul 2>&1 && set "PY=python"
if not defined PY for /d %%D in ("%LocalAppData%\Programs\Python\Python3*" "%ProgramFiles%\Python3*") do if exist "%%~D\python.exe" set PY="%%~D\python.exe"
if defined PY goto run
echo.
echo   Python was not found on this PC. It is free and needed only once.
choice /c YN /m "  Install Python 3.12 now using winget"
if errorlevel 2 goto nopy
winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
for /d %%D in ("%LocalAppData%\Programs\Python\Python3*") do if exist "%%~D\python.exe" set PY="%%~D\python.exe"
if defined PY goto run
:nopy
echo   Please install Python from python.org, then double-click this file again.
pause
exit /b 1
:run
%PY% -I -x "%~f0" %*
exit /b
"""
