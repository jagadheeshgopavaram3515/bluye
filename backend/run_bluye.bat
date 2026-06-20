@echo off
REM Launch Bluye with the Python that has all the packages installed.
REM Runtime state (memory_store / cache / logs) is redirected to D:\Bluye\data.
cd /d "%~dp0"
set "DATA_DIR=%~dp0..\data"
set "PYTHONPATH=%~dp0"
"d:\GenAi_Project\medibot\medibot-env\Scripts\python.exe" main.py
echo.
echo Bluye has stopped. Press any key to close.
pause >nul
