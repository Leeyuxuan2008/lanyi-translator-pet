@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if errorlevel 1 (
    echo Python Launcher was not found. Install Python 3 and enable the launcher.
    pause
    exit /b 1
)

py -3 -m venv .venv
if errorlevel 1 goto :error

".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :error

echo.
echo Lanyi is ready. Configure your Kimi API Key with the mouse middle button.
wscript.exe "helper\启动蓝译助手.vbs"
exit /b 0

:error
echo.
echo Installation failed. Check the messages above and try again.
pause
exit /b 1
