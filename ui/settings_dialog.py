import socket
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPushButton, QStyledItemDelegate, QVBoxLayout
)
from core.i18n import tr
from core.localsend_sync import default_device_alias, sanitize_device_alias
from core.printer_manager import get_local_ip
from ui.styles import get_theme_qss

DEFAULT_BRANCH_NAME = "KANTOR-UTAMA"


def sanitize_branch_name(branch: str) -> str:
    cleaned = " ".join((branch or "").strip().split())[:24]
    return cleaned if cleaned else DEFAULT_BRANCH_NAME


class _ToggleSwitch(QPushButton):
    """Saklar geser (toggle switch) ringan yang kompatibel dengan Dark & Light Mode."""

    def __init__(self, checked: bool = True, theme: str = "dark", parent=None):
        super().__init__(parent)
        self._state = bool(checked)
        self._theme = theme
        self.setFixedSize(46, 28)
        self.setCursor(Qt.PointingHandCursor)
        self.setFlat(True)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def is_on(self) -> bool:
        return self._state

    def set_on(self, value: bool):
        self._state = bool(value)
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        track_h = 22
        track_y = (self.height() - track_h) / 2.0
        track_rect = QRectF(1.0, track_y, self.width() - 2.0, track_h)
        if self._state:
            track_color = QColor("#16A34A") if self._theme == "light" else QColor("#22C55E")
        else:
            track_color = QColor("#CBD5E1") if self._theme == "light" else QColor("#334155")
        painter.setPen(Qt.NoPen)
        painter.setBrush(track_color)
        painter.drawRoundedRect(track_rect, track_h / 2.0, track_h / 2.0)

        knob_d = 16.0
        knob_y = track_y + (track_h - knob_d) / 2.0
        knob_x = (self.width() - knob_d - 4.0) if self._state else 4.0
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawEllipse(QRectF(knob_x, knob_y, knob_d, knob_d))
        painter.end()


