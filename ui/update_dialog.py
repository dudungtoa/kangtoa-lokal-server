from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout
)
from core.updater import VersionOperationWorker
from ui.styles import get_theme_qss
from ui.widgets import LogoAvatar


class UpdateDialog(QDialog):
    def __init__(self, update_info: dict, current_version: str, theme="dark", parent=None):
        super().__init__(parent)
        self._update_info = update_info or {}
        self._worker = None
        self._is_updating = False
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(390)
        self.setStyleSheet(get_theme_qss(theme))

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        box = QFrame()
        box.setObjectName("MainContainer")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)

        header = QHBoxLayout()
        logo = LogoAvatar(size=32)
        title = QLabel("Pembaruan KLS Tersedia")
        title.setObjectName("TitleLabel")
        header.addWidget(logo)
        header.addSpacing(8)
        header.addWidget(title)
        header.addStretch()
        layout.addLayout(header)

        ver_lbl = QLabel(f"Versi Anda: v{current_version}  ->  Versi Baru: v{self._update_info.get('version')}")
        ver_lbl.setStyleSheet("color: #22C55E; font-weight: 700; font-size: 12px;")
        layout.addWidget(ver_lbl)

        notes_title = QLabel("CATATAN PEMBARUAN")
        notes_title.setObjectName("SectionTitle")
        layout.addWidget(notes_title)

        notes = QLabel(self._update_info.get("release_notes", "Peningkatan stabilitas dan fitur baru."))
        notes.setObjectName("BodyText")
        notes.setWordWrap(True)
        layout.addWidget(notes)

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
        self.later_btn = QPushButton("Nanti")
        self.later_btn.setObjectName("IconBtn")
        self.later_btn.clicked.connect(self.reject)

        self.now_btn = QPushButton("Update Sekarang")
        self.now_btn.setObjectName("PrimaryBtn")
        self.now_btn.clicked.connect(self._start_update)

        btn_row.addWidget(self.later_btn)
        btn_row.addWidget(self.now_btn, 1)
        layout.addLayout(btn_row)

        root.addWidget(box)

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
