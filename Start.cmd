@echo off
setlocal
pushd "%~dp0" || exit /b 1
if not exist "CleanDesk.py" goto extract
if not exist "organizer.py" goto extract
py -3 -c "import sys, tkinter, sqlite3; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
if not errorlevel 1 goto launcher
python -c "import sys, tkinter, sqlite3; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
if not errorlevel 1 goto python
echo Please install Python 3.10 or newer with Tcl/Tk from python.org and try again.
goto problem
:launcher
py -3 "CleanDesk.py"
if errorlevel 1 goto problem
goto done
:python
python "CleanDesk.py"
if errorlevel 1 goto problem
goto done
:extract
echo Extract all files from the ZIP before starting CleanDesk.
:problem
pause
:done
popd
endlocal
