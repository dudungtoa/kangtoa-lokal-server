import platform
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout
)
from ui.styles import get_theme_qss
from ui.widgets import LogoAvatar


class AboutDialog(QDialog):
    def __init__(self, version_info: dict, theme="dark", parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(370)
        self.setStyleSheet(get_theme_qss(theme))
        self.version_info = version_info

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        box = QFrame()
        box.setObjectName("MainContainer")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)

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
        logo_row.addWidget(LogoAvatar(size=68))
        logo_row.addStretch()
        layout.addLayout(logo_row)

        app_lbl = QLabel(f"{version_info.get('app_name')}  •  v{version_info.get('version')}")
        app_lbl.setAlignment(Qt.AlignCenter)
        app_lbl.setStyleSheet("color: #2AABEE; font-weight: 700; font-size: 12px;")
        layout.addWidget(app_lbl)

        desc = QLabel(
            "Proyek open source (MIT License) untuk memudahkan operasional jaringan kantor, "
            "sharing printer otomatis, transfer file lokal, dan kendali server jarak jauh.\n\n"
            "Terbuka untuk konsultasi implementasi sistem maupun kolaborasi pengembangan proyek."
        )
        desc.setObjectName("BodyText")
        desc.setWordWrap(True)
        layout.addWidget(desc)

        cv_btn = QPushButton("Portofolio & Konsultasi Project (CV)")
        cv_btn.setObjectName("PrimaryBtn")
        cv_btn.clicked.connect(self._open_cv)
        layout.addWidget(cv_btn)

        row = QHBoxLayout()
        gh_btn = QPushButton("GitHub Repo")
        gh_btn.setObjectName("IconBtn")
        gh_btn.clicked.connect(self._open_github)

        self.copy_btn = QPushButton("Salin Info Sistem")
        self.copy_btn.setObjectName("IconBtn")
        self.copy_btn.clicked.connect(self._copy_sysinfo)

        row.addWidget(gh_btn)
        row.addWidget(self.copy_btn)
        layout.addLayout(row)

        root.addWidget(box)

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