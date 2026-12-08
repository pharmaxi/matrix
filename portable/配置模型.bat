@echo off
chcp 65001 >nul
setlocal
"%~dp0runtime\python.exe" -I -X utf8 -B "%~dp0portable\launcher.py" settings
if errorlevel 1 pause
endlocal
