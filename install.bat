@echo off
setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul 2>&1
title Instalasi KLS - KangToa Lokal Server

echo ===================================================
echo   Instalasi KLS (KangToa Lokal Server)
echo ===================================================
echo.

rem --- Tentukan lokasi sumber & target instalasi standar ---
set "SCRIPT_DIR=%~dp0"
if "%SCRIPT_DIR:~-1%"=="\" set "SCRIPT_DIR=%SCRIPT_DIR:~0,-1%"
set "TARGET_DIR=%USERPROFILE%\Documents\KLS"
set "INSTALL_DIR=%TARGET_DIR%"

rem --- [1/5] Validasi berkas & rapikan ke %USERPROFILE%\Documents\KLS ---
echo [1/5] Memeriksa lokasi dan berkas instalasi...

if not exist "%SCRIPT_DIR%\main.py" goto :err_incomplete_files
if not exist "%SCRIPT_DIR%\requirements.txt" goto :err_incomplete_files

if /i "%SCRIPT_DIR%"=="%TARGET_DIR%" (
    echo [OK] Lokasi instalasi sudah sesuai: %INSTALL_DIR%
) else (
    echo [INFO] Skrip dijalankan dari: %SCRIPT_DIR%
    echo [INFO] Merapikan dan menyalin berkas aplikasi ke: %TARGET_DIR%
    if not exist "%TARGET_DIR%" (
        mkdir "%TARGET_DIR%" >nul 2>&1
        if errorlevel 1 goto :err_mkdir
    )
    robocopy "%SCRIPT_DIR%" "%TARGET_DIR%" /E /R:2 /W:1 /XD venv __pycache__ .pytest_cache "%TARGET_DIR%" /XF *.pyc *.tmp /NFL /NDL /NJH /NJS /NP >nul
    set "ROBO_CODE=!errorlevel!"
    if !ROBO_CODE! GEQ 8 goto :err_robocopy
    if not exist "%TARGET_DIR%\main.py" goto :err_robocopy
    echo [OK] Berkas aplikasi berhasil disalin rapi ke: %INSTALL_DIR%
)

cd /d "%INSTALL_DIR%"
if errorlevel 1 goto :err_cd
echo.

rem --- [2/5] Cek Python 3.10+ (PATH, py launcher, dan fallback path standar) ---
echo [2/5] Memeriksa instalasi Python 3.10 atau lebih baru...
call :find_python
if defined PYTHON_EXE goto :python_ready

echo [INFO] Python 3.10+ belum terdeteksi di PATH maupun folder instalasi standar.
where winget >nul 2>&1
if errorlevel 1 goto :err_no_python

echo [INFO] Mencoba memasang Python 3.12 secara otomatis melalui winget...
winget install --id Python.Python.3.12 -e --source winget --accept-package-agreements --accept-source-agreements
call :find_python
if not defined PYTHON_EXE goto :err_no_python

:python_ready
echo [OK] Python terverifikasi: %PY_VER%
echo      Lokasi: %PYTHON_EXE%
echo.

rem --- [3/5] Membuat atau memverifikasi virtual environment ---
echo [3/5] Menyiapkan virtual environment (venv)...
set "VENV_PY=%INSTALL_DIR%\venv\Scripts\python.exe"
set "VENV_PYW=%INSTALL_DIR%\venv\Scripts\pythonw.exe"

if not exist "%VENV_PY%" goto :create_venv
"%VENV_PY%" -c "import sys; assert sys.hexversion>=0x030a0000" >nul 2>&1
if not errorlevel 1 (
    echo [OK] Virtual environment sudah tersedia dan valid: %INSTALL_DIR%\venv
    goto :venv_ready
)
echo [INFO] Virtual environment lama tidak valid, membuat ulang...
rmdir /s /q "%INSTALL_DIR%\venv" >nul 2>&1

:create_venv
"%PYTHON_EXE%" -m venv "%INSTALL_DIR%\venv"
if errorlevel 1 goto :err_venv
if not exist "%VENV_PY%" goto :err_venv
echo [OK] Virtual environment berhasil dibuat: %INSTALL_DIR%\venv

:venv_ready
echo.

rem --- [4/5] Memasang & memverifikasi dependensi Python ---
echo [4/5] Memasang dependensi aplikasi dari requirements.txt...
"%VENV_PY%" -m pip install --upgrade pip
if errorlevel 1 (
    echo [PERINGATAN] Pembaruan pip dilewati, melanjutkan instalasi dependensi utama...
)

