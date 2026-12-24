@echo off
cd /d "%~dp0"
if not exist "main.py" goto missing
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" "main.py"
    exit /b
)
where pyw.exe >nul 2>&1
if not errorlevel 1 (
    start "" pyw.exe -3 "main.py"
    exit /b
)
where pythonw.exe >nul 2>&1
if not errorlevel 1 (
    start "" pythonw.exe "main.py"
    exit /b
)
echo Python not found. Install Python 3.14 with Tk.
pause
exit /b 1
:missing
echo Place Start.cmd next to main.py.
pause
exit /b 1
