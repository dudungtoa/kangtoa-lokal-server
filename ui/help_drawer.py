from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget
)
from ui.styles import get_theme_qss

HELP_CONTENT = {
    "ping": {
        "title_id": "Panduan Pemantauan Ping",
        "title_en": "Ping Monitor Guide",
        "body_id": (
            "1. Angka ping menunjukkan seberapa cepat internet kantor merespons server 1.1.1.1.\n"
            "2. Hijau (< 60 ms): koneksi lancar dan stabil.\n"
            "3. Kuning (60 - 150 ms): agak lambat, biasanya ada unduhan besar atau sinyal Wi-Fi lemah.\n"
            "4. Merah (> 150 ms / Terputus): cek kabel LAN atau restart router kantor."
        ),
        "body_en": (
            "1. Ping shows how fast your office internet responds to 1.1.1.1.\n"
            "2. Green (< 60 ms): fast and stable connection.\n"
            "3. Yellow (60 - 150 ms): slightly slow, usually due to heavy downloads or weak Wi-Fi.\n"
            "4. Red (> 150 ms / Disconnected): check your LAN cable or restart the office router."
        ),
    },
    "speedtest": {
        "title_id": "Panduan Speed Test",
        "title_en": "Speed Test Guide",
        "body_id": (
            "1. Klik tombol MULAI untuk mengukur kecepatan Unduhan (Download) dan Unggahan (Upload).\n"
            "2. Untuk hasil akurat, hentikan sementara unduhan besar atau streaming di laptop ini.\n"
            "3. Hasil pengujian otomatis dicatat ke riwayat lokal."
        ),
        "body_en": (
            "1. Click START to measure your Download and Upload speeds.\n"
            "2. For accurate results, pause large downloads or video streams on this laptop.\n"
            "3. Results are automatically saved to your local history."
        ),
    },
    "printer": {
        "title_id": "Panduan Sharing Printer (Host, Client & Hybrid)",
        "title_en": "Printer Sharing Guide (Host, Client & Hybrid)",
        "body_id": (
            "1. PILIH MODE SETUP SESUAI PERAN KOMPUTER (Dropdown di bagian atas):\n"
            "• Mode Host: PC yang hanya membagikan printer USB/fisik miliknya sendiri.\n"
            "• Mode Client: Laptop yang hanya mencetak ke printer milik PC lain.\n"
            "• Mode Hybrid: PC yang mencolok printer sendiri SEKALIGUS mencetak ke printer PC lain "
            "(contoh: PC Kasir colok Printer A & PC Gudang colok Printer B — keduanya pilih Mode Hybrid).\n\n"
            "2. CARA MENGOPERASIKAN (CUKUP 3 LANGKAH):\n"
            "• Pilih mode di dropdown → klik tombol 'Terapkan Setup' (jika diminta akses Admin, klik Yes).\n"
            "• Di PC yang mencolok printer: klik tombol 'Share' pada printer yang ingin dibagikan.\n"
            "• Di PC/laptop yang ingin mencetak: tunggu nama Host muncul di bawah, lalu klik 'Sambung'.\n\n"
            "3. KEAMANAN & FALLBACK WINDOWS 11:\n"
            "• Pastikan Wi-Fi/LAN kantor berprofil 'Private' (otomatis diatur saat klik Terapkan Setup).\n"
            "• Disarankan membiarkan fitur 'Matikan Sharing Saat KLS Keluar' (ikon Gear ⚙) tetap AKTIF.\n"
            "• Jika Windows 11 24H2 di Client tetap memunculkan dialog 'Connect to 192.168.x.x' atau error 0x00000569: "
            "jalankan 'Terapkan Setup' (Mode Client/Hybrid) di Client; jika masih diminta sandi, isi User name akun PC Host "
            "atau 'Guest', centang 'Remember my password', lalu klik OK.\n\n"
            "4. KONTROL ANTRIAN & TIPS CETAK:\n"
            "• Di bagian Antrian Cetak, Host dapat Jeda, Lanjut, Batal, atau Ulangi (Restart) dokumen.\n"
            "• Untuk panduan memilih printer di Browser/Word/aplikasi label, klik 'Panduan Cetak Client'."
        ),
        "body_en": (
            "1. CHOOSE YOUR PC'S SETUP MODE (Top Dropdown):\n"
            "• Host Mode: PC that only shares its own physically connected printers.\n"
            "• Client Mode: Laptop that only prints to shared printers on other PCs.\n"
            "• Hybrid Mode: PC that shares its own printer AND prints to printers on other PCs "
            "(example: PC 1 has Printer A & PC 2 has Printer B — pick Hybrid Mode on both).\n\n"
            "2. HOW TO USE (3 SIMPLE STEPS):\n"
            "• Pick a mode in the dropdown → click 'Apply Setup' (approve Admin UAC if prompted).\n"
            "• On the PC with the printer: click 'Share' on each printer you want to share.\n"
            "• On the printing PC/laptop: wait for the Host to appear below, then click 'Connect'.\n\n"
            "3. SECURITY & WINDOWS 11 FALLBACK:\n"
            "• Keep your office Wi-Fi/LAN set to 'Private' (handled automatically by Apply Setup).\n"
            "• Keeping 'Stop Sharing When KLS Exits' ON (Gear icon ⚙) is recommended for safety.\n"
            "• If Windows 11 24H2 on a Client still shows 'Connect to 192.168.x.x' or error 0x00000569: "
            "run 'Apply Setup' (Client/Hybrid Mode) on the Client; if prompted for credentials, enter the Host account "
            "or 'Guest', check 'Remember my password', and click OK.\n\n"
            "4. QUEUE & PRINTING TIPS:\n"
            "• Hosts can Pause, Resume, Cancel, or Restart jobs in Print Queue.\n"
            "• Click 'Client Print Guide' for browser, Office, and label printer tips."
        ),
    },
    "host_setup": {
        "title_id": "Panduan 3 Mode Setup Printer",
        "title_en": "3-Mode Printer Setup Guide",
        "body_id": (
            "KAPAN MEMILIH MASING-MASING MODE?\n"
            "1. Mode Host (Hanya berbagi printer):\n"
            "   Pilih ini untuk PC khusus yang dicolok printer (misal PC server gudang/kasir) "
            "dan tidak perlu mencetak ke printer milik PC lain.\n"
            "   • Otomatis atur jaringan Private, Firewall File & Printer Sharing, izin anti-0x0000011b "
            "& bebas-password (Guest), bangun dari Offline, dan Restart Spooler.\n\n"
            "2. Mode Client (Hanya numpang cetak):\n"
            "   Pilih ini untuk laptop staf/admin yang tidak mencolok printer kabel USB, "
            "melainkan hanya menyambung ke printer PC lain.\n"
            "   • Otomatis atur jaringan Private, izin Client anti-0x0000011b / 0x00000569 / Guest SMB, "
            "bersihkan antrian macet, dan Restart Spooler.\n\n"
            "3. Mode Hybrid (Host + Client sekaligus):\n"
            "   Pilih ini bila komputer Anda mencolok Printer A DAN juga butuh mencetak ke Printer B "
            "yang tercolok di komputer rekan kerja dalam jaringan yang sama.\n"
            "   • Menjalankan seluruh pengaturan Host dan Client sekaligus dalam satu klik.\n\n"
            "CARA PAKAI:\n"
            "1. Pilih mode di dropdown (KLS otomatis merekomendasikan Mode Client jika 0 printer fisik, "
            "atau Mode Hybrid jika >=1 printer fisik).\n"
            "2. Klik tombol 'Terapkan Setup' lalu tunggu sampai 100%.\n"
            "3. Klik 'Share' pada printer Anda (Host) atau klik 'Sambung' pada printer rekan (Client).\n\n"
            "KEAMANAN & CATATAN:\n"
            "• Setup TIDAK otomatis men-share printer Anda — Anda tetap bebas memilih printer yang dibagikan.\n"
            "• Semua pengaturan bebas-password/Guest HANYA berjalan pada jaringan kantor berprofil Private.\n"
            "• Tetap aktifkan 'Matikan Sharing Saat KLS Keluar' di menu Pengaturan (⚙) demi keamanan.\n"
            "• Jika Windows 11 24H2 di Client tetap meminta sandi ('Connect to 192.168.x.x'), "
            "isi User name akun PC Host atau 'Guest', centang 'Remember my password', lalu klik OK."
        ),
        "body_en": (
            "WHEN TO CHOOSE EACH MODE?\n"
            "1. Host Mode (Share printers only):\n"
            "   Best for dedicated PCs with USB printers attached that don't need to print to other PCs.\n"
            "   • Configures Private network, File & Printer Sharing Firewall, anti-0x0000011b & Guest "
            "settings, clears Offline status, and restarts Print Spooler.\n\n"
            "2. Client Mode (Print to network only):\n"
            "   Best for staff laptops with no USB printer attached that only connect to shared printers.\n"
            "   • Configures Private network, Client anti-0x0000011b / 0x00000569 / Guest SMB rules, "
            "cleans stuck spooler jobs, and restarts Print Spooler.\n\n"
            "3. Hybrid Mode (Host + Client):\n"
            "   Best when your PC has Printer A attached AND also prints to Printer B on another PC "
            "in the same office network.\n"
            "   • Applies both Host and Client configurations together in one click.\n\n"
            "HOW TO OPERATE:\n"
            "1. Pick a mode (KLS auto-recommends Client Mode for 0 physical printers, or Hybrid Mode for >=1).\n"
            "2. Click 'Apply Setup' and wait until 100%.\n"
            "3. Click 'Share' on your local printer (Host) or 'Connect' on a shared printer (Client).\n\n"
            "SECURITY & FALLBACK:\n"
            "• Setup does NOT auto-share your printers — you choose which ones to share.\n"
            "• Passwordless/Guest settings ONLY run on Private networks.\n"
            "• Keep 'Stop Sharing When KLS Exits' enabled in Settings (⚙) for safety.\n"
            "• If Windows 11 24H2 still asks for credentials ('Connect to 192.168.x.x'), enter the Host "
            "Windows account or 'Guest', check 'Remember my password', and click OK."
        ),
    },
    "printer_client": {
        "title_id": "Panduan Cetak untuk Client (Pemula)",
        "title_en": "Client Printing Guide (Beginner)",
        "body_id": (
            "LANGKAH 0 (Cukup sekali di awal):\n"
            "• Di laptop Client ini, pilih 'Mode Client' (atau 'Mode Hybrid' jika laptop ini juga mencolok printer sendiri) "
            "pada dropdown atas, lalu klik 'Terapkan Setup' untuk mencegah error 0x0000011b / 0x00000569.\n"
            "• Setelah itu klik tombol 'Sambung' pada printer Host tujuan dan tunggu sampai muncul pesan berhasil terhubung.\n\n"
            "JIKA WINDOWS 11 TETAP MEMINTA USER NAME & PASSWORD ('Connect to 192.168.x.x'):\n"
            "   • Pastikan Wi-Fi/LAN di Host & Client sama-sama berprofil Private.\n"
            "   • Isi kolom 'User name' dengan nama akun Windows di PC Host, atau ketik 'Guest'.\n"
            "   • Isi kolom 'Password' akun PC Host (kosongkan jika memakai 'Guest' atau tanpa sandi).\n"
            "   • Centang kotak 'Remember my password' (Ingat sandi saya) agar tidak ditanya lagi.\n"
            "   • Klik 'OK' untuk melanjutkan sambungan.\n\n"
            "1. CETAK DARI BROWSER (Chrome / Edge / Web Gudang):\n"
            "   • Tekan tombol Ctrl + P di keyboard.\n"
            "   • Klik kotak 'Destination / Tujuan' (jangan pilih Save as PDF).\n"
            "   • Jika printer KLS belum terlihat, klik 'See more...' lalu pilih printer yang memuat nama/IP Host.\n"
            "   • Klik tombol 'Print / Cetak'.\n\n"
            "2. CETAK DARI MICROSOFT WORD / EXCEL:\n"
            "   • Tekan Ctrl + P.\n"
            "   • Pada pilihan dropdown 'Printer', pilih printer Host yang sudah disambungkan.\n"
            "   • Pastikan nomor halaman yang ingin dicetak sudah benar, lalu klik 'Print'.\n\n"
            "3. CETAK DARI APLIKASI LABEL / BARCODE (misal Postek):\n"
            "   • Buka menu Print / Cetak di aplikasi label.\n"
            "   • Pilih printer khusus label (jangan tertukar dengan Epson kertas biasa).\n"
            "   • Pastikan ukuran kertas/label tidak berubah, lalu klik Print.\n\n"
            "TIPS: Jika sering mencetak ke printer yang sama, atur printer tersebut sebagai "
            "'Default Printer' di Windows Settings > Printers & Scanners."
        ),
        "body_en": (
            "STEP 0 (Only once):\n"
            "• On this Client laptop, select 'Client Mode' (or 'Hybrid Mode' if this PC also has a local printer) "
            "in the top dropdown and click 'Apply Setup' to prevent 0x0000011b / 0x00000569 errors.\n"
            "• Then click 'Connect' on the target Host printer and wait for the success message.\n\n"
            "IF WINDOWS 11 STILL ASKS FOR USER NAME & PASSWORD ('Connect to 192.168.x.x'):\n"
            "   • Make sure both Host & Client are on a Private network profile.\n"
            "   • Enter the Host PC's Windows account name in 'User name', or type 'Guest'.\n"
            "   • Enter the Host account password (leave blank if using 'Guest' or no password).\n"
            "   • Check 'Remember my password' so Windows won't prompt again.\n"
            "   • Click 'OK' to complete the connection.\n\n"
            "1. PRINT FROM BROWSER (Chrome / Edge):\n"
            "   • Press Ctrl + P on your keyboard.\n"
            "   • Click the 'Destination' dropdown (do not pick Save as PDF).\n"
            "   • Select the shared Host printer name (click 'See more...' if needed).\n"
            "   • Click 'Print'.\n\n"
            "2. PRINT FROM MICROSOFT WORD / EXCEL:\n"
            "   • Press Ctrl + P.\n"
            "   • Change the 'Printer' dropdown to the connected Host printer.\n"
            "   • Verify page range, then click 'Print'.\n\n"
            "3. PRINT FROM LABEL / BARCODE APPS:\n"
            "   • Open Print in your label maker app.\n"
            "   • Choose the label printer (do not mix it up with regular paper printers).\n"
            "   • Check the label size and click Print."
        ),
    },
    "localsend": {
        "title_id": "Panduan LocalSend (Untuk Pemula)",
        "title_en": "LocalSend Guide (Beginner)",
        "body_id": (
            "1. SAMBUNGKAN KE WI-FI YANG SAMA:\n"
            "   HP dan laptop wajib memakai Wi-Fi kantor yang sama (matikan paket data seluler bila perlu).\n\n"
            "2. MATIKAN ENKRIPSI DI HP (Wajib untuk iPhone & Android):\n"
            "   • Buka aplikasi LocalSend di HP Anda.\n"
            "   • Ketuk ikon 'Pengaturan / Settings' (ikon gir) di pojok kanan bawah.\n"
            "   • Gulir ke bagian 'Jaringan / Network', lalu cari baris 'Enkripsi / Encryption'.\n"
            "   • Geser saklar Enkripsi ke posisi OFF (mati / warna abu-abu).\n\n"
            "3. BIARKAN LAYAR HP TETAP MENYALA:\n"
            "   Selama proses kirim atau terima file, jangan kunci layar HP atau pindah ke aplikasi lain.\n\n"
            "4. CARA KIRIM & TERIMA:\n"
            "   • Laptop ke HP: klik '+ Pilih File', lalu klik 'Kirim' pada nama HP yang muncul.\n"
            "   • HP ke Laptop: pilih foto/file di HP, ketuk nama laptop KLS, lalu klik 'Terima File' di laptop.\n"
            "   • Centang 'Quick Save' jika ingin file langsung masuk tanpa perlu klik konfirmasi.\n\n"
            "5. HEMAT RAM/CPU:\n"
            "   Gunakan tombol 'AKTIF / NONAKTIF' di kartu atas untuk mematikan LocalSend saat sedang tidak dipakai."
        ),
        "body_en": (
            "1. CONNECT TO THE SAME WI-FI:\n"
            "   Both your phone and laptop must be on the same office Wi-Fi network.\n\n"
            "2. TURN OFF ENCRYPTION ON YOUR PHONE (Required for iPhone & Android):\n"
            "   • Open the LocalSend app on your phone.\n"
            "   • Tap 'Settings' (gear icon) at the bottom right.\n"
            "   • Scroll to 'Network', then find 'Encryption'.\n"
            "   • Toggle Encryption to OFF.\n\n"
            "3. KEEP YOUR PHONE SCREEN ON:\n"
            "   Do not lock your phone or switch apps while transferring files.\n\n"
            "4. SEND & RECEIVE:\n"
            "   • Laptop to Phone: click '+ Pick Files', then click 'Send' on your phone card.\n"
            "   • Phone to Laptop: select files on your phone, tap your KLS laptop name, then click 'Accept'.\n"
            "   • Check 'Quick Save' to auto-accept incoming files.\n\n"
            "5. SAVE RESOURCES:\n"
            "   Use the ON/OFF toggle at the top card to disable LocalSend when not in use."
        ),
    },
    "router": {
        "title_id": "Kontrol Router",
        "title_en": "Router Control",
        "body_id": "Fitur ini akan diaktifkan pada Fase 3 setelah kredensial IP router diverifikasi.",
        "body_en": "This feature will be enabled in Phase 3 once router IP credentials are verified.",
    },
    "gdrive": {
        "title_id": "Auto-Clone Google Drive",
        "title_en": "Google Drive Auto-Clone",
        "body_id": "Fitur sinkronisasi folder otomatis ke Google Drive akan hadir pada Fase 3.",
        "body_en": "Automatic Google Drive folder synchronization will arrive in Phase 3.",
    },
    "vps": {
        "title_id": "Jembatan VPS & Lintas Cabang",
        "title_en": "VPS Bridge & Multi-Branch",
        "body_id": "Fitur remote lintas cabang dan relay file besar akan hadir pada Fase 4.",
        "body_en": "Cross-branch remote controls and large file relay will arrive in Phase 4.",
    },
}