"%VENV_PY%" -m pip install --default-timeout=120 --retries=10 -r "%INSTALL_DIR%\requirements.txt"
if errorlevel 1 goto :err_pip

echo [INFO] Memverifikasi modul inti (PySide6, requests, Pillow)...
"%VENV_PY%" -c "import PySide6, requests, PIL" >nul 2>&1
if errorlevel 1 goto :err_verify_deps
echo [OK] Seluruh dependensi berhasil dipasang dan terverifikasi.
echo.

rem --- [5/5] Membuat peluncur (run_kls.bat) & Pintasan Desktop ---
echo [5/5] Membuat peluncur latar belakang dan pintasan Desktop...
(
    echo @echo off
    echo cd /d "%%~dp0"
    echo start "" "%%~dp0venv\Scripts\pythonw.exe" "%%~dp0main.py"
) > "%INSTALL_DIR%\run_kls.bat"

if not exist "%INSTALL_DIR%\run_kls.bat" goto :err_launcher
echo [OK] Peluncur berhasil dibuat: %INSTALL_DIR%\run_kls.bat

powershell -NoProfile -ExecutionPolicy Bypass -Command "$dir = $env:INSTALL_DIR; $lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'KLS - KangToa Lokal Server.lnk'; $ws = New-Object -ComObject WScript.Shell; $s = $ws.CreateShortcut($lnk); $s.TargetPath = Join-Path $dir 'run_kls.bat'; $s.WorkingDirectory = $dir; $ico = Join-Path $dir 'assets\logo-kangtoa.ico'; if (Test-Path $ico) { $s.IconLocation = $ico }; $s.Save(); if (-not (Test-Path $lnk)) { exit 1 }"
if errorlevel 1 (
    echo [PERINGATAN] Pintasan Desktop gagal dibuat otomatis ^(kemungkinan dibatasi antivirus/izin folder^).
    echo              Anda tetap dapat membuka KLS lewat: %INSTALL_DIR%\run_kls.bat
) else (
    echo [OK] Pintasan Desktop berhasil dibuat: KLS - KangToa Lokal Server
)

echo.
echo ===================================================
echo   INSTALASI KLS BERHASIL!
echo ===================================================
echo   Folder Aplikasi : %INSTALL_DIR%
echo   Versi Python    : %PY_VER%
echo   Peluncur        : %INSTALL_DIR%\run_kls.bat
echo   Pintasan Desktop: KLS - KangToa Lokal Server
echo ===================================================
echo.
echo [INFO] Membuka KLS (KangToa Lokal Server) sekarang...

if exist "%VENV_PYW%" (
    start "" "%VENV_PYW%" "%INSTALL_DIR%\main.py"
) else (
    start "" "%VENV_PY%" "%INSTALL_DIR%\main.py"
)

timeout /t 4 /nobreak >nul
exit /b 0

rem ===================================================
rem Subrutin: Pencarian dan Validasi Python 3.10+
rem ===================================================
:find_python
set "PYTHON_EXE="
set "PY_VER="

for /f "delims=" %%P in ('where python 2^>nul') do (
    if not defined PYTHON_EXE call :validate_python "%%P"
)
if defined PYTHON_EXE exit /b 0

for /f "delims=" %%P in ('py -3 -c "import sys; print(sys.executable)" 2^>nul') do (
    if not defined PYTHON_EXE call :validate_python "%%P"
)
if defined PYTHON_EXE exit /b 0

for %%C in (
    "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python310\python.exe"
    "%ProgramFiles%\Python312\python.exe"
    "%ProgramFiles%\Python311\python.exe"
    "%ProgramFiles%\Python313\python.exe"
    "%ProgramFiles%\Python310\python.exe"
) do (
    if not defined PYTHON_EXE (
        if exist %%C call :validate_python %%C
    )
)
if defined PYTHON_EXE exit /b 0
exit /b 1

:validate_python
set "_CAND=%~1"
if not exist "%_CAND%" exit /b 1
echo "%_CAND%" | findstr /i "\\WindowsApps\\" >nul && exit /b 1
"%_CAND%" -c "import sys; assert sys.hexversion>=0x030a0000" >nul 2>&1
if errorlevel 1 exit /b 1
for /f "delims=" %%V in ('"%_CAND%" --version 2^>^&1') do set "PY_VER=%%V"
set "PYTHON_EXE=%_CAND%"
exit /b 0

