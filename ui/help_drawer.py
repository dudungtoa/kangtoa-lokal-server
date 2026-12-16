from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout
)
from ui.styles import get_theme_qss

GUIDES = {
    "ping": {
        "title": "Panduan Ping Monitor",
        "fungsi": "Memantau kestabilan koneksi internet secara langsung setiap 3 detik ke server publik (1.1.1.1 dan 8.8.8.8).",
        "syarat": "Selalu aktif di semua laptop yang menjalankan KLS tanpa konfigurasi tambahan.",
        "langkah": (
            "1. Hijau (< 60 ms): Jaringan lancar untuk operasional.\n"
            "2. Kuning (60 - 150 ms): Trafik mulai padat.\n"
            "3. Merah (> 150 ms / No Internet): Internet terputus atau router perlu di-restart."
        )
    },
    "speedtest": {
        "title": "Panduan Speed Test",
        "fungsi": "Mengukur kecepatan unduh (download), unggah (upload), dan latensi provider internet secara akurat.",
        "syarat": "Dijalankan secara manual agar tidak menyedot bandwidth kantor saat jam sibuk.",
        "langkah": (
            "1. Buka tab Speed Test pada Mode Normal.\n"
            "2. Klik tombol bulat MULAI di tengah layar.\n"
            "3. Tunggu 15-20 detik hingga hasil kecepatan dan kesimpulan muncul."
        )
    },
    "printer": {
        "title": "Panduan Sharing Printer (Fase 2)",
        "fungsi": "Menjadikan laptop ber-printer sebagai Host otomatis, serta memudahkan laptop Client menyambung dalam 1 klik.",
        "syarat": "Mode Host aktif otomatis hanya jika terdeteksi printer fisik yang terpasang di laptop.",
        "langkah": (
            "1. Pastikan kabel printer tercolok dan menyala di laptop Host.\n"
            "2. Buka KLS di laptop Client dalam jaringan Wi-Fi yang sama.\n"
            "3. Klik nama Host yang muncul untuk memasang printer otomatis."
        )
    },
    "localsend": {
        "title": "Panduan Transfer File & Folder (Fase 2)",
        "fungsi": "Mengirim file atau folder antar laptop KLS dan kompatibel langsung dengan aplikasi LocalSend di HP Android/iPhone.",
        "syarat": "Perangkat berada dalam satu jaringan Wi-Fi, atau terhubung melalui Jembatan VPS untuk lintas cabang.",
        "langkah": (
            "1. Pilih file atau folder yang ingin dikirim.\n"
            "2. Pilih perangkat tujuan yang terdeteksi otomatis.\n"
            "3. Penerima mengklik Terima (atau aktifkan Quick Save)."
        )
    },
    "router": {
        "title": "Panduan Kontrol & Auto-Reboot Router (Fase 3)",
        "fungsi": "Menjadwalkan restart router otomatis (default jam 00:00) atau restart manual/remote untuk menyegarkan jaringan.",
        "syarat": "Terkunci secara default. Aktif hanya setelah IP, username, dan password router diisi dan diverifikasi.",
        "langkah": (
            "1. Masukkan IP router (misal 192.168.1.1) beserta akun login router.\n"
            "2. Klik Tes & Simpan untuk membuka kunci fitur.\n"
            "3. Atur jam restart otomatis atau gunakan tombol Restart Sekarang."
        )
    },
    "gdrive": {
        "title": "Panduan Auto-Clone Google Drive (Fase 3)",
        "fungsi": "Mencadangkan folder penting kantor ke Google Drive secara otomatis di luar jam kerja.",
        "syarat": "Memerlukan file kredensial OAuth / Service Account Google yang valid.",
        "langkah": (
            "1. Unggah file credentials.json Google Drive Anda.\n"
            "2. Pilih folder lokal yang akan di-backup dan jam mulai upload.\n"
            "3. KLS akan mengunggah file baru/berubah secara otomatis sesuai jadwal."
        )
    },
    "vps": {
        "title": "Panduan Jembatan VPS & Lintas Cabang (Fase 4)",
        "fungsi": "Menghubungkan kantor pusat dan cabang berbeda jaringan untuk remote restart router, transfer file besar (>100 MB), dan cetak jarak jauh.",
        "syarat": "Aplikasi KLS Mode Bridge harus terinstal di VPS dan terhubung memakai Bridge Token.",
        "langkah": (
            "1. Jalankan KLS mode server di VPS untuk mendapatkan Bridge Token.\n"
            "2. Masukkan alamat VPS dan token tersebut di aplikasi laptop tiap cabang.\n"
            "3. Gunakan menu Remote Cabang untuk mengontrol jaringan cabang lain."
        )
    }
}


