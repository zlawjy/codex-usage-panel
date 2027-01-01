@echo off
setlocal
cd /d "%~dp0"
where pyw.exe >nul 2>nul
if %errorlevel%==0 (
    start "" pyw.exe -3.14 "%~dp0panel.py"
    exit /b
)
where pythonw.exe >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw.exe "%~dp0panel.py"
    exit /b
)
echo Install Python 3.14 for Windows with Tkinter, then try again.
pause