rem ===================================================
rem Penanganan Error (Bahasa Indonesia Jelas & Informatif)
rem ===================================================
:err_incomplete_files
echo.
echo [ERROR] Berkas instalasi KLS tidak lengkap di folder: %SCRIPT_DIR%
echo         Alasan: File main.py atau requirements.txt tidak ditemukan.
echo         Tindak lanjut:
echo         - Jika Anda mengunduh file .ZIP dari GitHub, klik kanan file .zip
echo           lalu pilih "Extract All..." terlebih dahulu.
echo         - Setelah diekstrak, jalankan install.bat dari dalam folder hasil ekstrak
echo           (jangan jalankan langsung dari dalam pratinjau file .zip).
echo.
pause
exit /b 1

:err_mkdir
echo.
echo [ERROR] Gagal membuat folder instalasi: %TARGET_DIR%
echo         Alasan: Izin tulis ke folder Documents ditolak atau diblokir antivirus.
echo         Tindak lanjut: Pastikan akun Windows memiliki izin tulis ke folder Documents
echo         dan periksa pengaturan Windows Security / Controlled Folder Access.
echo.
pause
exit /b 1

:err_robocopy
echo.
echo [ERROR] Gagal menyalin berkas aplikasi ke: %TARGET_DIR% (kode robocopy: !ROBO_CODE!)
echo         Alasan: Berkas sedang dikunci aplikasi lain, izin ditolak, atau disk penuh.
echo         Tindak lanjut: Tutup aplikasi KLS jika sedang berjalan, pastikan ruang disk
echo         mencukupi, lalu jalankan kembali install.bat.
echo.
pause
exit /b 1

:err_cd
echo.
echo [ERROR] Gagal berpindah ke folder instalasi: %INSTALL_DIR%
echo         Tindak lanjut: Periksa izin akses folder tersebut lalu ulangi instalasi.
echo.
pause
exit /b 1

:err_no_python
echo.
echo [ERROR] Python 3.10 atau lebih baru tidak ditemukan di komputer ini.
echo         Alasan: Python belum terpasang di PATH maupun folder standar (3.12/3.11),
echo         dan pemasangan otomatis lewat winget tidak tersedia atau gagal.
echo         Tindak lanjut:
echo         1. Unduh Python 3.12 resmi di https://www.python.org/downloads/
echo         2. Saat instalasi, WAJIB centang opsi "Add python.exe to PATH".
echo         3. Setelah selesai, jalankan kembali install.bat.
echo.
pause
exit /b 1

:err_venv
echo.
echo [ERROR] Gagal membuat virtual environment Python di: %INSTALL_DIR%\venv
echo         Alasan: Modul venv tidak lengkap, ruang disk penuh, atau diblokir antivirus.
echo         Tindak lanjut: Pastikan instalasi Python lengkap dan folder Documents\KLS
echo         tidak diblokir antivirus, lalu jalankan kembali install.bat.
echo.
pause
exit /b 1

:err_pip
echo.
echo [ERROR] Gagal memasang dependensi Python dari requirements.txt (PySide6, requests, Pillow).
echo         Alasan: Koneksi internet tidak stabil/terputus, error SSL (misalnya DECRYPTION_FAILED_OR_BAD_RECORD_MAC),
echo         atau akses ke pypi.org diblokir firewall/proxy.
echo         Tindak lanjut:
echo         1. Coba jalankan ulang install.bat (cache pip otomatis menyimpan paket yang sudah terunduh).
echo         2. Jika masih gagal saat mengunduh paket besar seperti PySide6, beralih sementara ke
echo            koneksi yang lebih stabil (kabel LAN atau hotspot HP), lalu jalankan kembali install.bat.
echo.
pause
exit /b 1

:err_verify_deps
echo.
echo [ERROR] Dependensi selesai diunduh, tetapi verifikasi modul inti gagal.
echo         Alasan: Instalasi paket (PySide6/requests/Pillow) di dalam venv tidak sempurna.
echo         Tindak lanjut: Hapus folder "%INSTALL_DIR%\venv", lalu jalankan kembali install.bat.
echo.
pause
exit /b 1

:err_launcher
echo.
echo [ERROR] Gagal membuat berkas peluncur: %INSTALL_DIR%\run_kls.bat
echo         Alasan: Izin tulis ditolak atau diblokir antivirus.
echo         Tindak lanjut: Periksa izin folder "%INSTALL_DIR%" lalu ulangi instalasi.
echo.
pause
exit /b 1