class SettingsDialog(QDialog):
    def __init__(
        self,
        device_alias: str = "",
        branch_name: str = DEFAULT_BRANCH_NAME,
        lang: str = "id",
        theme: str = "dark",
        focus_field: str = "alias",
        auto_unshare_on_exit: bool = True,
        parent=None,
    ):
        super().__init__(parent)
        self._lang = "en" if str(lang).lower().startswith("en") else "id"
        self._theme = theme
        self._drag_offset = None
        self._has_backdrop = parent is not None and parent.isVisible()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet(get_theme_qss(theme))

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        backdrop = QFrame()
        backdrop.setObjectName("ModalBackdrop")
        is_light = theme == "light"
        if self._has_backdrop:
            backdrop_bg = "rgba(15, 23, 42, 0.48)" if is_light else "rgba(2, 6, 23, 0.68)"
            backdrop.setStyleSheet(
                f"QFrame#ModalBackdrop {{ background-color: {backdrop_bg}; border-radius: 18px; }}"
            )
            self.setGeometry(parent.geometry())
        else:
            backdrop.setStyleSheet("QFrame#ModalBackdrop { background: transparent; }")
            self.setFixedWidth(404)

        b_lay = QVBoxLayout(backdrop)
        b_lay.setContentsMargins(18, 18, 18, 18) if self._has_backdrop else b_lay.setContentsMargins(0, 0, 0, 0)
        b_lay.setAlignment(Qt.AlignCenter)

        box = QFrame()
        box.setObjectName("SettingsModalCard")
        box.setFixedWidth(396)
        modal_bg = "#FFFFFF" if is_light else "#0E1621"
        modal_bd = "#CBD5E1" if is_light else "#2AABEE"
        box.setStyleSheet(
            f"QFrame#SettingsModalCard {{ background-color: {modal_bg}; "
            f"border: 1.5px solid {modal_bd}; border-radius: 16px; }}"
        )
        layout = QVBoxLayout(box)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(9)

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
        self.lang_combo.setItemDelegate(QStyledItemDelegate(self.lang_combo))
        self.lang_combo.setCursor(Qt.PointingHandCursor)
        self.lang_combo.addItem("Bahasa Indonesia (ID)", "id")
        self.lang_combo.addItem("English (EN)", "en")
        idx = 1 if self._lang == "en" else 0
        self.lang_combo.setCurrentIndex(idx)
        layout.addWidget(self.lang_combo)

        # Proteksi sharing printer saat KLS keluar (default: ON)
        unshare_sec = QLabel(tr("settings_auto_unshare_title", self._lang))
        unshare_sec.setObjectName("SectionTitle")
        layout.addWidget(unshare_sec)

        unshare_card = QFrame()
        unshare_card.setObjectName("Card")
        u_lay = QVBoxLayout(unshare_card)
        u_lay.setContentsMargins(10, 8, 10, 8)
        u_lay.setSpacing(4)

        u_row = QHBoxLayout()
        u_row.setSpacing(8)
        unshare_lbl = QLabel(tr("settings_auto_unshare_label", self._lang))
        unshare_lbl.setObjectName("CardTitle")
        unshare_lbl.setStyleSheet("font-size: 12px;")
        unshare_lbl.setWordWrap(True)

        self.unshare_toggle = _ToggleSwitch(checked=bool(auto_unshare_on_exit), theme=self._theme)
        self.unshare_toggle.clicked.connect(self._on_unshare_toggle_clicked)
        u_row.addWidget(unshare_lbl, 1)
        u_row.addWidget(self.unshare_toggle)
        u_lay.addLayout(u_row)

        self.unshare_desc_lbl = QLabel()
        self.unshare_desc_lbl.setWordWrap(True)
        u_lay.addWidget(self.unshare_desc_lbl)
        self._refresh_unshare_desc()
        layout.addWidget(unshare_card)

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

        b_lay.addWidget(box)
        root.addWidget(backdrop)

        if focus_field == "branch":
            self.branch_input.setFocus()
            self.branch_input.selectAll()
        else:
            self.alias_input.setFocus()
            self.alias_input.selectAll()

    def _refresh_unshare_desc(self):
        is_on = self.unshare_toggle.is_on()
        key = "settings_auto_unshare_desc_on" if is_on else "settings_auto_unshare_desc_off"
        color = ("#16A34A" if self._theme == "light" else "#22C55E") if is_on else (
            "#D97706" if self._theme == "light" else "#F59E0B"
        )
        self.unshare_desc_lbl.setText(tr(key, self._lang))
        self.unshare_desc_lbl.setStyleSheet(f"color: {color}; font-size: 10px; font-weight: 600;")

    def _on_unshare_toggle_clicked(self):
        if self.unshare_toggle.is_on():
            warn = QMessageBox(self)
            warn.setIcon(QMessageBox.Warning)
            warn.setWindowTitle(tr("unshare_confirm_title", self._lang))
            warn.setText(tr("unshare_confirm_body", self._lang))
            warn.setStyleSheet(get_theme_qss(self._theme))
            btn_keep = warn.addButton(tr("unshare_confirm_keep", self._lang), QMessageBox.RejectRole)
            btn_disable = warn.addButton(tr("unshare_confirm_disable", self._lang), QMessageBox.AcceptRole)
            btn_keep.setCursor(Qt.PointingHandCursor)
            btn_disable.setCursor(Qt.PointingHandCursor)
            warn.setDefaultButton(btn_keep)
            warn.exec()
            if warn.clickedButton() == btn_disable:
                self.unshare_toggle.set_on(False)
                self._refresh_unshare_desc()
        else:
            self.unshare_toggle.set_on(True)
            self._refresh_unshare_desc()

    def _reset_defaults(self):
        self.alias_input.setText(default_device_alias())
        self.branch_input.setText(DEFAULT_BRANCH_NAME)
        self.unshare_toggle.set_on(True)
        self._refresh_unshare_desc()

    def get_values(self) -> tuple:
        return (
            sanitize_device_alias(self.alias_input.text()),
            sanitize_branch_name(self.branch_input.text()),
            str(self.lang_combo.currentData() or "id"),
        )

    def get_auto_unshare(self) -> bool:
        return self.unshare_toggle.is_on()

    def mousePressEvent(self, event):
        if not self._has_backdrop and event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None