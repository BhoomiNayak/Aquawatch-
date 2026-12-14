@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -File "%~dp0start_demo.ps1" -OpenDashboard
if errorlevel 1 pause
