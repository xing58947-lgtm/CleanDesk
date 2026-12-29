@echo off
setlocal
set "PYTHONUTF8=1"
pushd "%~dp0" || exit /b 1
set "PY=py -3"
py -3 -c "import tkinter, sqlite3, sys; assert sys.version_info >= (3,10)" >nul 2>&1
if errorlevel 1 set "PY=python"
%PY% -m venv .build-env || goto failed
set "PY=.build-env\Scripts\python.exe"
"%PY%" -m pip install "pyinstaller>=6.16,<7" || goto failed
"%PY%" -m unittest discover -q || goto failed
"%PY%" build_windows.py || goto failed
"%PY%" verify_exe.py || goto failed
echo Done. Open dist\CleanDesk.exe
start "" explorer.exe "%CD%\dist"
goto finish
:failed
echo Build failed. Check Python, internet connection and messages above.
pause
popd
exit /b 1
:finish
pause
popd