class HelpDialog(QDialog):
    def __init__(self, topic: str, theme: str = "dark", parent=None, lang: str = "id"):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(410)
        self.setStyleSheet(get_theme_qss(theme))

        info = HELP_CONTENT.get(topic, HELP_CONTENT["printer"])
        is_en = str(lang).lower().startswith("en")
        title_txt = info["title_en"] if is_en else info["title_id"]
        body_txt = info["body_en"] if is_en else info["body_id"]

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        box = QFrame()
        box.setObjectName("MainContainer")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)

        hdr = QHBoxLayout()
        t_lbl = QLabel(title_txt)
        t_lbl.setObjectName("TitleLabel")
        close_x = QPushButton("✕")
        close_x.setObjectName("IconBtn")
        close_x.setFixedSize(26, 26)
        close_x.clicked.connect(self.accept)
        hdr.addWidget(t_lbl, 1)
        hdr.addWidget(close_x)
        layout.addLayout(hdr)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setMaximumHeight(340)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        body_w = QWidget()
        body_w.setStyleSheet("background: transparent;")
        b_lay = QVBoxLayout(body_w)
        b_lay.setContentsMargins(0, 0, 4, 0)

        desc = QLabel(body_txt)
        desc.setObjectName("BodyText")
        desc.setWordWrap(True)
        b_lay.addWidget(desc)
        b_lay.addStretch()
        scroll.setWidget(body_w)
        layout.addWidget(scroll)

        ok_btn = QPushButton("Got it" if is_en else "Mengerti")
        ok_btn.setObjectName("PrimaryBtn")
        ok_btn.clicked.connect(self.accept)
        layout.addWidget(ok_btn)

        root.addWidget(box)


class OnboardingDialog(QDialog):
    def __init__(self, theme: str = "dark", parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(380)
        self.setStyleSheet(get_theme_qss(theme))

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        box = QFrame()
        box.setObjectName("MainContainer")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)

        t = QLabel("Selamat Datang di KLS")
        t.setObjectName("TitleLabel")
        layout.addWidget(t)

        b = QLabel(
            "KangToa Lokal Server membantu sharing printer otomatis, transfer file lokal "
            "(LocalSend), dan pemantauan jaringan kantor.\n\n"
            "Gunakan ikon (?) di setiap tab untuk melihat panduan singkat."
        )
        b.setObjectName("BodyText")
        b.setWordWrap(True)
        layout.addWidget(b)

        btn = QPushButton("Mulai Menggunakan KLS")
        btn.setObjectName("PrimaryBtn")
        btn.clicked.connect(self.accept)
        layout.addWidget(btn)

        root.addWidget(box)