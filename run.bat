@echo off
REM Nova - Windows launcher (clean rebuild).
REM Requires Python 3.12 exactly. Creates .venv if needed, then
REM ALWAYS installs/upgrades requirements (existing installs get
REM new dependencies too) and fails loudly if anything breaks.
setlocal
cd /d "%~dp0"

set PY=
where py >nul 2>nul
if errorlevel 1 goto check_python
py -3.12 --version >nul 2>nul
if errorlevel 1 goto check_python
set PY=py -3.12
goto have_python

:check_python
where python >nul 2>nul
if errorlevel 1 goto no_python
python -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 12) else 1)" >nul 2>nul
if errorlevel 1 goto wrong_python
set PY=python
goto have_python

:no_python
echo Python 3.12 nahi mila. python.org se Python 3.12 install karein
echo (install ke waqt "Add python.exe to PATH" tick karein), phir
echo run.bat dobara chalayein.
pause
exit /b 1

:wrong_python
echo Nova ko Python 3.12 chahiye, lekin jo Python mila woh 3.12 nahi hai:
python --version
echo python.org se Python 3.12 install kar ke run.bat dobara chalayein.
pause
exit /b 1

:have_python
if exist .venv\Scripts\python.exe goto check_venv
echo Pehli dafa setup ho raha hai - .venv ban raha hai...
%PY% -m venv .venv
if errorlevel 1 goto venv_failed
goto ensure_deps

:check_venv
.venv\Scripts\python.exe -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 12) else 1)" >nul 2>nul
if errorlevel 1 goto venv_wrong_python
goto ensure_deps

:venv_wrong_python
echo Mojooda .venv Python 3.12 par nahi bana. Nova folder mein
echo .venv folder delete kar ke run.bat dobara chalayein.
pause
exit /b 1

:venv_failed
echo .venv nahi ban saka. Upar wala error check karein.
pause
exit /b 1

:ensure_deps
echo Dependencies check/install ho rahi hain...
.venv\Scripts\python.exe -m pip install --upgrade pip
if errorlevel 1 goto install_failed
.venv\Scripts\python.exe -m pip install --upgrade -r requirements.txt
if errorlevel 1 goto install_failed

.venv\Scripts\python.exe run.py %*
exit /b %ERRORLEVEL%

:install_failed
echo Dependencies install nahi ho sakin. Internet connection check
echo kar ke run.bat dobara chalayein. Upar wala error asal wajah hai.
pause
exit /b 1