class HelpDialog(QDialog):
    def __init__(self, topic_key: str, theme="dark", parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(360)
        self.setStyleSheet(get_theme_qss(theme))

        info = GUIDES.get(topic_key, GUIDES["ping"])

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        box = QFrame()
        box.setObjectName("MainContainer")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        header = QHBoxLayout()
        title = QLabel(info["title"])
        title.setObjectName("TitleLabel")
        close_btn = QPushButton("✕")
        close_btn.setObjectName("IconBtn")
        close_btn.clicked.connect(self.accept)
        header.addWidget(title)
        header.addStretch()
        header.addWidget(close_btn)
        layout.addLayout(header)

        for label_text, body_text in [
            ("FUNGSI FITUR", info["fungsi"]),
            ("SYARAT AKTIF", info["syarat"]),
            ("ALUR PENGGUNAAN", info["langkah"]),
        ]:
            sec = QLabel(label_text)
            sec.setObjectName("SectionTitle")
            body = QLabel(body_text)
            body.setObjectName("BodyText")
            body.setWordWrap(True)
            layout.addWidget(sec)
            layout.addWidget(body)

        ok_btn = QPushButton("Mengerti")
        ok_btn.setObjectName("PrimaryBtn")
        ok_btn.clicked.connect(self.accept)
        layout.addWidget(ok_btn)

        root.addWidget(box)


class OnboardingDialog(QDialog):
    def __init__(self, theme="dark", parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(380)
        self.setStyleSheet(get_theme_qss(theme))

        self._step = 0
        self._pages = [
            (
                "Selamat Datang di KLS",
                "KangToa Lokal Server membantu kantor Anda memantau stabilitas jaringan, "
                "berbagi printer tanpa kendala, serta mengirim file antar perangkat dengan cepat."
            ),
            (
                "Mode Minimalis, Dark & Light Mode",
                "Gunakan tombol tema di pojok kanan atas untuk memilih tampilan gelap atau terang, "
                "serta tombol Minimalis untuk mengubah aplikasi menjadi bilah melayang bebas geser."
            ),
            (
                "Panduan Lengkap di Setiap Fitur",
                "Klik tombol tanda tanya (?) pada setiap kartu fitur kapan saja untuk melihat "
                "penjelasan fungsi, syarat aktif, dan langkah penggunaannya."
            )
        ]

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        box = QFrame()
        box.setObjectName("MainContainer")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        self.step_badge = QLabel("LANGKAH 1 DARI 3")
        self.step_badge.setObjectName("SectionTitle")

        self.title_lbl = QLabel()
        self.title_lbl.setObjectName("TitleLabel")

        self.desc_lbl = QLabel()
        self.desc_lbl.setObjectName("BodyText")
        self.desc_lbl.setWordWrap(True)

        btn_row = QHBoxLayout()
        self.next_btn = QPushButton("Lanjut")
        self.next_btn.setObjectName("PrimaryBtn")
        self.next_btn.clicked.connect(self._next_step)
        btn_row.addStretch()
        btn_row.addWidget(self.next_btn)

        layout.addWidget(self.step_badge)
        layout.addWidget(self.title_lbl)
        layout.addWidget(self.desc_lbl)
        layout.addSpacing(6)
        layout.addLayout(btn_row)

        root.addWidget(box)
        self._render()

    def _render(self):
        title, desc = self._pages[self._step]
        self.step_badge.setText(f"LANGKAH {self._step + 1} DARI {len(self._pages)}")
        self.title_lbl.setText(title)
        self.desc_lbl.setText(desc)
        self.next_btn.setText("Mulai Gunakan KLS" if self._step == len(self._pages) - 1 else "Lanjut")

    def _next_step(self):
        if self._step < len(self._pages) - 1:
            self._step += 1
            self._render()
        else:
            self.accept()