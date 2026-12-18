@echo off
title Instalasi KLS - KangToa Lokal Server
echo ===================================================
echo   Memulai Instalasi KLS (KangToa Lokal Server)
echo ===================================================

python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python tidak ditemukan. Instal Python 3.10+ terlebih dahulu.
    pause
    exit /b 1
)

echo [1/4] Membuat virtual environment...
python -m venv venv

echo [2/4] Menginstal dependensi aplikasi...
call venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
if %errorlevel% neq 0 (
    echo [ERROR] Gagal menginstal dependensi Python. Periksa koneksi internet Anda.
    pause
    exit /b 1
)

echo [3/4] Membuat peluncur latar belakang (run_kls.bat)...
(
echo @echo off
echo cd /d "%%~dp0"
echo start "" venv\Scripts\pythonw.exe main.py
) > run_kls.bat

echo [4/4] Membuat shortcut di Desktop Windows...
powershell -NoProfile -Command "$ws = New-Object -ComObject WScript.Shell; $s = $ws.CreateShortcut([Environment]::GetFolderPath('Desktop') + '\KLS - KangToa Lokal Server.lnk'); $s.TargetPath = '%~dp0run_kls.bat'; $s.WorkingDirectory = '%~dp0'; if (Test-Path '%~dp0assets\logo-kangtoa.ico') { $s.IconLocation = '%~dp0assets\logo-kangtoa.ico' }; $s.Save()"

echo ===================================================
echo   Instalasi Selesai! Membuka KLS sekarang...
echo ===================================================
start "" venv\Scripts\pythonw.exe main.py
exit