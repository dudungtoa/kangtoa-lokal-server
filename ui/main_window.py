from datetime import datetime
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QStackedWidget, QTextEdit, QVBoxLayout, QWidget
)
from core.config_manager import add_speedtest_record
from core.i18n import tr
from core.localsend_sync import DEFAULT_SAVE_DIR, sanitize_device_alias
from core.speed_test import SpeedTestWorker
from core.updater import spawn_relaunch_script
from ui.about_dialog import AboutDialog, WhatsNewDialog
from ui.help_drawer import HelpDialog
from ui.phase2_pages import LocalSendPage, PrinterPage
from ui.settings_dialog import SettingsDialog, sanitize_branch_name
from ui.styles import get_theme_qss
from ui.toast import _enable_win_blur
from ui.update_dialog import UpdateDialog
from ui.widgets import LogoAvatar, SpeedGaugeWidget, WifiPingIcon


class MainWindow(QWidget):
    minimize_pill_requested = Signal()
    minimize_tray_requested = Signal()
    position_changed = Signal(list)
    theme_changed = Signal(str)
    printer_status_changed = Signal(bool, str)
    localsend_status_changed = Signal(str, str)
    config_update_requested = Signal(dict)
    relaunch_admin_requested = Signal()

    def __init__(
        self,
        version_info: dict,
        config: dict = None,
        theme="dark",
        initial_pos=None,
        check_leftover_shares: bool = True,
    ):
        super().__init__()
        self.version_info = version_info
        self._config = dict(config or {})
        self._theme = theme
        self._lang = "en" if str(self._config.get("language", "id")).lower().startswith("en") else "id"
        self._is_relaunching = False
        self.speed_worker = None
        self._drag_offset = None
        self._badges = []

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self._blur_applied = False
        self.setFixedSize(520, 660)
        self.setStyleSheet(get_theme_qss(self._theme))

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        container = QFrame()
        container.setObjectName("MainContainer")
        main_layout = QVBoxLayout(container)
        main_layout.setContentsMargins(16, 14, 16, 14)
        main_layout.setSpacing(10)

        # HEADER
        header = QHBoxLayout()
        tray_btn = QPushButton("✕")
        tray_btn.setObjectName("IconBtn")
        tray_btn.setFixedSize(26, 26)
        tray_btn.setToolTip("Sembunyikan ke System Tray")
        tray_btn.clicked.connect(self.minimize_tray_requested.emit)

        logo_widget = LogoAvatar(size=34)

        title_box = QVBoxLayout()
        title_box.setSpacing(1)
        self.title_lbl = QLabel(tr("app_title", self._lang))
        self.title_lbl.setObjectName("TitleLabel")
        sub_lbl = QLabel(f"v{version_info.get('version')} • Open Source")
        sub_lbl.setObjectName("SubtitleLabel")
        title_box.addWidget(self.title_lbl)
        title_box.addWidget(sub_lbl)

        self.settings_btn = QPushButton("⚙")
        self.settings_btn.setObjectName("IconBtn")
        self.settings_btn.setFixedSize(28, 26)
        self.settings_btn.setToolTip("Pengaturan / Settings")
        self.settings_btn.clicked.connect(lambda: self._open_settings_dialog("alias"))

        self.theme_btn = QPushButton(tr("theme_light" if self._theme == "dark" else "theme_dark", self._lang))
        self.theme_btn.setObjectName("IconBtn")
        self.theme_btn.setFixedHeight(26)
        self.theme_btn.clicked.connect(self._toggle_theme)

        self.pill_btn = QPushButton(tr("btn_minimal", self._lang))
        self.pill_btn.setObjectName("IconBtn")
        self.pill_btn.setFixedHeight(26)
        self.pill_btn.clicked.connect(self.minimize_pill_requested.emit)

        header.addWidget(tray_btn)
        header.addSpacing(5)
        header.addWidget(logo_widget)
        header.addSpacing(6)
        header.addLayout(title_box)
        header.addStretch()
        header.addWidget(self.settings_btn)
        header.addSpacing(4)
        header.addWidget(self.theme_btn)
        header.addSpacing(4)
        header.addWidget(self.pill_btn)
        main_layout.addLayout(header)

        # NAVIGASI 5 TAB
        nav_row = QHBoxLayout()
        nav_row.setSpacing(5)
        self.tab_buttons = []
        self._tab_keys = ["nav_dashboard", "nav_speedtest", "nav_printer", "nav_localsend", "nav_log"]
        for idx, key in enumerate(self._tab_keys):
            btn = QPushButton(tr(key, self._lang))
            btn.setObjectName("NavTab")
            btn.setCheckable(True)
            btn.setChecked(idx == 0)
            btn.setStyleSheet("padding: 7px 6px; font-size: 11px;")
            btn.clicked.connect(lambda checked, i=idx: self.switch_tab(i))
            nav_row.addWidget(btn)
            self.tab_buttons.append(btn)
        main_layout.addLayout(nav_row)

        # HALAMAN KONTEN
        device_alias = sanitize_device_alias(self._config.get("device_alias", ""))
        branch_name = sanitize_branch_name(self._config.get("branch_name", "KANTOR-UTAMA"))

        self.printer_page = PrinterPage(
            branch_name=branch_name,
            device_name=device_alias,
            theme=self._theme,
            lang=self._lang,
            auto_unshare_on_exit=bool(self._config.get("auto_unshare_on_exit", True)),
            prev_shared_printers=list(self._config.get("last_shared_printers") or []),
            check_leftover_shares=check_leftover_shares,
            printer_setup_mode=str(self._config.get("printer_setup_mode", "auto")),
            last_setup_mode=str(self._config.get("last_setup_mode", "")),
            last_setup_status=str(self._config.get("last_setup_status", "")),
            last_setup_time=str(self._config.get("last_setup_time", "")),
            last_setup_boot_id=str(self._config.get("last_setup_boot_id", "")),
            parent=self,
        )
        self.localsend_page = LocalSendPage(
            alias=device_alias,
            save_dir=self._config.get("localsend_save_dir", DEFAULT_SAVE_DIR),
            quick_save=bool(self._config.get("localsend_quick_save", False)),
            enabled=bool(self._config.get("localsend_enabled", True)),
            theme=self._theme,
            lang=self._lang,
            parent=self,
        )

        self.pages = QStackedWidget()
        self.pages.addWidget(self._build_dashboard_page())
        self.pages.addWidget(self._build_speedtest_page())
        self.pages.addWidget(self.printer_page)
        self.pages.addWidget(self.localsend_page)
        self.pages.addWidget(self._build_log_page())
        main_layout.addWidget(self.pages)

        # Sinyal halaman Fase 2
        self.printer_page.log_emitted.connect(self.append_log)
        self.printer_page.status_changed.connect(self.printer_status_changed.emit)
        self.printer_page.relaunch_admin_requested.connect(self.relaunch_admin_requested.emit)
        self.printer_page.shared_printers_changed.connect(
            lambda names: self._on_child_config_changed({"last_shared_printers": list(names)})
        )
        self.printer_page.setup_mode_changed.connect(
            lambda mode: self._on_child_config_changed({"printer_setup_mode": mode})
        )
        self.printer_page.setup_status_changed.connect(self._on_child_config_changed)

        self.localsend_page.log_emitted.connect(self.append_log)
        self.localsend_page.status_changed.connect(self.localsend_status_changed.emit)
        self.localsend_page.config_changed.connect(self._on_child_config_changed)
        self.localsend_page.rename_requested.connect(lambda: self._open_settings_dialog("alias"))

        root.addWidget(container)

        if initial_pos and len(initial_pos) == 2:
            self.move(initial_pos[0], initial_pos[1])

        self.append_log("Aplikasi KLS berhasil dijalankan.")

    def show_whats_new_if_needed(self):
        current_ver = str(self.version_info.get("version", "")).strip()
        last_seen = str(self._config.get("last_seen_version", "")).strip()
        if current_ver and current_ver != last_seen:
            dlg = WhatsNewDialog(self.version_info, self._theme, self._lang, self)
            dlg.exec()
            self._config["last_seen_version"] = current_ver
            self.config_update_requested.emit({"last_seen_version": current_ver})

    def _on_child_config_changed(self, updates: dict):
        self._config.update(updates)
        self.config_update_requested.emit(updates)

    def _open_settings_dialog(self, focus_field: str = "alias"):
        dlg = SettingsDialog(
            device_alias=self._config.get("device_alias", ""),
            branch_name=self._config.get("branch_name", "KANTOR-UTAMA"),
            lang=self._lang,
            theme=self._theme,
            focus_field=focus_field,
            auto_unshare_on_exit=bool(self._config.get("auto_unshare_on_exit", True)),
            parent=self,
        )
        if dlg.exec():
            new_alias, new_branch, new_lang = dlg.get_values()
            new_auto_unshare = dlg.get_auto_unshare()
            updates = {
                "device_alias": new_alias,
                "branch_name": new_branch,
                "language": new_lang,
                "auto_unshare_on_exit": new_auto_unshare,
            }
            self._config.update(updates)
            self.config_update_requested.emit(updates)
            self.localsend_page.update_alias(new_alias)
            self.printer_page.update_identity(new_alias, new_branch)
            self.printer_page.set_auto_unshare(new_auto_unshare)
            self.apply_language(new_lang)
            unshare_txt = "ON (Aman)" if new_auto_unshare else "OFF (Permanen)"
            self.append_log(
                f"Pengaturan disimpan: Nama='{new_alias}' | Cabang='{new_branch}' | "
                f"Bahasa='{new_lang.upper()}' | Auto-Unshare='{unshare_txt}'"
            )

    def apply_language(self, lang: str):
        self._lang = "en" if str(lang).lower().startswith("en") else "id"
        self.title_lbl.setText(tr("app_title", self._lang))
        self.theme_btn.setText(tr("theme_light" if self._theme == "dark" else "theme_dark", self._lang))
        self.pill_btn.setText(tr("btn_minimal", self._lang))
        for btn, key in zip(self.tab_buttons, self._tab_keys):
            btn.setText(tr(key, self._lang))
        self.about_btn.setText(tr("about_title", self._lang))
        self.printer_page.apply_language(self._lang)
        self.localsend_page.apply_language(self._lang)

    def start_phase2_services(self):
        self.printer_page.start_services()
        self.localsend_page.start_services()

    def stop_background_services(self):
        if self.speed_worker and self.speed_worker.isRunning():
            self.speed_worker.cancel()
            self.speed_worker.wait(1500)
        self.printer_page.stop_services()
        self.localsend_page.stop_services()

    def _toggle_theme(self):
        new_theme = "light" if self._theme == "dark" else "dark"
        self.apply_theme(new_theme)
        self.theme_changed.emit(new_theme)

    def apply_theme(self, theme: str):
        self._theme = theme
        self.setStyleSheet(get_theme_qss(theme))
        self.theme_btn.setText(tr("theme_light" if theme == "dark" else "theme_dark", self._lang))
        self.gauge.set_theme(theme)
        self.printer_page.apply_theme(theme)
        self.localsend_page.apply_theme(theme)
        badge_bg = "#F8FAFC" if theme == "light" else "#0E1621"
        for badge, color in self._badges:
            badge.setStyleSheet(
                f"background-color: {badge_bg}; color: {color}; border: 1px solid {color}; "
                "border-radius: 8px; padding: 3px 8px; font-size: 10px; font-weight: 700;"
            )

    def switch_tab(self, index: int):
        self.pages.setCurrentIndex(index)
        for i, btn in enumerate(self.tab_buttons):
            btn.setChecked(i == index)

    def _create_feature_card(
        self, title: str, desc: str, badge_text: str, badge_color: str,
        help_key: str, open_tab_index: int = None
    ) -> QFrame:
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
        if open_tab_index is not None:
            badge = QPushButton(badge_text)
            badge.setCursor(Qt.PointingHandCursor)
            badge.setToolTip(f"Buka halaman {title}")
            badge.clicked.connect(lambda _=False, idx=open_tab_index: self.switch_tab(idx))
        else:
            badge = QLabel(badge_text)
        badge.setStyleSheet(
            f"background-color: {badge_bg}; color: {badge_color}; border: 1px solid {badge_color}; "
            "border-radius: 8px; padding: 3px 8px; font-size: 10px; font-weight: 700;"
        )
        self._badges.append((badge, badge_color))

        help_btn = QPushButton("?")
        help_btn.setObjectName("HelpBtn")
        help_btn.setToolTip(f"Panduan {title}")
        help_btn.clicked.connect(
            lambda: HelpDialog(help_key, self._theme, self, lang=self._lang).exec()
        )

        row.addLayout(text_col, 1)
        row.addWidget(badge)
        row.addWidget(help_btn)
        return card

    def _build_dashboard_page(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.viewport().setObjectName("DashViewport")
        scroll.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
            "QWidget#DashViewport { background: transparent; }"
        )

        content = QWidget()
        content.setObjectName("DashBody")
        content.setStyleSheet("QWidget#DashBody { background: transparent; }")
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
        ping_help.clicked.connect(
            lambda: HelpDialog("ping", self._theme, self, lang=self._lang).exec()
        )

        p_row.addWidget(self.dash_wifi)
        p_row.addLayout(p_info, 1)
        p_row.addWidget(ping_help)
        layout.addWidget(ping_card)

        sec_lbl = QLabel("MODUL OPERASIONAL KANTOR")
        sec_lbl.setObjectName("SectionTitle")
        layout.addWidget(sec_lbl)

        layout.addWidget(self._create_feature_card(
            "Sharing Printer Otomatis",
            "Auto-deteksi printer fisik (Host), Stop Share, Print Queue & sambung 1 klik (Client).",
            "BUKA", "#16A34A", "printer", open_tab_index=2
        ))
        layout.addWidget(self._create_feature_card(
            "Transfer File (LocalSend)",
            "Kirim file/folder cepat se-jaringan, kompatibel HP LocalSend & toggle ON/OFF.",
            "BUKA", "#16A34A", "localsend", open_tab_index=3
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
        help_btn.clicked.connect(
            lambda: HelpDialog("speedtest", self._theme, self, lang=self._lang).exec()
        )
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

        self.about_btn = QPushButton(tr("about_title", self._lang))
        self.about_btn.setObjectName("PrimaryBtn")
        self.about_btn.clicked.connect(self._open_about_dialog)

        btn_row.addWidget(clear_btn)
        btn_row.addWidget(self.about_btn, 1)
        layout.addLayout(btn_row)

        return page

    def _open_about_dialog(self):
        dlg = AboutDialog(self.version_info, self._theme, self, lang=self._lang)
        dlg.update_found.connect(self.prompt_update)
        dlg.exec()

    def prompt_update(self, update_info: dict):
        self.append_log(f"Pembaruan ditemukan: v{update_info.get('version')}")
        dlg = UpdateDialog(update_info, self.version_info.get("version", "0.2.0-beta"), self._theme, self)
        if dlg.exec():
            self._is_relaunching = True
            self.append_log("Pembaruan selesai. Memulai ulang KLS...")
            self.stop_background_services()
            spawn_relaunch_script()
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

    def showEvent(self, event):
        super().showEvent(event)
        if not getattr(self, "_blur_applied", False):
            _enable_win_blur(self.winId())
            self._blur_applied = True
