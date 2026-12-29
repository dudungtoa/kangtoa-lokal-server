& {
    $ErrorActionPreference = 'Continue'
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    } catch {}

    Write-Host '===================================================' -ForegroundColor Cyan
    Write-Host '  Setup Otomatis KLS (KangToa Lokal Server)' -ForegroundColor Cyan
    Write-Host '===================================================' -ForegroundColor Cyan
    Write-Host ''

    $docsDir    = Join-Path $env:USERPROFILE 'Documents'
    $installDir = Join-Path $docsDir 'KLS'
    $repoUrl    = 'https://github.com/dudungtoa/kangtoa-lokal-server.git'

    function Refresh-SessionPath {
        $machinePath = [Environment]::GetEnvironmentVariable('Path', 'Machine')
        $userPath    = [Environment]::GetEnvironmentVariable('Path', 'User')
        $extraPaths  = @(
            'C:\Program Files\Git\cmd',
            'C:\Program Files (x86)\Git\cmd',
            (Join-Path $env:LOCALAPPDATA 'Programs\Git\cmd'),
            (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312'),
            (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\Scripts'),
            (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python311'),
            (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python311\Scripts'),
            (Join-Path $env:ProgramFiles 'Python312'),
            (Join-Path $env:ProgramFiles 'Python312\Scripts'),
            (Join-Path $env:ProgramFiles 'Python311'),
            (Join-Path $env:ProgramFiles 'Python311\Scripts')
        )
        $parts = @()
        foreach ($p in $extraPaths) {
            if ($p -and (Test-Path $p)) { $parts += $p }
        }
        foreach ($raw in @($machinePath, $userPath, $env:Path)) {
            if ($raw) {
                foreach ($entry in ($raw -split ';')) {
                    if ($entry -and ($parts -notcontains $entry)) {
                        $parts += $entry
                    }
                }
            }
        }
        $env:Path = ($parts -join ';')
    }

    function Find-GitExe {
        $cmd = Get-Command git -ErrorAction SilentlyContinue
        if ($cmd -and (Test-Path $cmd.Source)) {
            return $cmd.Source
        }
        $candidates = @(
            'C:\Program Files\Git\cmd\git.exe',
            'C:\Program Files (x86)\Git\cmd\git.exe',
            (Join-Path $env:LOCALAPPDATA 'Programs\Git\cmd\git.exe')
        )
        foreach ($c in $candidates) {
            if (Test-Path $c) { return $c }
        }
        return $null
    }

    function Test-ValidPython {
        param([string]$Candidate)
        if (-not $Candidate -or -not (Test-Path $Candidate)) { return $false }
        if ($Candidate -match '\\WindowsApps\\') { return $false }
        try {
            & $Candidate -c "import sys; assert sys.hexversion>=0x030a0000" 2>$null
            return ($LASTEXITCODE -eq 0)
        } catch {
            return $false
        }
    }

    function Find-PythonExe {
        $cmds = Get-Command python -All -ErrorAction SilentlyContinue
        foreach ($c in $cmds) {
            if (Test-ValidPython $c.Source) { return $c.Source }
        }

        $pyLauncher = Get-Command py -ErrorAction SilentlyContinue
        if ($pyLauncher) {
            try {
                $pyPath = (& $pyLauncher.Source -3 -c "import sys; print(sys.executable)" 2>$null | Select-Object -First 1)
                if ($pyPath -and (Test-ValidPython $pyPath.Trim())) {
                    return $pyPath.Trim()
                }
            } catch {}
        }

        $candidates = @(
            (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'),
            (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python311\python.exe'),
            (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'),
            (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python310\python.exe'),
            (Join-Path $env:ProgramFiles 'Python312\python.exe'),
            (Join-Path $env:ProgramFiles 'Python311\python.exe'),
            (Join-Path $env:ProgramFiles 'Python313\python.exe'),
            (Join-Path $env:ProgramFiles 'Python310\python.exe')
        )
        foreach ($c in $candidates) {
            if (Test-ValidPython $c) { return $c }
        }
        return $null
    }

    # --- [1/5] Menyiapkan folder instalasi ---
    Write-Host "[1/5] Menyiapkan folder instalasi di $installDir..." -ForegroundColor Yellow
    try {
        if (-not (Test-Path $docsDir)) {
            New-Item -ItemType Directory -Force -Path $docsDir | Out-Null
        }
        if (-not (Test-Path $installDir)) {
            New-Item -ItemType Directory -Force -Path $installDir | Out-Null
        }
        Set-Location $docsDir
        Write-Host "[OK] Folder instalasi siap: $installDir" -ForegroundColor Green
    } catch {
        Write-Host "[ERROR] Gagal membuat atau mengakses folder: $installDir" -ForegroundColor Red
        Write-Host "        Alasan: $($_.Exception.Message)" -ForegroundColor Red
        Write-Host "        Tindak lanjut: Pastikan akun Windows memiliki izin tulis ke folder Documents dan tidak diblokir antivirus." -ForegroundColor Yellow
        return
    }
    Write-Host ''

    # --- [2/5] Memeriksa & memasang Git + konfigurasi OpenSSL ---
    Write-Host '[2/5] Memeriksa instalasi Git...' -ForegroundColor Yellow
    Refresh-SessionPath
    $gitExe = Find-GitExe

    if (-not $gitExe) {
        Write-Host '[INFO] Git belum terpasang. Memasang Git melalui winget...' -ForegroundColor Cyan
        $wingetCmd = Get-Command winget -ErrorAction SilentlyContinue
        if (-not $wingetCmd) {
            Write-Host '[ERROR] Git belum terpasang dan winget tidak ditemukan di komputer ini.' -ForegroundColor Red
            Write-Host '        Tindak lanjut: Pasang Git manual dari https://git-scm.com/download/win lalu jalankan ulang perintah setup ini.' -ForegroundColor Yellow
            return
        }
        & winget install --id Git.Git -e --source winget --accept-package-agreements --accept-source-agreements
        Refresh-SessionPath
        $gitExe = Find-GitExe
        if (-not $gitExe) {
            Write-Host '[ERROR] Pemasangan Git selesai/gagal, namun git.exe belum terdeteksi.' -ForegroundColor Red
            Write-Host '        Tindak lanjut: Tutup lalu buka kembali PowerShell dan jalankan ulang perintah setup ini, atau pasang Git dari https://git-scm.com/download/win.' -ForegroundColor Yellow
            return
        }
    }

    $gitVer = (& $gitExe --version 2>$null | Select-Object -First 1)
    Write-Host "[OK] Git terdeteksi: $gitVer ($gitExe)" -ForegroundColor Green

    Write-Host '[INFO] Mengatur Git SSL backend ke OpenSSL (mencegah error SEC_E_DECRYPT_FAILURE)...' -ForegroundColor Cyan
    & $gitExe config --global http.sslBackend openssl
    if ($LASTEXITCODE -eq 0) {
        Write-Host '[OK] Konfigurasi git config --global http.sslBackend openssl berhasil.' -ForegroundColor Green
    } else {
        Write-Host '[PERINGATAN] Gagal mengatur http.sslBackend openssl. Melanjutkan proses...' -ForegroundColor Yellow
    }
    Write-Host ''

    # --- [3/5] Memeriksa & memasang Python 3.10+ ---
    Write-Host '[3/5] Memeriksa instalasi Python 3.10 atau lebih baru...' -ForegroundColor Yellow
    $pythonExe = Find-PythonExe

    if (-not $pythonExe) {
        Write-Host '[INFO] Python 3.10+ belum terpasang. Memasang Python 3.12 melalui winget...' -ForegroundColor Cyan
        $wingetCmd = Get-Command winget -ErrorAction SilentlyContinue
        if (-not $wingetCmd) {
            Write-Host '[ERROR] Python 3.10+ belum terpasang dan winget tidak ditemukan di komputer ini.' -ForegroundColor Red
            Write-Host '        Tindak lanjut: Unduh Python 3.12 dari https://www.python.org/downloads/ (centang "Add python.exe to PATH"), lalu ulangi setup ini.' -ForegroundColor Yellow
            return
        }
        & winget install --id Python.Python.3.12 -e --source winget --accept-package-agreements --accept-source-agreements
        Refresh-SessionPath
        $pythonExe = Find-PythonExe
        if (-not $pythonExe) {
            Write-Host '[ERROR] Python 3.12 belum terdeteksi setelah pemasangan winget.' -ForegroundColor Red
            Write-Host '        Tindak lanjut: Tutup lalu buka kembali PowerShell dan ulangi setup ini, atau pasang Python 3.12 manual dari https://www.python.org/downloads/.' -ForegroundColor Yellow
            return
        }
    }

    $pyVer = (& $pythonExe --version 2>&1 | Select-Object -First 1)
    Write-Host "[OK] Python terverifikasi: $pyVer ($pythonExe)" -ForegroundColor Green
    Write-Host ''

    # --- [4/5] Mengunduh / memperbarui repositori KLS ---
    Write-Host "[4/5] Menyiapkan kode sumber KLS di $installDir..." -ForegroundColor Yellow
    $gitFolder = Join-Path $installDir '.git'

    if (Test-Path $gitFolder) {
        Write-Host '[INFO] Repositori Git sudah ada. Memperbarui kode terbaru (git pull)...' -ForegroundColor Cyan
        & $gitExe -C $installDir pull
        if ($LASTEXITCODE -ne 0) {
            Write-Host '[ERROR] Gagal menjalankan git pull pada folder KLS.' -ForegroundColor Red
            Write-Host '        Tindak lanjut: Periksa koneksi internet Anda (atau beralih sementara ke LAN/hotspot HP), lalu jalankan ulang perintah setup ini.' -ForegroundColor Yellow
            return
        }
    } else {
        $existingItems = @(Get-ChildItem -Force -Path $installDir -ErrorAction SilentlyContinue)
        if ($existingItems.Count -gt 0) {
            Write-Host "[ERROR] Folder $installDir sudah berisi file non-Git (misalnya bekas instalasi Download ZIP)." -ForegroundColor Red
            Write-Host "        Tindak lanjut: Jika ingin melanjutkan dari instalasi lama, jalankan langsung $installDir\install.bat." -ForegroundColor Yellow
            Write-Host "        Jika ingin instalasi bersih via Git, hapus atau ubah nama folder $installDir terlebih dahulu lalu ulangi perintah setup ini." -ForegroundColor Yellow
            return
        }
        Write-Host "[INFO] Mengunduh repositori KLS (git clone --depth 1)..." -ForegroundColor Cyan
        & $gitExe clone --depth 1 $repoUrl $installDir
        if ($LASTEXITCODE -ne 0) {
            Write-Host '[ERROR] Gagal mengunduh repositori KLS dari GitHub.' -ForegroundColor Red
            Write-Host '        Tindak lanjut:' -ForegroundColor Yellow
            Write-Host '        1. Jika muncul error SSL (SEC_E_DECRYPT_FAILURE), jalankan: git config --global http.sslBackend openssl' -ForegroundColor Yellow
            Write-Host '        2. Pastikan koneksi internet stabil (coba kabel LAN atau hotspot HP), lalu jalankan ulang perintah setup ini.' -ForegroundColor Yellow
            return
        }
    }

    $installBat = Join-Path $installDir 'install.bat'
    if (-not (Test-Path $installBat)) {
        Write-Host "[ERROR] File install.bat tidak ditemukan di $installDir setelah proses unduh." -ForegroundColor Red
        return
    }
    Write-Host "[OK] Repositori KLS siap di: $installDir" -ForegroundColor Green
    Write-Host ''

    # --- [5/5] Menjalankan install.bat ---
    Write-Host '[5/5] Menjalankan install.bat untuk memasang dependensi dan pintasan Desktop...' -ForegroundColor Yellow
    Set-Location $installDir
    & $installBat
    if ($LASTEXITCODE -eq 0) {
        Write-Host ''
        Write-Host '[OK] Seluruh proses setup.ps1 selesai.' -ForegroundColor Green
    } else {
        Write-Host ''
        Write-Host "[PERINGATAN] install.bat berhenti dengan kode keluar $LASTEXITCODE. Ikuti petunjuk di atas lalu jalankan ulang install.bat jika diperlukan." -ForegroundColor Yellow
    }
}
