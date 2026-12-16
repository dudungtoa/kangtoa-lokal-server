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
Operasional kantor modern sering terhambat oleh masalah teknis yang berulang. Koneksi Wi-Fi tiba-tiba melambat tanpa indikator jelas, fitur sharing printer Windows gagal terhubung karena pembaruan sistem, dan pengiriman file antar perangkat membutuhkan kabel atau aplikasi pihak ketiga yang rumit.

Saya membangun **KLS (KangToa Lokal Server)** sebagai proyek open source gratis untuk menyatukan seluruh kebutuhan infrastruktur jaringan lokal ke dalam satu aplikasi desktop yang ringan. Aplikasi ini membantu tim operasional kantor, toko ritel, sekolah, maupun instansi mengelola jaringan secara mandiri tanpa biaya lisensi.

## Fitur Utama
* **Antarmuka Modern (Mode Minimalis & Mode Normal):** Mengadopsi desain ala Telegram dan macOS dengan dukungan tema Dark Mode dan Light Mode. Pengguna dapat mengecilkan aplikasi menjadi bilah melayang (floating pill) yang bebas digeser ke sudut layar mana saja.
* **Ping Monitor Real-Time:** Memantau latensi koneksi internet setiap 3 detik ke server publik (`1.1.1.1` dan `8.8.8.8`) menggunakan indikator warna hijau, kuning, dan merah.
* **Speed Test Terintegrasi:** Mengukur kecepatan unduh (download), unggah (upload), latensi, serta mendeteksi informasi ISP dan IP publik secara langsung.
* **Panduan Kontekstual (`?`):** Menyediakan tombol bantuan di setiap kartu fitur yang menjelaskan fungsi, syarat aktif, dan langkah penggunaan bagi pengguna pemula.

## Peta Jalan Pengembangan (Roadmap)
* **Fase 1 (`v0.1.0-alpha` - Selesai):** Fondasi UI modern (Dark/Light Mode, Floating Pill), Ping Monitor, Speed Test, Panduan Pengguna, dan Kredit Pengembang.
* **Fase 2 (`v0.2.0-beta`):** Otomasi Sharing Printer lokal (Auto-Role Host/Client, filter printer virtual, perbaikan firewall dan registry) serta transfer file dan folder yang kompatibel dengan protokol LocalSend.
* **Fase 3 (`v0.3.0-beta`):** Kontrol jadwal Auto-Reboot Router (terkunci hingga kredensial diverifikasi) dan sinkronisasi folder terjadwal ke Google Drive di luar jam kerja.
* **Fase 4 (`v1.0.0`):** Jembatan VPS (Bridge Mode) untuk kendali lintas cabang, relay file besar di atas 100 MB, cetak jarak jauh lintas jaringan, sistem auto-update GitHub, dan installer Windows `.exe`.

## Cara Instalasi Lewat CMD (Windows)
Pastikan komputer Anda sudah terpasang **Git** dan **Python 3.10 atau versi lebih baru**. Buka CMD atau PowerShell, lalu jalankan perintah berikut:

```bash
git clone [https://github.com/dudungtoa/kangtoa-lokal-server.git](https://github.com/dudungtoa/kangtoa-lokal-server.git)
cd kangtoa-lokal-server
install.bat