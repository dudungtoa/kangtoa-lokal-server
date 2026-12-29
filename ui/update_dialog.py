from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QTextOption
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QTextBrowser, QVBoxLayout
)
from core.updater import VersionOperationWorker
from ui.styles import get_theme_qss
from ui.widgets import LogoAvatar


def _format_release_notes_markdown(text: str) -> str:
    """Memastikan catatan rilis Markdown maupun poin '•' dari version.json terender rapi."""
    raw = (text or "").strip()
    if not raw:
        return "Peningkatan stabilitas dan fitur baru."
    lines = []
    for ln in raw.splitlines():
        s = ln.lstrip()
        if s.startswith("• "):
            lines.append("- " + s[2:])
        else:
            lines.append(ln)
    return "\n".join(lines)


class UpdateDialog(QDialog):
    def __init__(self, update_info: dict, current_version: str, theme="dark", parent=None):
        super().__init__(parent)
        self._update_info = update_info or {}
        self._theme = theme
        self._worker = None
        self._is_updating = False
        self._drag_offset = None
        self._has_backdrop = parent is not None and parent.isVisible()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet(get_theme_qss(theme))

        is_light = theme == "light"
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        backdrop = QFrame()
        backdrop.setObjectName("UpdateModalBackdrop")
        if self._has_backdrop:
            backdrop_bg = "rgba(15, 23, 42, 0.50)" if is_light else "rgba(2, 6, 23, 0.72)"
            backdrop.setStyleSheet(
                f"QFrame#UpdateModalBackdrop {{ background-color: {backdrop_bg}; border-radius: 18px; }}"
            )
            self.setGeometry(parent.geometry())
        else:
            backdrop.setStyleSheet("QFrame#UpdateModalBackdrop { background: transparent; }")
            self.setFixedWidth(430)
            self.setMaximumHeight(540)

        b_lay = QVBoxLayout(backdrop)
        b_lay.setContentsMargins(18, 18, 18, 18) if self._has_backdrop else b_lay.setContentsMargins(0, 0, 0, 0)
        b_lay.setAlignment(Qt.AlignCenter)

        box = QFrame()
        box.setObjectName("UpdateModalCard")
        box.setFixedWidth(430)
        box.setMaximumHeight(540)
        modal_bg = "#FFFFFF" if is_light else "#0E1621"
        modal_bd = "#CBD5E1" if is_light else "#2AABEE"
        box.setStyleSheet(
            f"QFrame#UpdateModalCard {{ background-color: {modal_bg}; "
            f"border: 1.5px solid {modal_bd}; border-radius: 16px; }}"
        )
        layout = QVBoxLayout(box)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)

        # 1. PINNED HEADER
        header = QHBoxLayout()
        logo = LogoAvatar(size=32)
        title = QLabel("Pembaruan KLS Tersedia")
        title.setObjectName("TitleLabel")
        header.addWidget(logo)
        header.addSpacing(8)
        header.addWidget(title)
        header.addStretch()
        layout.addLayout(header)

        ver_lbl = QLabel(f"Versi Anda: v{current_version}  →  Versi Baru: v{self._update_info.get('version')}")
        ver_lbl.setStyleSheet(
            f"color: {'#16A34A' if is_light else '#22C55E'}; font-weight: 700; font-size: 12px;"
        )
        ver_lbl.setWordWrap(True)
        layout.addWidget(ver_lbl)

        notes_title = QLabel("CATATAN PEMBARUAN")
        notes_title.setObjectName("SectionTitle")
        layout.addWidget(notes_title)

        # 2. SCROLLABLE MARKDOWN BODY
        self.notes_view = QTextBrowser()
        self.notes_view.setOpenExternalLinks(True)
        self.notes_view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.notes_view.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.notes_view.setMinimumHeight(140)
        self.notes_view.setMaximumHeight(285)

        body_bg = "#F8FAFC" if is_light else "#090E15"
        body_fg = "#1E293B" if is_light else "#E2E8F0"
        h_color = "#0284C7" if is_light else "#38BDF8"
        body_bd = "#CBD5E1" if is_light else "#1E2C3A"
        code_bg = "#E2E8F0" if is_light else "#17212B"
        self.notes_view.setStyleSheet(
            f"QTextBrowser {{ background-color: {body_bg}; color: {body_fg}; "
            f"border: 1px solid {body_bd}; border-radius: 10px; padding: 10px; "
            f"font-family: 'Segoe UI', 'Inter', sans-serif; font-size: 12px; }}"
        )
        self.notes_view.document().setDefaultStyleSheet(
            f"body {{ color: {body_fg}; font-family: 'Segoe UI', sans-serif; font-size: 12px; line-height: 1.45; }}"
            f"h1 {{ font-size: 15px; color: {h_color}; margin-top: 4px; margin-bottom: 6px; }}"
            f"h2 {{ font-size: 13.5px; color: {h_color}; margin-top: 8px; margin-bottom: 4px; }}"
            f"h3 {{ font-size: 12.5px; color: {h_color}; margin-top: 6px; margin-bottom: 3px; }}"
            f"p {{ margin-top: 3px; margin-bottom: 6px; }}"
            f"ul, ol {{ margin-left: 16px; margin-top: 2px; margin-bottom: 6px; }}"
            f"li {{ margin-bottom: 4px; }}"
            f"a {{ color: {h_color}; text-decoration: none; }}"
            f"code {{ background-color: {code_bg}; font-family: Consolas, monospace; font-size: 11px; padding: 1px 4px; }}"
        )
        raw_notes = self._update_info.get("release_notes", "Peningkatan stabilitas dan fitur baru.")
        self.notes_view.setMarkdown(_format_release_notes_markdown(raw_notes))
        layout.addWidget(self.notes_view, 1)

        # 3. PINNED FOOTER
        self.status_lbl = QLabel("")
        self.status_lbl.setObjectName("SubtitleLabel")
        self.status_lbl.setWordWrap(True)
        self.status_lbl.hide()
        layout.addWidget(self.status_lbl)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setFormat("%p%")
        self.progress_bar.hide()
        layout.addWidget(self.progress_bar)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.later_btn = QPushButton("Nanti")
        self.later_btn.setObjectName("IconBtn")
        self.later_btn.setMinimumHeight(30)
        self.later_btn.setCursor(Qt.PointingHandCursor)
        self.later_btn.clicked.connect(self.reject)

        self.now_btn = QPushButton("Update Sekarang")
        self.now_btn.setObjectName("PrimaryBtn")
        self.now_btn.setMinimumHeight(30)
        self.now_btn.setCursor(Qt.PointingHandCursor)
        self.now_btn.clicked.connect(self._start_update)

        btn_row.addWidget(self.later_btn)
        btn_row.addWidget(self.now_btn, 1)
        layout.addLayout(btn_row)

        b_lay.addWidget(box)
        root.addWidget(backdrop)

    def mousePressEvent(self, event):
        if not self._has_backdrop and event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None

    def _start_update(self):
        if self._is_updating:
            return
        self._is_updating = True
        self.now_btn.setEnabled(False)
        self.later_btn.setEnabled(False)
        self.progress_bar.setValue(5)
        self.progress_bar.show()
        self.status_lbl.setText("Menyiapkan pembaruan...")
        self.status_lbl.show()

        repo = self._update_info.get("repo", "dudungtoa/kangtoa-lokal-server")
        self._worker = VersionOperationWorker(mode="update", repo=repo)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished_result.connect(self._on_finished)
        self._worker.start()

    def _on_progress(self, pct: int, msg: str):
        self.progress_bar.setValue(max(0, min(100, int(pct))))
        self.status_lbl.setText(msg)
        self.status_lbl.show()

    def _on_finished(self, ok: bool, msg: str):
        if ok:
            self.progress_bar.setValue(100)
            self.status_lbl.setText("Selesai! Versi berhasil diperbarui. Memulai ulang KLS...")
            self._is_updating = False
            QTimer.singleShot(1200, self.accept)
        else:
            self._is_updating = False
            self.status_lbl.setText(msg)
            self.now_btn.setEnabled(True)
            self.later_btn.setEnabled(True)

    def done(self, result: int):
        if self._is_updating and self._worker and self._worker.isRunning():
            return
        if self._worker and self._worker.isRunning():
            self._worker.wait(1500)
        super().done(result)
