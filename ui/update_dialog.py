from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout
)
from ui.styles import get_theme_qss
from ui.widgets import LogoAvatar


class UpdateDialog(QDialog):
    def __init__(self, update_info: dict, current_version: str, theme="dark", parent=None):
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
        layout.setSpacing(12)

        header = QHBoxLayout()
        logo = LogoAvatar(size=32)
        title = QLabel("Pembaruan KLS Tersedia")
        title.setObjectName("TitleLabel")
        header.addWidget(logo)
        header.addSpacing(8)
        header.addWidget(title)
        header.addStretch()
        layout.addLayout(header)

        ver_lbl = QLabel(f"Versi Anda: v{current_version}  ->  Versi Baru: v{update_info.get('version')}")
        ver_lbl.setStyleSheet("color: #22C55E; font-weight: 700; font-size: 12px;")
        layout.addWidget(ver_lbl)

        notes_title = QLabel("CATATAN PEMBARUAN")
        notes_title.setObjectName("SectionTitle")
        layout.addWidget(notes_title)

        notes = QLabel(update_info.get("release_notes", "Peningkatan stabilitas dan fitur baru."))
        notes.setObjectName("BodyText")
        notes.setWordWrap(True)
        layout.addWidget(notes)

        btn_row = QHBoxLayout()
        later_btn = QPushButton("Nanti")
        later_btn.setObjectName("IconBtn")
        later_btn.clicked.connect(self.reject)

        now_btn = QPushButton("Update Sekarang")
        now_btn.setObjectName("PrimaryBtn")
        now_btn.clicked.connect(self.accept)

        btn_row.addWidget(later_btn)
        btn_row.addWidget(now_btn, 1)
        layout.addLayout(btn_row)

        root.addWidget(box)