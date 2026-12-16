import os
import platform
from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (
    QApplication, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout
)
from core.updater import UpdateChecker, run_uninstall_script
from ui.styles import get_theme_qss
from ui.widgets import LogoAvatar


class UninstallConfirmDialog(QDialog):
    def __init__(self, theme="dark", parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(365)
        self.setStyleSheet(get_theme_qss(theme))

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        box = QFrame()
        box.setObjectName("MainContainer")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)

        title = QLabel("Konfirmasi Uninstall KLS")
        title.setObjectName("TitleLabel")
        layout.addWidget(title)

        msg_text = (
            "Tindakan ini akan menutup aplikasi, menghapus pintasan Desktop, "
            "dan menghapus seluruh folder instalasi KLS dari komputer Anda."
        )
        if os.path.exists(os.path.join(os.getcwd(), ".git")):
            msg_text += (
                "\n\nPERINGATAN: Folder ini terdeteksi memiliki repositori Git (.git). "
                "Pastikan ini bukan folder kode sumber development Anda."
            )

        desc = QLabel(msg_text)
        desc.setObjectName("BodyText")
        desc.setWordWrap(True)
        layout.addWidget(desc)

        btn_row = QHBoxLayout()
        cancel_btn = QPushButton("Batal")
        cancel_btn.setObjectName("IconBtn")
        cancel_btn.clicked.connect(self.reject)

        confirm_btn = QPushButton("Ya, Hapus Aplikasi")
        confirm_btn.setStyleSheet(
            "background-color: #DC2626; color: #FFFFFF; border: none; "
            "border-radius: 10px; padding: 9px 14px; font-size: 12px; font-weight: 700;"
        )
        confirm_btn.clicked.connect(self.accept)

        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(confirm_btn, 1)
        layout.addLayout(btn_row)

        root.addWidget(box)


class AboutDialog(QDialog):
    update_found = Signal(dict)

    def __init__(self, version_info: dict, theme="dark", parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(375)
        self.setStyleSheet(get_theme_qss(theme))
        self.version_info = version_info
        self._theme = theme
        self._checker = None

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        box = QFrame()
        box.setObjectName("MainContainer")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(9)

        header = QHBoxLayout()
        title = QLabel("Tentang & Pengembang")
        title.setObjectName("TitleLabel")
        close_btn = QPushButton("✕")
        close_btn.setObjectName("IconBtn")
        close_btn.clicked.connect(self.accept)
        header.addWidget(title)
        header.addStretch()
        header.addWidget(close_btn)
        layout.addLayout(header)

        logo_row = QHBoxLayout()
        logo_row.addStretch()
        logo_row.addWidget(LogoAvatar(size=64))
        logo_row.addStretch()
        layout.addLayout(logo_row)

        app_lbl = QLabel(f"{version_info.get('app_name')}  •  v{version_info.get('version')}")
        app_lbl.setAlignment(Qt.AlignCenter)
        app_lbl.setStyleSheet("color: #2AABEE; font-weight: 700; font-size: 12px;")
        layout.addWidget(app_lbl)

        self.status_lbl = QLabel("")
        self.status_lbl.setAlignment(Qt.AlignCenter)
        self.status_lbl.setStyleSheet("color: #22C55E; font-size: 11px; font-weight: 600;")
        self.status_lbl.hide()
        layout.addWidget(self.status_lbl)

        desc = QLabel(
            "Proyek open source (MIT License) untuk memudahkan operasional jaringan kantor, "
            "sharing printer otomatis, transfer file lokal, dan kendali server jarak jauh.\n\n"
            "Terbuka untuk konsultasi implementasi sistem maupun kolaborasi pengembangan proyek."
        )
        desc.setObjectName("BodyText")
        desc.setWordWrap(True)
        layout.addWidget(desc)

        cv_btn = QPushButton("Portofolio && Konsultasi Project (CV)")
        cv_btn.setObjectName("PrimaryBtn")
        cv_btn.clicked.connect(self._open_cv)
        layout.addWidget(cv_btn)

        row1 = QHBoxLayout()
        gh_btn = QPushButton("GitHub Repo")
        gh_btn.setObjectName("IconBtn")
        gh_btn.clicked.connect(self._open_github)

        self.copy_btn = QPushButton("Salin Info Sistem")
        self.copy_btn.setObjectName("IconBtn")
        self.copy_btn.clicked.connect(self._copy_sysinfo)

        row1.addWidget(gh_btn)
        row1.addWidget(self.copy_btn)
        layout.addLayout(row1)

        row2 = QHBoxLayout()
        self.check_btn = QPushButton("Cek Pembaruan")
        self.check_btn.setObjectName("IconBtn")
        self.check_btn.clicked.connect(self._check_update)

        uninstall_btn = QPushButton("Uninstall Aplikasi")
        uninstall_btn.setStyleSheet(
            "background-color: #2A161D; color: #F87171; border: 1px solid #EF4444; "
            "border-radius: 10px; padding: 5px 10px; font-size: 12px; font-weight: 700;"
        )
        uninstall_btn.clicked.connect(self._confirm_uninstall)

        row2.addWidget(self.check_btn, 1)
        row2.addWidget(uninstall_btn)
        layout.addLayout(row2)

        root.addWidget(box)

    def _confirm_uninstall(self):
        dlg = UninstallConfirmDialog(self._theme, self)
        if dlg.exec():
            run_uninstall_script()
            self.accept()
            if self.parent():
                self.parent().close()
            QApplication.quit()

    def _check_update(self):
        self.check_btn.setEnabled(False)
        self.check_btn.setText("Memeriksa...")
        self._checker = UpdateChecker(self.version_info)
        self._checker.update_available.connect(self._on_update_found)
        self._checker.up_to_date.connect(self._on_up_to_date)
        self._checker.check_failed.connect(self._on_check_failed)
        self._checker.start()

    def _on_update_found(self, info: dict):
        self.accept()
        self.update_found.emit(info)

    def _on_up_to_date(self, ver: str):
        self.check_btn.setEnabled(True)
        self.check_btn.setText("Cek Pembaruan")
        self.status_lbl.setText(f"Aplikasi sudah versi terbaru (v{ver}).")
        self.status_lbl.setStyleSheet("color: #22C55E; font-size: 11px; font-weight: 600;")
        self.status_lbl.show()

    def _on_check_failed(self, err: str):
        self.check_btn.setEnabled(True)
        self.check_btn.setText("Cek Pembaruan")
        self.status_lbl.setText(err)
        self.status_lbl.setStyleSheet("color: #EF4444; font-size: 11px; font-weight: 600;")
        self.status_lbl.show()

    def _open_cv(self):
        url = self.version_info.get("developer_url", "https://dudungtoa.github.io/my-cv/")
        QDesktopServices.openUrl(QUrl(url))

    def _open_github(self):
        repo = self.version_info.get("repo", "dudungtoa/kangtoa-lokal-server")
        QDesktopServices.openUrl(QUrl(f"https://github.com/{repo}"))

    def _copy_sysinfo(self):
        info = (
            f"Aplikasi: {self.version_info.get('app_name')} v{self.version_info.get('version')}\n"
            f"OS: {platform.system()} {platform.release()} ({platform.machine()})\n"
            f"Developer: https://dudungtoa.github.io/my-cv/"
        )
        QGuiApplication.clipboard().setText(info)
        self.copy_btn.setText("Tersalin!")