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
        "title_id": "Panduan Sharing Printer (Host & Client)",
        "title_en": "Printer Sharing Guide (Host & Client)",
        "body_id": (
            "MODE HOST (Laptop yang dicolok kabel USB printer):\n"
            "1. Klik 'Jalankan sebagai Admin' jika lencana masih NON-ADMIN.\n"
            "2. Gunakan tombol 'Setup Host 1-Klik' saat pindah PC Host atau setelah Windows Update untuk "
            "otomatis mengatur jaringan Private, Firewall, Registry anti-0x0000011b, hapus status Offline, dan Restart Spooler.\n"
            "3. Klik 'Share' pada printer fisik yang ingin dibagikan ke kantor.\n"
            "4. Gunakan tombol 'Stop Share' untuk menghentikan akses printer sementara jika ada kendala.\n"
            "5. Di bagian Antrian Cetak (Print Queue), Host berperan sebagai Superadmin dan bisa "
            "Jeda, Lanjut, Batal, atau Ulangi (Restart) dokumen dari perangkat mana pun.\n\n"
            "MODE CLIENT (Laptop lain di Wi-Fi yang sama):\n"
            "1. Tunggu nama Host muncul di bagian bawah, lalu klik 'Sambung' satu kali.\n\nTIPS PENTING SAAT CETAK DARI BROWSER (Chrome / Edge):\n1. Tekan Ctrl + P pada halaman yang ingin dicetak.\n2. Pada kolom Destination, jika printer KLS belum muncul di daftar awal, klik 'See more...' (Lihat selengkapnya).\n3. Pilih printer yang berawalan 'KLS-' dan memuat IP Host (contoh: KLS-... on 192.168.1.8).\n4. Langkah ini hanya perlu dilakukan 1 kali saja; selanjutnya browser akan mengingatnya.\n"
            "2. Untuk panduan memilih printer saat mencetak dari Browser, Word/Excel, atau aplikasi label, "
            "klik tombol 'Panduan Cetak Client' di tab Printer."
        ),
        "body_en": (
            "HOST MODE (Laptop physically connected to USB printers):\n"
            "1. Click 'Run as Admin' if the badge still says NON-ADMIN.\n"
            "2. Use '1-Click Host Setup' when switching Host PCs or after Windows Updates to automatically "
            "configure Private network, Firewall, anti-0x0000011b Registry, clear Offline status, and Restart Spooler.\n"
            "3. Click 'Share' on each physical printer you want to share on the LAN.\n"
            "4. Click 'Stop Share' anytime you need to temporarily disable sharing.\n"
            "5. In Print Queue, the Host acts as Superadmin and can Pause, Resume, Cancel, or Restart any job.\n\n"
            "CLIENT MODE (Other laptops on the same Wi-Fi):\n"
            "1. Wait for the Host printer to appear below, then click 'Connect' once.\n"
            "2. Click 'Client Print Guide' in the Printer tab for step-by-step printing instructions."
        ),
    },
    "host_setup": {
        "title_id": "Panduan Setup Host 1-Klik",
        "title_en": "1-Click Host Setup Guide",
        "body_id": (
            "FUNGSI TOMBOL INI:\n"
            "Perbaikan otomatis agar komputer ini siap berbagi printer ke laptop lain "
            "di Wi-Fi/LAN kantor, tanpa Anda perlu membuka pengaturan Windows yang rumit "
            "(sangat berguna saat pindah komputer Host atau setelah Windows Update).\n\n"
            "5 LANGKAH YANG DIKERJAKAN OTOMATIS:\n"
            "1. Membuka jalur jaringan Private agar komputer lain bisa menemukan Host ini.\n"
            "2. Membuka pintu Firewall Windows untuk berbagi file & printer.\n"
            "3. Memperbaiki izin Windows anti-error 0x0000011b (termasuk kompatibilitas Windows 11).\n"
            "4. Membangunkan printer fisik yang tersangkut di mode Offline (Use Printer Offline).\n"
            "5. Menyegarkan layanan cetak (Print Spooler) agar antrian cetak kembali lancar.\n\n"
            "CATATAN PENTING:\n"
            "Tombol ini TIDAK otomatis membagikan (Share) printer Anda. Setelah selesai, "
            "Anda tetap bebas memilih printer mana saja yang ingin dibagikan lewat tombol 'Share'."
        ),
        "body_en": (
            "WHAT THIS BUTTON DOES:\n"
            "Automatically prepares this PC to share printers with other laptops on your office "
            "Wi-Fi/LAN without manually digging into complex Windows settings "
            "(great when switching Host PCs or after Windows Updates).\n\n"
            "5 AUTOMATIC STEPS:\n"
            "1. Switches Public network profile to Private so other PCs can find this Host.\n"
            "2. Opens Windows Firewall rules for File & Printer Sharing.\n"
            "3. Applies Windows permissions to prevent error 0x0000011b (including Windows 11 compatibility).\n"
            "4. Wakes up physical printers stuck in Offline mode (Use Printer Offline).\n"
            "5. Restarts the Print Spooler service so print queues run smoothly.\n\n"
            "IMPORTANT NOTE:\n"
            "This button does NOT automatically share your printers. You stay in full control "
            "to pick which printers to share using the 'Share' button."
        ),
    },
    "printer_client": {
        "title_id": "Panduan Cetak untuk Client (Pemula)",
        "title_en": "Client Printing Guide (Beginner)",
        "body_id": (
            "LANGKAH 0 (Cukup sekali di awal):\n"
            "Di KLS tab Printer, klik tombol 'Sambung' pada printer tujuan. Tunggu sampai muncul "
            "pesan berhasil terhubung.\n\n"
            "JIKA WINDOWS MEMINTA USER NAME & PASSWORD ('Connect to 192.168.x.x'):\n"
            "   • Isi kolom 'User name' dengan nama akun Windows di PC Host, atau ketik 'Guest'.\n"
            "   • Isi kolom 'Password' akun PC Host (kosongkan jika memakai 'Guest' atau tanpa sandi).\n"
            "   • Centang kotak 'Remember my password' (Ingat sandi saya) agar tidak ditanya lagi.\n"
            "   • Klik 'OK' untuk melanjutkan sambungan.\n"
            "   • (Tips: Jalankan 'Setup Host 1-Klik' di PC Host agar Password Protected Sharing "
            "otomatis dimatikan di jaringan Private.)\n\n"
            "1. CETAK DARI BROWSER (Chrome / Edge / Web Gudang):\n"
            "   • Tekan tombol Ctrl + P di keyboard.\n"
            "   • Klik kotak 'Destination / Tujuan' (jangan pilih Save as PDF).\n"
            "   • Pilih nama printer yang ada nama Host/IP laptop kasir atau gudang.\n"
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
            "In KLS Printer tab, click 'Connect' on the target printer and wait for the success message.\n\n"
            "IF WINDOWS ASKS FOR USER NAME & PASSWORD ('Connect to 192.168.x.x'):\n"
            "   • Enter the Host PC's Windows account name in 'User name', or type 'Guest'.\n"
            "   • Enter the Host account password (leave blank if using 'Guest' or no password).\n"
            "   • Check 'Remember my password' so Windows won't prompt again.\n"
            "   • Click 'OK' to complete the connection.\n"
            "   • (Tip: Run '1-Click Host Setup' on the Host PC to automatically turn off "
            "Password Protected Sharing on Private networks.)\n\n"
            "1. PRINT FROM BROWSER (Chrome / Edge):\n"
            "   • Press Ctrl + P on your keyboard.\n"
            "   • Click the 'Destination' dropdown (do not pick Save as PDF).\n"
            "   • Select the shared Host printer name.\n"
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