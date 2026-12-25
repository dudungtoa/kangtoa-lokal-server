<p align="center">
  <img src="assets/logo-kangtoa.png" width="130" alt="Logo KLS KangToa Lokal Server" />
</p>

<h1 align="center">KLS (KangToa Lokal Server)</h1>

<p align="center">
  <strong>Solusi Utilitas Jaringan Kantor, Otomasi Sharing Printer, Transfer File Lokal, dan Kendali Server Jarak Jauh Berbasis Open Source.</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Version-0.2.7--beta-2AABEE?style=flat-square" alt="Version" />
  <img src="https://img.shields.io/badge/License-MIT-22C55E?style=flat-square" alt="License" />
  <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20Linux%20VPS-0F172A?style=flat-square" alt="Platform" />
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square" alt="Python" />
</p>

---

## Latar Belakang dan Tujuan Pembuatan
Operasional kantor sering terhambat oleh masalah jaringan yang berulang. Koneksi Wi-Fi melambat tanpa indikator jelas, sharing printer Windows gagal tersambung setelah pembaruan sistem, dan pengiriman file antar perangkat menuntut kabel atau aplikasi tambahan yang rumit.

Saya membangun **KLS (KangToa Lokal Server)** sebagai proyek open source gratis agar tim kantor, toko ritel, sekolah, maupun instansi dapat mengelola jaringan lokal dari satu aplikasi desktop yang ringan tanpa biaya lisensi.

## Fitur Utama
* **Antarmuka Modern (Mode Minimalis dan Mode Normal):** Mendukung Dark Mode dan Light Mode dengan desain ala Telegram dan macOS. Pengguna dapat mengecilkan aplikasi menjadi bilah melayang (floating pill) yang bebas berpindah posisi di layar.
* **Ping Monitor Real-Time:** Memantau latensi koneksi internet setiap 3 detik ke server publik (`1.1.1.1` dan `8.8.8.8`) memakai indikator warna hijau, kuning, dan merah.
* **Speed Test Terintegrasi:** Mengukur kecepatan unduh (download), unggah (upload), latensi, nama ISP, dan IP publik langsung dari aplikasi.
* **Panduan Kontekstual (`?`):** Menyediakan tombol bantuan di setiap kartu fitur untuk menjelaskan fungsi, syarat aktif, dan langkah penggunaan.
* **Auto-Update GitHub dan Uninstall Bersih:** Memeriksa versi terbaru langsung dari GitHub serta menyediakan tombol uninstall di menu Tentang (termasuk file cadangan `uninstall.bat`).

## Peta Jalan Pengembangan (Roadmap)
* **Fase 1 (`v0.1.0-alpha` - Selesai):** Fondasi UI modern (Dark/Light Mode, Floating Pill), Ping Monitor, Speed Test, Panduan Pengguna, Kredit Pengembang, Auto-Update GitHub, dan opsi Uninstall bersih.
* **Fase 2 (`v0.2.0-beta`):** Otomasi Sharing Printer lokal (Auto-Role Host/Client, filter printer virtual, perbaikan firewall dan registry) serta transfer file dan folder yang kompatibel dengan protokol LocalSend.
* **Fase 3 (`v0.3.0-beta`):** Kontrol jadwal Auto-Reboot Router (terkunci hingga kredensial diverifikasi) dan sinkronisasi folder terjadwal ke Google Drive di luar jam kerja.
* **Fase 4 (`v1.0.0`):** Jembatan VPS (Bridge Mode) untuk kendali lintas cabang, relay file besar di atas 100 MB, cetak jarak jauh lintas jaringan, dan installer Windows `.exe`.

## Cara Instalasi (Windows)

Pilih salah satu dari dua metode instalasi di bawah ini. Seluruh aplikasi akan dipasang rapi di folder `%USERPROFILE%\Documents\KLS` beserta pintasan Desktop **KLS - KangToa Lokal Server**.

### Opsi A — Instalasi Otomatis lewat CMD / PowerShell (1 Baris Copas)

Cocok untuk Admin IT, volunteer, maupun pengguna yang ingin serba otomatis. Perintah di bawah ini **aman dijalankan meskipun CMD/PowerShell dibuka sebagai Administrator** (otomatis keluar dari `C:\Windows\system32`), langsung mengarah ke `%USERPROFILE%\Documents\KLS`, otomatis mengecek & memasang **Git** dan **Python 3.12** via `winget` jika belum ada (tanpa perlu restart CMD), melakukan `git clone` / `git pull`, lalu menjalankan `install.bat`.

**1. Menggunakan Command Prompt (CMD):**

Buka **Command Prompt (CMD)**, salin seluruh perintah satu baris berikut, tempel, lalu tekan **Enter**:

```cmd
if not exist "%USERPROFILE%\Documents" mkdir "%USERPROFILE%\Documents" & cd /d "%USERPROFILE%\Documents" & (where git >nul 2>&1 || if not exist "C:\Program Files\Git\cmd\git.exe" winget install --id Git.Git -e --source winget --accept-package-agreements --accept-source-agreements) & set "PATH=C:\Program Files\Git\cmd;%LOCALAPPDATA%\Programs\Git\cmd;%LOCALAPPDATA%\Programs\Python\Python312;%LOCALAPPDATA%\Programs\Python\Python311;%ProgramFiles%\Python312;%ProgramFiles%\Python311;%PATH%" & (python -c "import sys; assert sys.hexversion>=0x030a0000" >nul 2>&1 || winget install --id Python.Python.3.12 -e --source winget --accept-package-agreements --accept-source-agreements) & (if exist "%USERPROFILE%\Documents\KLS\.git" (git -C "%USERPROFILE%\Documents\KLS" pull) else (git clone https://github.com/dudungtoa/kangtoa-lokal-server.git "%USERPROFILE%\Documents\KLS")) && cd /d "%USERPROFILE%\Documents\KLS" && install.bat
```

**2. Menggunakan Windows PowerShell / Terminal:**

Jika Anda memakai **PowerShell** atau **Windows Terminal**, gunakan perintah satu baris berikut:

```powershell
$d="$env:USERPROFILE\Documents\KLS"; New-Item -ItemType Directory -Force -Path "$env:USERPROFILE\Documents" | Out-Null; Set-Location "$env:USERPROFILE\Documents"; if(-not (Get-Command git -ErrorAction SilentlyContinue) -and -not (Test-Path "C:\Program Files\Git\cmd\git.exe")){ winget install --id Git.Git -e --source winget --accept-package-agreements --accept-source-agreements }; $env:Path="C:\Program Files\Git\cmd;$env:LOCALAPPDATA\Programs\Git\cmd;$env:LOCALAPPDATA\Programs\Python\Python312;$env:LOCALAPPDATA\Programs\Python\Python311;$env:ProgramFiles\Python312;$env:ProgramFiles\Python311;$env:Path"; $pyOk=$false; try{ & python -c "import sys; assert sys.hexversion>=0x030a0000" 2>$null; if($LASTEXITCODE -eq 0){$pyOk=$true} }catch{}; if(-not $pyOk){ winget install --id Python.Python.3.12 -e --source winget --accept-package-agreements --accept-source-agreements }; if(Test-Path "$d\.git"){ & git -C $d pull } else { & git clone https://github.com/dudungtoa/kangtoa-lokal-server.git $d }; if($LASTEXITCODE -eq 0){ Set-Location $d; & .\install.bat }
```

> **Catatan:** Setelah `install.bat` selesai, virtual environment, seluruh dependensi, peluncur `run_kls.bat`, dan pintasan Desktop akan siap dan aplikasi KLS akan langsung terbuka otomatis.

---

### Opsi B — Instalasi Manual via Download ZIP (Tanpa CMD)

Cocok untuk pengguna awam yang tidak ingin membuka Command Prompt sama sekali:

1. Di halaman GitHub repositori ini (`https://github.com/dudungtoa/kangtoa-lokal-server`), klik tombol hijau **`<> Code`** di kanan atas daftar file.
2. Pilih menu **`Download ZIP`** dan tunggu hingga file `kangtoa-lokal-server-main.zip` selesai diunduh.
3. Buka folder **`Downloads`** di File Explorer, klik kanan file `kangtoa-lokal-server-main.zip`, lalu pilih **`Extract All...`** (Ekstrak Semua) dan klik **`Extract`**.
   > *Penting: Jangan langsung mengklik `install.bat` dari dalam pratinjau file `.zip` tanpa mengekstraknya terlebih dahulu.*
4. *(Opsional)* Pindahkan isi folder hasil ekstrak ke `Documents\KLS`, **atau langsung saja buka folder hasil ekstrak** karena `install.bat` akan otomatis menyalin dan merapikan aplikasi ke `%USERPROFILE%\Documents\KLS`.
5. Klik dua kali file **`install.bat`** di dalam folder hasil ekstrak.
6. **Jika muncul jendela peringatan biru Windows Defender SmartScreen (*"Windows protected your PC"*):**
   - Peringatan ini wajar untuk skrip open source yang belum memakai sertifikat komersial Windows.
   - Klik tulisan **`More info`** (*Info selengkapnya*), lalu klik tombol **`Run anyway`** (*Tetap jalankan*).
7. Tunggu hingga proses instalasi selesai:
   - Skrip otomatis mengecek Python 3.10+ (dan memasang Python 3.12 lewat `winget` jika belum terpasang), menyiapkan virtual environment, mengunduh dependensi, membuat pintasan Desktop **KLS - KangToa Lokal Server**, lalu langsung membuka aplikasi KLS.
   - Jika komputer tidak memiliki `winget` dan belum terpasang Python, skrip akan menampilkan tautan unduhan Python 3.12 resmi beserta panduan singkatnya.

## Kontribusi Open Source
Proyek ini memakai lisensi **MIT License**. Anda bebas mengunduh, memakai di kantor, memodifikasi, dan mengirim fitur baru lewat Pull Request di repositori ini.

## Pengembang dan Konsultasi Proyek
**KangToa** mengembangkan proyek ini secara terbuka. Kunjungi tautan berikut untuk konsultasi sistem jaringan, otomasi alur kerja kantor, atau kolaborasi perangkat lunak:

* **Portofolio dan Kontak:** https://dudungtoa.github.io/my-cv/
* **Repositori GitHub:** https://github.com/dudungtoa/kangtoa-lokal-server
