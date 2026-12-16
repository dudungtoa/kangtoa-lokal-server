from datetime import datetime
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QStackedWidget, QTextEdit, QVBoxLayout, QWidget
)
from core.config_manager import add_speedtest_record
from core.speed_test import SpeedTestWorker
from core.updater import run_auto_update_script
from ui.about_dialog import AboutDialog
from ui.help_drawer import HelpDialog
from ui.styles import get_theme_qss
from ui.update_dialog import UpdateDialog
from ui.widgets import LogoAvatar, SpeedGaugeWidget, WifiPingIcon


class MainWindow(QWidget):
    minimize_pill_requested = Signal()
    minimize_tray_requested = Signal()
    position_changed = Signal(list)
    theme_changed = Signal(str)

    def __init__(self, version_info: dict, theme="dark", initial_pos=None):
        super().__init__()
        self.version_info = version_info
        self._theme = theme
        self.speed_worker = None
        self._drag_offset = None
        self._badges = []

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(490, 625)
        self.setStyleSheet(get_theme_qss(self._theme))

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        container = QFrame()
        container.setObjectName("MainContainer")
        main_layout = QVBoxLayout(container)
        main_layout.setContentsMargins(16, 14, 16, 14)
        main_layout.setSpacing(12)

        # HEADER ALA BOTFATHER / MACOS
        header = QHBoxLayout()
        tray_btn = QPushButton("✕")
        tray_btn.setObjectName("IconBtn")
        tray_btn.setFixedSize(26, 26)
        tray_btn.setToolTip("Sembunyikan ke System Tray")
        tray_btn.clicked.connect(self.minimize_tray_requested.emit)

        logo_widget = LogoAvatar(size=34)

        title_box = QVBoxLayout()
        title_box.setSpacing(1)
        title_lbl = QLabel("KLS • KangToa Lokal Server")
        title_lbl.setObjectName("TitleLabel")
        sub_lbl = QLabel(f"v{version_info.get('version')} • Open Source")
        sub_lbl.setObjectName("SubtitleLabel")
        title_box.addWidget(title_lbl)
        title_box.addWidget(sub_lbl)

        self.theme_btn = QPushButton("☀️" if self._theme == "dark" else "🌙")
        self.theme_btn.setObjectName("IconBtn")
        self.theme_btn.setFixedSize(28, 26)
        self.theme_btn.setToolTip("Ganti Mode Tampilan (Dark / Light)")
        self.theme_btn.clicked.connect(self._toggle_theme)

        pill_btn = QPushButton("◱ Minimalis")
        pill_btn.setObjectName("IconBtn")
        pill_btn.setToolTip("Ubah ke Mode Minimalis (Floating Pill)")
        pill_btn.clicked.connect(self.minimize_pill_requested.emit)

        header.addWidget(tray_btn)
        header.addSpacing(5)
        header.addWidget(logo_widget)
        header.addSpacing(6)
        header.addLayout(title_box)
        header.addStretch()
        header.addWidget(self.theme_btn)
        header.addSpacing(4)
        header.addWidget(pill_btn)
        main_layout.addLayout(header)

        # NAVIGASI TAB
        nav_row = QHBoxLayout()
        nav_row.setSpacing(6)
        self.tab_buttons = []
        for idx, label in enumerate(["Dashboard", "Speed Test", "Log && Info"]):
            btn = QPushButton(label)
            btn.setObjectName("NavTab")
            btn.setCheckable(True)
            btn.setChecked(idx == 0)
            btn.clicked.connect(lambda checked, i=idx: self._switch_tab(i))
            nav_row.addWidget(btn)
            self.tab_buttons.append(btn)
        main_layout.addLayout(nav_row)

        # HALAMAN KONTEN
        self.pages = QStackedWidget()
        self.pages.addWidget(self._build_dashboard_page())
        self.pages.addWidget(self._build_speedtest_page())
        self.pages.addWidget(self._build_log_page())
        main_layout.addWidget(self.pages)

        root.addWidget(container)

        if initial_pos and len(initial_pos) == 2:
            self.move(initial_pos[0], initial_pos[1])

        self.append_log("Aplikasi KLS berhasil dijalankan.")

    def _toggle_theme(self):
        new_theme = "light" if self._theme == "dark" else "dark"
        self.apply_theme(new_theme)
        self.theme_changed.emit(new_theme)

    def apply_theme(self, theme: str):
        self._theme = theme
        self.setStyleSheet(get_theme_qss(theme))
        self.theme_btn.setText("☀️" if theme == "dark" else "🌙")
        self.gauge.set_theme(theme)
        badge_bg = "#F8FAFC" if theme == "light" else "#0E1621"
        for badge, color in self._badges:
            badge.setStyleSheet(
                f"background-color: {badge_bg}; color: {color}; border: 1px solid {color}; "
                "border-radius: 8px; padding: 2px 7px; font-size: 10px; font-weight: 700;"
            )

    def _switch_tab(self, index: int):
        self.pages.setCurrentIndex(index)
        for i, btn in enumerate(self.tab_buttons):
            btn.setChecked(i == index)

    def _create_feature_card(self, title: str, desc: str, badge_text: str, badge_color: str, help_key: str) -> QFrame:
        card = QFrame()
        card.setObjectName("Card")
        row = QHBoxLayout(card)
        row.setContentsMargins(14, 11, 12, 11)
        row.setSpacing(10)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        t_lbl = QLabel(title)
        t_lbl.setObjectName("CardTitle")
        d_lbl = QLabel(desc)
        d_lbl.setObjectName("CardDesc")
        d_lbl.setWordWrap(True)
        text_col.addWidget(t_lbl)
        text_col.addWidget(d_lbl)

        badge_bg = "#F8FAFC" if self._theme == "light" else "#0E1621"
        badge = QLabel(badge_text)
        badge.setStyleSheet(
            f"background-color: {badge_bg}; color: {badge_color}; border: 1px solid {badge_color}; "
            "border-radius: 8px; padding: 2px 7px; font-size: 10px; font-weight: 700;"
        )
        self._badges.append((badge, badge_color))

        help_btn = QPushButton("?")
        help_btn.setObjectName("HelpBtn")
        help_btn.setToolTip(f"Panduan {title}")
        help_btn.clicked.connect(lambda: HelpDialog(help_key, self._theme, self).exec())

        row.addLayout(text_col, 1)
        row.addWidget(badge)
        row.addWidget(help_btn)
        return card

    def _build_dashboard_page(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("background: transparent;")

        content = QWidget()
        content.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 4, 0)
        layout.setSpacing(10)

        ping_card = QFrame()
        ping_card.setObjectName("Card")
        p_row = QHBoxLayout(ping_card)
        p_row.setContentsMargins(14, 12, 12, 12)
        p_row.setSpacing(12)

        self.dash_wifi = WifiPingIcon(size=32)
        p_info = QVBoxLayout()
        p_info.setSpacing(2)
        self.dash_ping_val = QLabel("Mengukur Ping...")
        self.dash_ping_val.setStyleSheet("font-size: 15px; font-weight: 700; color: #22C55E;")
        self.dash_ping_sub = QLabel("Target: 1.1.1.1 • Pemantauan Real-Time")
        self.dash_ping_sub.setObjectName("SubtitleLabel")
        p_info.addWidget(self.dash_ping_val)
        p_info.addWidget(self.dash_ping_sub)

        ping_help = QPushButton("?")
        ping_help.setObjectName("HelpBtn")
        ping_help.clicked.connect(lambda: HelpDialog("ping", self._theme, self).exec())

        p_row.addWidget(self.dash_wifi)
        p_row.addLayout(p_info, 1)
        p_row.addWidget(ping_help)
        layout.addWidget(ping_card)

        sec_lbl = QLabel("MODUL OPERASIONAL KANTOR")
        sec_lbl.setObjectName("SectionTitle")
        layout.addWidget(sec_lbl)

        layout.addWidget(self._create_feature_card(
            "Sharing Printer Otomatis",
            "Auto-deteksi printer fisik (Host) & sambung 1 klik (Client).",
            "FASE 2", "#0284C7", "printer"
        ))
        layout.addWidget(self._create_feature_card(
            "Transfer File (LocalSend)",
            "Kirim file/folder cepat se-jaringan & kompatibel HP LocalSend.",
            "FASE 2", "#0284C7", "localsend"
        ))
        layout.addWidget(self._create_feature_card(
            "Kontrol & Auto-Reboot Router",
            "Terkunci. Aktif setelah kredensial IP router diverifikasi.",
            "FASE 3", "#D97706", "router"
        ))
        layout.addWidget(self._create_feature_card(
            "Auto-Clone Google Drive",
            "Sinkronisasi folder otomatis ke Google Drive di luar jam kerja.",
            "FASE 3", "#D97706", "gdrive"
        ))
        layout.addWidget(self._create_feature_card(
            "Jembatan VPS & Lintas Cabang",
            "Remote restart cabang, relay file >100 MB, & cetak jarak jauh.",
            "FASE 4", "#9333EA", "vps"
        ))

        layout.addStretch()
        scroll.setWidget(content)
        return scroll

    def _build_speedtest_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        top = QHBoxLayout()
        lbl = QLabel("UJI KECEPATAN INTERNET")
        lbl.setObjectName("SectionTitle")
        help_btn = QPushButton("?")
        help_btn.setObjectName("HelpBtn")
        help_btn.clicked.connect(lambda: HelpDialog("speedtest", self._theme, self).exec())
        top.addWidget(lbl)
        top.addStretch()
        top.addWidget(help_btn)
        layout.addLayout(top)

        cards_row = QHBoxLayout()
        cards_row.setSpacing(10)

        dl_card = QFrame()
        dl_card.setObjectName("Card")
        dl_lay = QVBoxLayout(dl_card)
        dl_lay.setContentsMargins(12, 10, 12, 10)
        dl_t = QLabel("↓ Unduhan")
        dl_t.setStyleSheet("color: #16A34A; font-size: 11px; font-weight: 700;")
        self.dl_val = QLabel("-- Mbps")
        self.dl_val.setObjectName("GaugeValue")
        dl_lay.addWidget(dl_t)
        dl_lay.addWidget(self.dl_val)

        ul_card = QFrame()
        ul_card.setObjectName("Card")
        ul_lay = QVBoxLayout(ul_card)
        ul_lay.setContentsMargins(12, 10, 12, 10)
        ul_t = QLabel("↑ Unggahan")
        ul_t.setStyleSheet("color: #9333EA; font-size: 11px; font-weight: 700;")
        self.ul_val = QLabel("-- Mbps")
        self.ul_val.setObjectName("GaugeValue")
        ul_lay.addWidget(ul_t)
        ul_lay.addWidget(self.ul_val)

        cards_row.addWidget(dl_card)
        cards_row.addWidget(ul_card)
        layout.addLayout(cards_row)

        self.gauge = SpeedGaugeWidget(theme=self._theme)
        self.gauge.action_clicked.connect(self._toggle_speedtest)
        layout.addWidget(self.gauge)

        info_card = QFrame()
        info_card.setObjectName("Card")
        i_lay = QVBoxLayout(info_card)
        i_lay.setContentsMargins(12, 10, 12, 10)
        i_lay.setSpacing(4)

        self.isp_label = QLabel("ISP: -  •  IP Publik: -")
        self.isp_label.setObjectName("SubtitleLabel")
        self.verdict_label = QLabel("Klik tombol MULAI untuk menguji kecepatan internet kantor.")
        self.verdict_label.setObjectName("InfoText")
        self.verdict_label.setWordWrap(True)

        i_lay.addWidget(self.isp_label)
        i_lay.addWidget(self.verdict_label)
        layout.addWidget(info_card)

        layout.addStretch()
        return page

    def _build_log_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        lbl = QLabel("LOG AKTIVITAS & SISTEM")
        lbl.setObjectName("SectionTitle")
        layout.addWidget(lbl)

        self.log_box = QTextEdit()
        self.log_box.setObjectName("LogBox")
        self.log_box.setReadOnly(True)
        layout.addWidget(self.log_box, 1)

        btn_row = QHBoxLayout()
        clear_btn = QPushButton("Bersihkan Log")
        clear_btn.setObjectName("IconBtn")
        clear_btn.clicked.connect(self.log_box.clear)

        about_btn = QPushButton("Tentang && Portofolio Developer")
        about_btn.setObjectName("PrimaryBtn")
        about_btn.clicked.connect(self._open_about_dialog)

        btn_row.addWidget(clear_btn)
        btn_row.addWidget(about_btn, 1)
        layout.addLayout(btn_row)

        return page

    def _open_about_dialog(self):
        dlg = AboutDialog(self.version_info, self._theme, self)
        dlg.update_found.connect(self.prompt_update)
        dlg.exec()

    def prompt_update(self, update_info: dict):
        self.append_log(f"Pembaruan ditemukan: v{update_info.get('version')}")
        dlg = UpdateDialog(update_info, self.version_info.get("version", "0.1.0-alpha"), self._theme, self)
        if dlg.exec():
            self.append_log("Menjalankan proses pembaruan otomatis...")
            run_auto_update_script(update_info.get("repo", "dudungtoa/kangtoa-lokal-server"))
            self.close()
            QApplication.quit()

    def append_log(self, message: str):
        ts = datetime.now().strftime("%H:%M:%S")
        self.log_box.append(f"[{ts}] {message}")

    def update_ping(self, latency_ms: int, status_label: str, color_hex: str):
        self.dash_wifi.set_status(color_hex, active=(latency_ms >= 0))
        if latency_ms >= 0:
            self.dash_ping_val.setText(f"{latency_ms} ms  •  {status_label}")
        else:
            self.dash_ping_val.setText("TERPUTUS  •  NO INTERNET")
        self.dash_ping_val.setStyleSheet(f"font-size: 15px; font-weight: 700; color: {color_hex};")

    def _toggle_speedtest(self):
        if self.speed_worker and self.speed_worker.isRunning():
            self.speed_worker.cancel()
            self.gauge.set_state(False, "Pengujian dibatalkan")
            self.append_log("Speed Test dibatalkan oleh pengguna.")
            return

        self.dl_val.setText("-- Mbps")
        self.ul_val.setText("-- Mbps")
        self.gauge.set_state(True, "Menyiapkan pengujian...")
        self.append_log("Memulai Speed Test...")

        self.speed_worker = SpeedTestWorker()
        self.speed_worker.phase_changed.connect(lambda p: self.gauge.set_state(True, p))
        self.speed_worker.network_info_ready.connect(
            lambda info: self.isp_label.setText(f"ISP: {info['isp']}  •  IP: {info['ip']}  •  {info['server']}")
        )
        self.speed_worker.progress_updated.connect(self._on_speed_progress)
        self.speed_worker.test_completed.connect(self._on_speed_done)
        self.speed_worker.test_failed.connect(self._on_speed_error)
        self.speed_worker.start()

    def _on_speed_progress(self, phase: str, mbps: float, progress: float):
        if phase == "download":
            self.dl_val.setText(f"{mbps:.2f} Mbps")
            self.gauge.update_speed(mbps, progress, "Menguji Unduhan...")
        else:
            self.ul_val.setText(f"{mbps:.2f} Mbps")
            self.gauge.update_speed(mbps, progress, "Menguji Unggahan...")

    def _on_speed_done(self, result: dict):
        self.gauge.set_state(False, f"Selesai • Latensi {result['ping_ms']} ms")
        self.dl_val.setText(f"{result['download_mbps']:.2f} Mbps")
        self.ul_val.setText(f"{result['upload_mbps']:.2f} Mbps")
        self.isp_label.setText(f"ISP: {result['isp']}  •  IP: {result['ip']}  •  {result['server']}")
        self.verdict_label.setText(result["verdict"])
        add_speedtest_record(result)
        self.append_log(
            f"Speed Test selesai: Download {result['download_mbps']} Mbps | "
            f"Upload {result['upload_mbps']} Mbps | Ping {result['ping_ms']} ms"
        )

    def _on_speed_error(self, err_msg: str):
        self.gauge.set_state(False, "Gagal menguji")
        self.verdict_label.setText(err_msg)
        self.append_log(err_msg)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event):
        if self._drag_offset is not None:
            self._drag_offset = None
            pos = self.pos()
            self.position_changed.emit([pos.x(), pos.y()])