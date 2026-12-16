from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget
from ui.styles import get_theme_qss
from ui.widgets import LogoAvatar, WifiPingIcon


class PillWindow(QWidget):
    expand_requested = Signal()
    minimize_tray_requested = Signal()
    position_changed = Signal(list)

    def __init__(self, theme="dark", initial_pos=None):
        super().__init__()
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
        layout.setSpacing(8)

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

        expand_btn = QPushButton("⛶")
        expand_btn.setObjectName("IconBtn")
        expand_btn.setFixedSize(26, 26)
        expand_btn.setToolTip("Buka Mode Normal")
        expand_btn.clicked.connect(self.expand_requested.emit)
        layout.addWidget(expand_btn)

        root.addWidget(pill)
        self.adjustSize()

        if initial_pos and len(initial_pos) == 2:
            self.move(initial_pos[0], initial_pos[1])

    def apply_theme(self, theme: str):
        self.setStyleSheet(get_theme_qss(theme))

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