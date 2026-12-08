@echo off
setlocal

set "SCRIPT_DIR=%~dp0"
set "GUI_SCRIPT=%SCRIPT_DIR%test_edge_gui.py"
set "PYTHONW_EXE=%LocalAppData%\Programs\Python\Python314\pythonw.exe"

if not exist "%GUI_SCRIPT%" (
    echo 鏈壘鍒板惎鍔ㄨ剼鏈細
    echo %GUI_SCRIPT%
    pause
    exit /b 1
)

if exist "%PYTHONW_EXE%" (
    start "" "%PYTHONW_EXE%" "%GUI_SCRIPT%"
    exit /b 0
)

where pyw >nul 2>nul
if %errorlevel%==0 (
    start "" pyw "%GUI_SCRIPT%"
    exit /b 0
)

where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw "%GUI_SCRIPT%"
    exit /b 0
)

echo 娌℃湁鎵惧埌鍙敤鐨?pythonw.exe銆?echo 璇峰厛瀹夎 Python锛屾垨鑰呮墜鍔ㄨ繍琛岋細
echo python "%GUI_SCRIPT%"
pause
exit /b 1
