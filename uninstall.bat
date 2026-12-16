@echo off
title Uninstall KLS - KangToa Lokal Server
echo ===================================================
echo   Uninstall KLS (KangToa Lokal Server)
echo ===================================================
set /p confirm="Yakin ingin menghapus KLS beserta pintasan Desktop? (Y/N): "
if /i not "%confirm%"=="Y" exit /b 0

set "TARGET_DIR=%~dp0"
if "%TARGET_DIR:~-1%"=="\" set "TARGET_DIR=%TARGET_DIR:~0,-1%"

taskkill /F /IM pythonw.exe >nul 2>&1
powershell -NoProfile -Command "$lnk = [Environment]::GetFolderPath('Desktop') + '\KLS - KangToa Lokal Server.lnk'; if (Test-Path $lnk) { Remove-Item $lnk -Force }"

set "TEMP_BAT=%TEMP%\kls_cmd_uninstall.bat"
(
echo @echo off
echo timeout /t 2 /nobreak ^>nul
echo rd /s /q "%TARGET_DIR%"
echo ^(goto^) 2^>nul ^& del "%%~f0"
) > "%TEMP_BAT%"

start "" /min cmd.exe /c "%TEMP_BAT%"
exit