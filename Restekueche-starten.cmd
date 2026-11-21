@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (
    py -3 -c "import sys, tkinter, sqlite3; sys.exit(sys.version_info < (3, 10))" >nul 2>nul
    if not errorlevel 1 goto launcher
)
for /f "delims=" %%P in ('where python.exe 2^>nul') do (
    echo "%%P" | findstr /I /C:"Microsoft\WindowsApps" >nul
    if errorlevel 1 (
        "%%P" -c "import sys, tkinter, sqlite3; sys.exit(sys.version_info < (3, 10))" >nul 2>nul
        if not errorlevel 1 (
            set "RESTEKUECHE_PYTHON=%%P"
            goto interpreter
        )
    )
)
if exist "%ProgramFiles%\IBM\SPSS Statistics\Python3\python.exe" (
    set "RESTEKUECHE_PYTHON=%ProgramFiles%\IBM\SPSS Statistics\Python3\python.exe"
    goto interpreter
)
echo Bitte Python ab Version 3.10 mit Tcl/Tk installieren.
echo Danach diese Datei erneut starten. Details stehen in der README.md.
pause
exit /b 1
:launcher
py -3 -B app.py
goto fertig
:interpreter
"%RESTEKUECHE_PYTHON%" -B app.py
:fertig
if errorlevel 1 (
    echo Das Programm wurde mit einem Fehler beendet.
    pause
    exit /b 1
)
