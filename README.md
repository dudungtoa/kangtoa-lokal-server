$readme = @'
<p align="center">
  <img src="assets/logo-kangtoa.png" width="130" alt="Logo KLS KangToa Lokal Server" />
</p>

<h1 align="center">KLS (KangToa Lokal Server)</h1>

<p align="center">
  <strong>Solusi Utilitas Jaringan Kantor, Otomasi Sharing Printer, Transfer File Lokal, dan Kendali Server Jarak Jauh Berbasis Open Source.</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Version-0.1.0--alpha-2AABEE?style=flat-square" alt="Version" />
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

## Cara Instalasi Lewat CMD (Windows)
Pastikan komputer Anda sudah memasang **Git** dan **Python 3.10 atau versi lebih baru**. Buka **Command Prompt (CMD)**, salin perintah satu baris berikut, tempel, lalu tekan **Enter**:

```cmd
git clone [https://github.com/dudungtoa/kangtoa-lokal-server.git](https://github.com/dudungtoa/kangtoa-lokal-server.git) && cd kangtoa-lokal-server && install.bat
```

Skrip `install.bat` menyiapkan virtual environment, memasang seluruh dependensi, membuat peluncur `run_kls.bat`, menambahkan pintasan Desktop, dan langsung membuka aplikasi.

*(Catatan: Jika Anda memakai **Windows PowerShell** bawaan Windows 10, jalankan perintah ini: `git clone https://github.com/dudungtoa/kangtoa-lokal-server.git; cd kangtoa-lokal-server; .\install.bat`)*

## Kontribusi Open Source
Proyek ini memakai lisensi **MIT License**. Anda bebas mengunduh, memakai di kantor, memodifikasi, dan mengirim fitur baru lewat Pull Request di repositori ini.

## Pengembang dan Konsultasi Proyek
**KangToa** mengembangkan proyek ini secara terbuka. Kunjungi tautan berikut untuk konsultasi sistem jaringan, otomasi alur kerja kantor, atau kolaborasi perangkat lunak:

* **Portofolio dan Kontak:** https://dudungtoa.github.io/my-cv/
* **Repositori GitHub:** https://github.com/dudungtoa/kangtoa-lokal-server
'@
[System.IO.File]::WriteAllText((Join-Path (Get-Location) 'README.md'), $readme, (New-Object System.Text.UTF8Encoding($false)))