@echo off
chcp 65001 >nul
setlocal
"%~dp0runtime\python.exe" -I -X utf8 -B "%~dp0portable\launcher.py" start
if errorlevel 1 pause
endlocal
