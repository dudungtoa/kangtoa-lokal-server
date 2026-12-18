import ctypes
import sys
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget


_ACTIVE_TOASTS = []


def _enable_win_blur(hwnd: int):
    """Aktifkan efek blur lembut Windows DWM (Acrylic) secara opsional."""
    if sys.platform != "win32":
        return
    try:
        class ACCENTPOLICY(ctypes.Structure):
            _fields_ = [
                ("AccentState", ctypes.c_int),
                ("AccentFlags", ctypes.c_int),
                ("GradientColor", ctypes.c_int),
                ("AnimationId", ctypes.c_int),
            ]

        class WINCOMPATTRDATA(ctypes.Structure):
            _fields_ = [
                ("Attribute", ctypes.c_int),
                ("Data", ctypes.POINTER(ACCENTPOLICY)),
                ("SizeOfData", ctypes.c_size_t),
            ]

        accent = ACCENTPOLICY()
        accent.AccentState = 3  # ACCENT_ENABLE_BLURBEHIND
        accent.AccentFlags = 0
        accent.GradientColor = 0
        data = WINCOMPATTRDATA()
        data.Attribute = 19  # WCA_ACCENT_POLICY
        data.SizeOfData = ctypes.sizeof(accent)
        data.Data = ctypes.pointer(accent)
        ctypes.windll.user32.SetWindowCompositionAttribute(int(hwnd), ctypes.byref(data))
    except Exception:
        pass


def _reposition_toasts():
    screen = QGuiApplication.primaryScreen()
    if not screen:
        return
    geo = screen.availableGeometry()
    margin_right = 18
    bottom_y = geo.bottom() - 18
    gap = 10
    for toast in list(_ACTIVE_TOASTS):
        if toast is None or not toast.isVisible():
            continue
        x = geo.right() - toast.width() - margin_right
        y = bottom_y - toast.height()
        toast.move(x, y)
        bottom_y = y - gap


class ToastNotification(QWidget):
    def __init__(
        self,
        title: str,
        message: str,
        accent: str = "#38BDF8",
        theme: str = "dark",
        duration_ms: int = 8000,
    ):
        super().__init__(None)
        self._accent = accent
        self._theme = theme
        self._remaining_ms = max(2000, int(duration_ms))

        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.Tool
            | Qt.WindowStaysOnTopHint
            | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)

        self._bg_normal = "rgba(15, 23, 42, 0.80)" if theme == "dark" else "rgba(255, 255, 255, 0.82)"
        self._bg_hover = "rgba(15, 23, 42, 0.90)" if theme == "dark" else "rgba(255, 255, 255, 0.92)"
        fg = "#F8FAFC" if theme == "dark" else "#0F172A"
        sub = "#CBD5E1" if theme == "dark" else "#334155"
        close_fg = "#94A3B8" if theme == "dark" else "#64748B"

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        self.card = QFrame()
        self._apply_card_style(hovered=False)
        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(14, 10, 10, 10)
        lay.setSpacing(4)

        hdr = QHBoxLayout()
        hdr.setContentsMargins(0, 0, 0, 0)
        hdr.setSpacing(8)

        t_lbl = QLabel(title)
        t_lbl.setStyleSheet(f"color: {fg}; font-size: 12px; font-weight: 700; border: none; background: transparent;")

        close_btn = QPushButton("?")
        close_btn.setFixedSize(20, 20)
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.setStyleSheet(
            f"QPushButton {{ color: {close_fg}; background: transparent; border: none; font-size: 11px; font-weight: 700; border-radius: 4px; }}"
            "QPushButton:hover { color: #FFFFFF; background: rgba(220, 38, 38, 0.85); }"
        )
        close_btn.clicked.connect(self._dismiss)

        hdr.addWidget(t_lbl, 1)
        hdr.addWidget(close_btn, alignment=Qt.AlignTop)

        m_lbl = QLabel(message)
        m_lbl.setStyleSheet(f"color: {sub}; font-size: 11px; border: none; background: transparent;")
        m_lbl.setWordWrap(True)

        lay.addLayout(hdr)
        lay.addWidget(m_lbl)
        root.addWidget(self.card)

        self.setFixedWidth(320)
        self.adjustSize()

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._dismiss)
        self._timer.start(self._remaining_ms)

    def _apply_card_style(self, hovered: bool):
        bg = self._bg_hover if hovered else self._bg_normal
        border_w = "2px" if hovered else "1px"
        self.card.setStyleSheet(
            f"QFrame {{ background: {bg}; border: {border_w} solid {self._accent}; "
            f"border-left: 4px solid {self._accent}; border-radius: 10px; }}"
        )

    def showEvent(self, event):
        super().showEvent(event)
        _enable_win_blur(self.winId())

    def enterEvent(self, event):
        if self._timer.isActive():
            self._remaining_ms = max(3000, self._timer.remainingTime())
            self._timer.stop()
        self._apply_card_style(hovered=True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        if not self._timer.isActive():
            self._timer.start(self._remaining_ms)
        self._apply_card_style(hovered=False)
        super().leaveEvent(event)

    def _dismiss(self):
        if self._timer.isActive():
            self._timer.stop()
        if self in _ACTIVE_TOASTS:
            _ACTIVE_TOASTS.remove(self)
        self.close()
        _reposition_toasts()


def show_toast(
    title: str,
    message: str,
    accent: str = "#38BDF8",
    theme: str = "dark",
    duration_ms: int = 8000,
):
    toast = ToastNotification(
        title, message, accent=accent, theme=theme, duration_ms=duration_ms
    )
    _ACTIVE_TOASTS.append(toast)
    toast.show()
    _reposition_toasts()
    return toast
