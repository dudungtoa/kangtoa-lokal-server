from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget
from ui.styles import get_theme_qss
from ui.widgets import LogoAvatar, WifiPingIcon


class PillWindow(QWidget):
    expand_requested = Signal()
    open_tab_requested = Signal(int)
    minimize_tray_requested = Signal()
    position_changed = Signal(list)

    def __init__(self, theme="dark", initial_pos=None):
        super().__init__()
        self._theme = theme
        self._printer_active = False
        self._ls_state = "off"
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet(get_theme_qss(theme))
        self._drag_offset = None

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        pill = QFrame()
        pill.setObjectName("PillContainer")
        pill.setFixedHeight(44)
        layout = QHBoxLayout(pill)
        layout.setContentsMargins(10, 4, 10, 4)
        layout.setSpacing(6)

        tray_btn = QPushButton("✕")
        tray_btn.setObjectName("IconBtn")
        tray_btn.setFixedSize(24, 24)
        tray_btn.setToolTip("Sembunyikan ke System Tray")
        tray_btn.clicked.connect(self.minimize_tray_requested.emit)
        layout.addWidget(tray_btn)

        self.logo_avatar = LogoAvatar(size=28)
        self.logo_avatar.setToolTip("KLS - KangToa Lokal Server")
        layout.addWidget(self.logo_avatar)

        self.wifi_icon = WifiPingIcon(size=20)
        layout.addWidget(self.wifi_icon)

        self.ping_label = QLabel("-- ms")
        self.ping_label.setStyleSheet("font-weight: 700; font-size: 12px; color: #22C55E;")
        layout.addWidget(self.ping_label)

        self.printer_btn = QPushButton("PRT")
        self.printer_btn.setToolTip("Buka modul Sharing Printer")
        self.printer_btn.setFixedHeight(22)
        self.printer_btn.clicked.connect(lambda: self.open_tab_requested.emit(2))
        layout.addWidget(self.printer_btn)

        self.ls_btn = QPushButton("LS")
        self.ls_btn.setToolTip("Buka modul Transfer File (LocalSend)")
        self.ls_btn.setFixedHeight(22)
        self.ls_btn.clicked.connect(lambda: self.open_tab_requested.emit(3))
        layout.addWidget(self.ls_btn)

        expand_btn = QPushButton("⛶")
        expand_btn.setObjectName("IconBtn")
        expand_btn.setFixedSize(26, 26)
        expand_btn.setToolTip("Buka Mode Normal")
        expand_btn.clicked.connect(self.expand_requested.emit)
        layout.addWidget(expand_btn)

        root.addWidget(pill)
        self._refresh_badges()
        self.adjustSize()

        if initial_pos and len(initial_pos) == 2:
            self.move(initial_pos[0], initial_pos[1])

    def _badge_qss(self, fg: str) -> str:
        bg = "#F1F5F9" if self._theme == "light" else "#0E1621"
        return (
            f"background-color: {bg}; color: {fg}; border: 1px solid {fg}; "
            "border-radius: 7px; padding: 1px 6px; font-size: 9px; font-weight: 700;"
        )

    def _refresh_badges(self):
        prt_color = "#0284C7" if self._printer_active else "#64748B"
        self.printer_btn.setStyleSheet(self._badge_qss(prt_color))
        if self._ls_state == "busy":
            ls_color = "#D97706"
        elif self._ls_state == "on":
            ls_color = "#16A34A"
        else:
            ls_color = "#64748B"
        self.ls_btn.setStyleSheet(self._badge_qss(ls_color))

    def apply_theme(self, theme: str):
        self._theme = theme
        self.setStyleSheet(get_theme_qss(theme))
        self._refresh_badges()

    def update_printer_status(self, active: bool, tooltip: str):
        self._printer_active = bool(active)
        self.printer_btn.setToolTip(tooltip)
        self._refresh_badges()

    def update_localsend_status(self, state: str, tooltip: str):
        self._ls_state = state
        self.ls_btn.setToolTip(tooltip)
        self._refresh_badges()

    def update_ping(self, latency_ms: int, status_label: str, color_hex: str):
        self.wifi_icon.set_status(color_hex, active=(latency_ms >= 0))
        text = f"{latency_ms} ms" if latency_ms >= 0 else "OFF"
        self.ping_label.setText(text)
        self.ping_label.setStyleSheet(f"font-weight: 700; font-size: 12px; color: {color_hex};")
        self.adjustSize()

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