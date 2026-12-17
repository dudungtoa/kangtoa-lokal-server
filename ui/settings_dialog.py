import socket
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout
)
from core.i18n import tr
from core.localsend_sync import default_device_alias, sanitize_device_alias
from core.printer_manager import get_local_ip
from ui.styles import get_theme_qss

DEFAULT_BRANCH_NAME = "KANTOR-UTAMA"


def sanitize_branch_name(branch: str) -> str:
    cleaned = " ".join((branch or "").strip().split())[:24]
    return cleaned if cleaned else DEFAULT_BRANCH_NAME


class SettingsDialog(QDialog):
    def __init__(
        self,
        device_alias: str = "",
        branch_name: str = DEFAULT_BRANCH_NAME,
        lang: str = "id",
        theme: str = "dark",
        focus_field: str = "alias",
        parent=None,
    ):
        super().__init__(parent)
        self._lang = "en" if str(lang).lower().startswith("en") else "id"
        self._drag_offset = None
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(390)
        self.setStyleSheet(get_theme_qss(theme))

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        box = QFrame()
        box.setObjectName("MainContainer")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)

        # Header dialog
        hdr = QHBoxLayout()
        title = QLabel(tr("settings_title", self._lang))
        title.setObjectName("TitleLabel")
        close_btn = QPushButton("✕")
        close_btn.setObjectName("IconBtn")
        close_btn.setFixedSize(26, 26)
        close_btn.clicked.connect(self.reject)
        hdr.addWidget(title, 1)
        hdr.addWidget(close_btn)
        layout.addLayout(hdr)

        sub = QLabel(
            "This name is used directly on LocalSend and Host Printer labels."
            if self._lang == "en"
            else "Nama ini langsung dipakai pada daftar penerima LocalSend dan label Host Printer."
        )
        sub.setObjectName("SubtitleLabel")
        sub.setWordWrap(True)
        layout.addWidget(sub)

        # Input nama laptop
        alias_lbl = QLabel(tr("settings_alias", self._lang))
        alias_lbl.setObjectName("SectionTitle")
        layout.addWidget(alias_lbl)

        self.alias_input = QLineEdit()
        self.alias_input.setObjectName("InlineEdit")
        self.alias_input.setMaxLength(32)
        self.alias_input.setPlaceholderText("Admin-Gudang-2")
        self.alias_input.setText(sanitize_device_alias(device_alias))
        self.alias_input.returnPressed.connect(self.accept)
        layout.addWidget(self.alias_input)

        # Input nama cabang
        branch_lbl = QLabel(tr("settings_branch", self._lang))
        branch_lbl.setObjectName("SectionTitle")
        layout.addWidget(branch_lbl)

        self.branch_input = QLineEdit()
        self.branch_input.setObjectName("InlineEdit")
        self.branch_input.setMaxLength(24)
        self.branch_input.setPlaceholderText("GUDANG-2")
        self.branch_input.setText(sanitize_branch_name(branch_name))
        self.branch_input.returnPressed.connect(self.accept)
        layout.addWidget(self.branch_input)

        # Pilihan bahasa
        lang_lbl = QLabel(tr("settings_lang", self._lang))
        lang_lbl.setObjectName("SectionTitle")
        layout.addWidget(lang_lbl)

        self.lang_combo = QComboBox()
        self.lang_combo.addItem("Bahasa Indonesia (ID)", "id")
        self.lang_combo.addItem("English (EN)", "en")
        idx = 1 if self._lang == "en" else 0
        self.lang_combo.setCurrentIndex(idx)
        bg = "#FFFFFF" if theme == "light" else "#0E1621"
        fg = "#0F172A" if theme == "light" else "#F1F5F9"
        self.lang_combo.setStyleSheet(
            f"QComboBox {{ background-color: {bg}; color: {fg}; border: 1px solid #2AABEE; "
            f"border-radius: 8px; padding: 5px 8px; font-size: 12px; font-weight: 600; }}"
        )
        layout.addWidget(self.lang_combo)

        # Info sistem & tombol reset
        info_card = QFrame()
        info_card.setObjectName("Card")
        i_row = QHBoxLayout(info_card)
        i_row.setContentsMargins(10, 8, 10, 8)
        sys_info = QLabel(f"Hostname: {socket.gethostname()}\nIP: {get_local_ip()}")
        sys_info.setObjectName("CardDesc")
        reset_btn = QPushButton(tr("settings_reset", self._lang))
        reset_btn.setObjectName("IconBtn")
        reset_btn.clicked.connect(self._reset_defaults)
        i_row.addWidget(sys_info, 1)
        i_row.addWidget(reset_btn)
        layout.addWidget(info_card)

        # Tombol aksi
        btn_row = QHBoxLayout()
        cancel_btn = QPushButton(tr("btn_cancel", self._lang))
        cancel_btn.setObjectName("IconBtn")
        cancel_btn.clicked.connect(self.reject)

        save_btn = QPushButton(tr("settings_save", self._lang))
        save_btn.setObjectName("PrimaryBtn")
        save_btn.clicked.connect(self.accept)

        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn, 1)
        layout.addLayout(btn_row)

        root.addWidget(box)

        if focus_field == "branch":
            self.branch_input.setFocus()
            self.branch_input.selectAll()
        else:
            self.alias_input.setFocus()
            self.alias_input.selectAll()

    def _reset_defaults(self):
        self.alias_input.setText(default_device_alias())
        self.branch_input.setText(DEFAULT_BRANCH_NAME)

    def get_values(self) -> tuple:
        return (
            sanitize_device_alias(self.alias_input.text()),
            sanitize_branch_name(self.branch_input.text()),
            str(self.lang_combo.currentData() or "id"),
        )

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None