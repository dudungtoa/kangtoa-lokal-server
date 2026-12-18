import os
from PySide6.QtCore import Qt, QRectF, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGO_PATH = os.path.join(BASE_DIR, "assets", "logo-kangtoa.png")


class LogoAvatar(QWidget):
    def __init__(self, size=32, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._pixmap = QPixmap(LOGO_PATH) if os.path.exists(LOGO_PATH) else QPixmap()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)

        w, h = self.width(), self.height()
        path = QPainterPath()
        path.addEllipse(QRectF(0, 0, w, h))
        painter.setClipPath(path)

        if not self._pixmap.isNull():
            scaled = self._pixmap.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            x = (w - scaled.width()) // 2
            y = (h - scaled.height()) // 2
            painter.drawPixmap(x, y, scaled)
        else:
            painter.setBrush(QColor("#2AABEE"))
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(QRectF(0, 0, w, h))
            painter.setPen(QColor("#FFFFFF"))
            painter.setFont(QFont("Segoe UI", max(8, int(w * 0.32)), QFont.Bold))
            painter.drawText(QRectF(0, 0, w, h), Qt.AlignCenter, "KLS")


class WifiPingIcon(QWidget):
    def __init__(self, size=24, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._color = QColor("#22C55E")
        self._active = True

    def set_status(self, color_hex: str, active: bool = True):
        self._color = QColor(color_hex)
        self._active = active
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        w, h = self.width(), self.height()
        cx, cy = w / 2, h * 0.78

        pen = QPen(self._color, max(2.0, w * 0.09))
        pen.setCapStyle(Qt.RoundCap)
        painter.setPen(pen)

        radii = [w * 0.22, w * 0.36, w * 0.50]
        for idx, r in enumerate(radii):
            if not self._active and idx > 0:
                pen.setColor(QColor("#94A3B8"))
                painter.setPen(pen)
            rect = QRectF(cx - r, cy - r, r * 2, r * 2)
            painter.drawArc(rect, 45 * 16, 90 * 16)

        painter.setBrush(self._color)
        painter.setPen(Qt.NoPen)
        dot_r = max(2.0, w * 0.08)
        painter.drawEllipse(QRectF(cx - dot_r, cy - dot_r, dot_r * 2, dot_r * 2))


class SpeedGaugeWidget(QWidget):
    action_clicked = Signal()

    def __init__(self, theme="dark", parent=None):
        super().__init__(parent)
        self.setMinimumSize(230, 215)
        self._mbps = 0.0
        self._progress = 0.0
        self._phase = "Siap Menguji"
        self._running = False
        self._theme = theme

    def set_theme(self, theme: str):
        self._theme = theme
        self.update()

    def set_state(self, running: bool, phase: str = "Siap Menguji"):
        self._running = running
        self._phase = phase
        if not running and phase == "Siap Menguji":
            self._mbps = 0.0
            self._progress = 0.0
        self.update()

    def update_speed(self, mbps: float, progress: float, phase: str):
        self._mbps = mbps
        self._progress = max(0.0, min(1.0, progress))
        self._phase = phase
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.action_clicked.emit()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        is_light = self._theme == "light"
        track_color = QColor("#E2E8F0" if is_light else "#22303F")
        inner_bg = QColor("#FFFFFF" if is_light else "#17212B")
        main_text = QColor("#0F172A" if is_light else "#FFFFFF")
        sub_text = QColor("#64748B" if is_light else "#8E9FAD")

        w, h = self.width(), self.height()
        size = min(w, h) - 24
        cx, cy = w / 2, h / 2 + 4
        r = size / 2
        arc_rect = QRectF(cx - r, cy - r, size, size)

        bg_pen = QPen(track_color, 12)
        bg_pen.setCapStyle(Qt.RoundCap)
        painter.setPen(bg_pen)
        painter.drawArc(arc_rect, 225 * 16, -270 * 16)

        if self._progress > 0:
            grad = QLinearGradient(cx - r, cy, cx + r, cy)
            grad.setColorAt(0.0, QColor("#7C3AED"))
            grad.setColorAt(0.5, QColor("#2AABEE"))
            grad.setColorAt(1.0, QColor("#22C55E"))
            fg_pen = QPen(grad, 12)
            fg_pen.setCapStyle(Qt.RoundCap)
            painter.setPen(fg_pen)
            painter.drawArc(arc_rect, 225 * 16, int(-270 * self._progress * 16))

        inner_r = r - 24
        painter.setPen(QPen(QColor("#2AABEE" if not self._running else "#EF4444"), 2))
        painter.setBrush(inner_bg)
        painter.drawEllipse(QRectF(cx - inner_r, cy - inner_r, inner_r * 2, inner_r * 2))

        if not self._running and self._mbps == 0.0:
            painter.setPen(main_text)
            painter.setFont(QFont("Segoe UI", 18, QFont.Bold))
            painter.drawText(QRectF(cx - inner_r, cy - 22, inner_r * 2, 32), Qt.AlignCenter, "MULAI")

            painter.setPen(sub_text)
            painter.setFont(QFont("Segoe UI", 9))
            painter.drawText(QRectF(cx - inner_r, cy + 12, inner_r * 2, 20), Qt.AlignCenter, "Klik untuk uji")
        else:
            painter.setPen(main_text)
            painter.setFont(QFont("Segoe UI", 22, QFont.Bold))
            painter.drawText(QRectF(cx - inner_r, cy - 28, inner_r * 2, 36), Qt.AlignCenter, f"{self._mbps:.1f}")

            painter.setPen(QColor("#2AABEE"))
            painter.setFont(QFont("Segoe UI", 9, QFont.Bold))
            painter.drawText(QRectF(cx - inner_r, cy + 8, inner_r * 2, 18), Qt.AlignCenter, "Mbps")

            if self._running:
                painter.setPen(QColor("#EF4444"))
                painter.setFont(QFont("Segoe UI", 8, QFont.Bold))
                painter.drawText(QRectF(cx - inner_r, cy + 28, inner_r * 2, 18), Qt.AlignCenter, "BATAL")

        painter.setPen(sub_text)
        painter.setFont(QFont("Segoe UI", 9, QFont.DemiBold))
        painter.drawText(QRectF(0, h - 22, w, 20), Qt.AlignCenter, self._phase)