import os
import re
from PySide6.QtCore import Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPixmap, QTextOption
from PySide6.QtWidgets import (
    QApplication, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton,
    QComboBox, QMessageBox, QStyledItemDelegate, QTextBrowser, QVBoxLayout
)
from core.i18n import tr
from core.updater import UpdateChecker, fetch_available_versions, run_version_switch_script
from ui.styles import get_theme_qss
from ui.widgets import LogoAvatar

PORTFOLIO_URL = "https://dudungtoa.github.io/my-cv/"
GITHUB_URL = "https://github.com/dudungtoa/kangtoa-lokal-server"
SAWERIA_URL = "https://saweria.co/dudungtoa"


def _clean_markdown_for_mobile(md_text: str) -> str:
    """Membersihkan sisa skrip/badge gambar eksternal agar rapi di layar mobile-style."""
    text = md_text or ""
    # Buang sisa skrip PowerShell bila ada
    text = re.sub(r"^\s*\$readme\s*=\s*@'[\r\n]*", "", text)
    text = re.sub(r"\s*'@[\s\S]*\Z", "", text)
    # Buang tag HTML img & badge markdown eksternal yang memicu ikon kertas kosong
    text = re.sub(r"<img[^>]*>", "", text, flags=re.IGNORECASE)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    # Buang div/p center HTML kosong
    text = re.sub(r"</?(?:div|p|center)[^>]*>", "", text, flags=re.IGNORECASE)
    # Rapikan spasi baris berlebih
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


class ReadmeDialog(QDialog):
    def __init__(self, theme: str = "dark", lang: str = "id", parent=None):
        super().__init__(parent)
        self._theme = theme
        self._lang = "en" if str(lang).lower().startswith("en") else "id"
        self._drag_offset = None
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(410, 560)
        self.setStyleSheet(get_theme_qss(theme))

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        box = QFrame()
        box.setObjectName("MainContainer")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        hdr = QHBoxLayout()
        title = QLabel(tr("about_app_btn", self._lang))
        title.setObjectName("TitleLabel")
        close_btn = QPushButton("✕")
        close_btn.setObjectName("IconBtn")
        close_btn.setFixedSize(26, 26)
        close_btn.clicked.connect(self.accept)
        hdr.addWidget(title, 1)
        hdr.addWidget(close_btn)
        layout.addLayout(hdr)

        self.viewer = QTextBrowser()
        self.viewer.setOpenExternalLinks(True)
        self.viewer.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.viewer.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)

        bg = "#FFFFFF" if theme == "light" else "#090E15"
        fg = "#1E293B" if theme == "light" else "#E2E8F0"
        h_color = "#0284C7" if theme == "light" else "#38BDF8"
        border = "#CBD5E1" if theme == "light" else "#1E2C3A"
        self.viewer.setStyleSheet(
            f"QTextBrowser {{ background-color: {bg}; color: {fg}; "
            f"border: 1px solid {border}; border-radius: 12px; padding: 12px; "
            f"font-family: 'Segoe UI', 'Inter', sans-serif; font-size: 12px; }}"
        )
        self.viewer.document().setDefaultStyleSheet(
            f"body {{ color: {fg}; font-family: 'Segoe UI', sans-serif; font-size: 12px; line-height: 1.5; }}"
            f"h1 {{ font-size: 16px; color: {h_color}; margin-top: 6px; margin-bottom: 6px; }}"
            f"h2 {{ font-size: 14px; color: {h_color}; margin-top: 12px; margin-bottom: 4px; }}"
            f"h3 {{ font-size: 12.5px; color: {fg}; margin-top: 8px; margin-bottom: 4px; }}"
            f"p {{ margin-top: 4px; margin-bottom: 8px; }}"
            f"ul {{ margin-left: 16px; margin-top: 2px; margin-bottom: 8px; }}"
            f"li {{ margin-bottom: 4px; }}"
            f"a {{ color: {h_color}; text-decoration: none; }}"
            f"code {{ font-family: Consolas, monospace; font-size: 11px; }}"
        )

        self.viewer.setMarkdown(self._load_local_readme())
        layout.addWidget(self.viewer, 1)

        btn_row = QHBoxLayout()
        gh_btn = QPushButton("GitHub Repo")
        gh_btn.setObjectName("IconBtn")
        gh_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(GITHUB_URL)))

        ok_btn = QPushButton(tr("btn_close", self._lang))
        ok_btn.setObjectName("PrimaryBtn")
        ok_btn.clicked.connect(self.accept)

        btn_row.addWidget(gh_btn)
        btn_row.addWidget(ok_btn, 1)
        layout.addLayout(btn_row)
        root.addWidget(box)

    def _load_local_readme(self) -> str:
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        preferred = "README_EN.md" if self._lang == "en" else "README.md"
        for name in (preferred, "README.md"):
            path = os.path.join(base_dir, name)
            if os.path.exists(path):
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        return _clean_markdown_for_mobile(f.read())
                except Exception:
                    pass
        return (
            "Local README file not found."
            if self._lang == "en"
            else "File README.md lokal tidak ditemukan."
        )

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None


class SupportDialog(QDialog):
    def __init__(self, theme: str = "dark", lang: str = "id", parent=None):
        super().__init__(parent)
        self._theme = theme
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
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(10)

        hdr = QHBoxLayout()
        title = QLabel(tr("donate_title", self._lang))
        title.setObjectName("TitleLabel")
        close_btn = QPushButton("✕")
        close_btn.setObjectName("IconBtn")
        close_btn.setFixedSize(26, 26)
        close_btn.clicked.connect(self.accept)
        hdr.addWidget(title, 1)
        hdr.addWidget(close_btn)
        layout.addLayout(hdr)

        logo_row = QHBoxLayout()
        logo_row.addStretch()
        logo_row.addWidget(LogoAvatar(size=46))
        logo_row.addStretch()
        layout.addLayout(logo_row)

        body = QLabel(tr("donate_body", self._lang))
        body.setObjectName("BodyText")
        body.setAlignment(Qt.AlignCenter)
        body.setWordWrap(True)
        layout.addWidget(body)

        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        qr_path = os.path.join(base_dir, "assets", "qr-saweria.png")
        if os.path.exists(qr_path):
            qr_card = QFrame()
            qr_card.setStyleSheet(
                "QFrame { background-color: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 12px; }"
            )
            qr_lay = QVBoxLayout(qr_card)
            qr_lay.setContentsMargins(10, 10, 10, 10)
            qr_lbl = QLabel()
            qr_lbl.setAlignment(Qt.AlignCenter)
            src_pix = QPixmap(qr_path)
            if not src_pix.isNull():
                # FastTransformation menjaga tepi kotak QR tetap tajam (tidak blur)
                scaled = src_pix.scaled(
                    210, 210, Qt.KeepAspectRatio, Qt.FastTransformation
                )
                qr_lbl.setPixmap(scaled)
            qr_lay.addWidget(qr_lbl)
            layout.addWidget(qr_card, alignment=Qt.AlignCenter)

            qr_hint = QLabel(
                "Scan with your Phone Camera to open Saweria (not direct QRIS payment)."
                if self._lang == "en"
                else "Scan pakai Kamera HP untuk membuka halaman Saweria (bukan QRIS langsung)."
            )
            qr_hint.setObjectName("SubtitleLabel")
            qr_hint.setAlignment(Qt.AlignCenter)
            qr_hint.setWordWrap(True)
            layout.addWidget(qr_hint)

        open_btn = QPushButton(tr("donate_open_btn", self._lang))
        open_btn.setObjectName("PrimaryBtn")
        open_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(SAWERIA_URL)))
        layout.addWidget(open_btn)

        sec_row = QHBoxLayout()
        self.copy_btn = QPushButton(tr("donate_copy_btn", self._lang))
        self.copy_btn.setObjectName("IconBtn")
        self.copy_btn.clicked.connect(self._copy_link)

        close_b = QPushButton(tr("btn_close", self._lang))
        close_b.setObjectName("IconBtn")
        close_b.clicked.connect(self.accept)

        sec_row.addWidget(self.copy_btn, 1)
        sec_row.addWidget(close_b)
        layout.addLayout(sec_row)

        note = QLabel(tr("donate_note", self._lang))
        note.setObjectName("SubtitleLabel")
        note.setAlignment(Qt.AlignCenter)
        note.setWordWrap(True)
        layout.addWidget(note)

        root.addWidget(box)

    def _copy_link(self):
        QApplication.clipboard().setText(SAWERIA_URL)
        self.copy_btn.setText(tr("donate_copied", self._lang))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None


class AboutDialog(QDialog):
    update_found = Signal(dict)

    def __init__(self, version_info: dict, theme: str = "dark", parent=None, lang: str = "id"):
        super().__init__(parent)
        self.version_info = version_info or {}
        self._theme = theme
        self._lang = "en" if str(lang).lower().startswith("en") else "id"
        self._checker = None
        self._drag_offset = None

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(370)
        self.setStyleSheet(get_theme_qss(theme))

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        box = QFrame()
        box.setObjectName("MainContainer")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(10)

        hdr = QHBoxLayout()
        title = QLabel(tr("about_title", self._lang))
        title.setObjectName("TitleLabel")
        close_btn = QPushButton("✕")
        close_btn.setObjectName("IconBtn")
        close_btn.setFixedSize(26, 26)
        close_btn.clicked.connect(self.accept)
        hdr.addWidget(title, 1)
        hdr.addWidget(close_btn)
        layout.addLayout(hdr)

        logo_row = QHBoxLayout()
        logo_row.addStretch()
        logo_row.addWidget(LogoAvatar(size=56))
        logo_row.addStretch()
        layout.addLayout(logo_row)

        ver_txt = self.version_info.get("version", "0.2.0-beta")
        app_lbl = QLabel(f"KLS (KangToa Lokal Server) • v{ver_txt}")
        app_lbl.setStyleSheet("font-size: 13px; font-weight: 700; color: #2AABEE;")
        app_lbl.setAlignment(Qt.AlignCenter)
        layout.addWidget(app_lbl)

        desc_id = (
            "Proyek open source (MIT License) untuk memudahkan operasional jaringan kantor, "
            "sharing printer otomatis, transfer file lokal, dan kendali server jarak jauh."
        )
        desc_en = (
            "An open-source (MIT License) desktop utility for office networking, "
            "automatic printer sharing, local file transfers, and remote server tools."
        )
        desc = QLabel(desc_en if self._lang == "en" else desc_id)
        desc.setObjectName("BodyText")
        desc.setAlignment(Qt.AlignCenter)
        desc.setWordWrap(True)
        layout.addWidget(desc)

        readme_btn = QPushButton(tr("about_app_btn", self._lang))
        readme_btn.setObjectName("IconBtn")
        readme_btn.clicked.connect(lambda: ReadmeDialog(self._theme, self._lang, self).exec())
        layout.addWidget(readme_btn)

        donate_btn = QPushButton(f"♥ {tr('about_donate_btn', self._lang)}")
        donate_btn.setObjectName("PrimaryBtn")
        donate_btn.clicked.connect(lambda: SupportDialog(self._theme, self._lang, self).exec())
        layout.addWidget(donate_btn)

        row1 = QHBoxLayout()
        cv_btn = QPushButton("Portofolio (CV)")
        cv_btn.setObjectName("IconBtn")
        cv_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(PORTFOLIO_URL)))

        gh_btn = QPushButton("GitHub Repo")
        gh_btn.setObjectName("IconBtn")
        gh_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(GITHUB_URL)))

        row1.addWidget(cv_btn)
        row1.addWidget(gh_btn)
        layout.addLayout(row1)

        row2 = QHBoxLayout()
        self.upd_btn = QPushButton("Check Updates" if self._lang == "en" else "Cek Pembaruan")
        self.upd_btn.setObjectName("IconBtn")
        self.upd_btn.clicked.connect(self._check_update)

        self.copy_btn = QPushButton("Copy Repo" if self._lang == "en" else "Salin Repo")
        self.copy_btn.setObjectName("IconBtn")
        self.copy_btn.clicked.connect(self._copy_repo)

        row2.addWidget(self.upd_btn)
        row2.addWidget(self.copy_btn)
        layout.addLayout(row2)

        ver_btn = QPushButton("Switch / Downgrade Version" if self._lang == "en" else "Pilih Versi / Downgrade")
        ver_btn.setObjectName("IconBtn")
        ver_btn.clicked.connect(self._open_version_switcher)
        layout.addWidget(ver_btn)

        self.status_lbl = QLabel("")
        self.status_lbl.setObjectName("SubtitleLabel")
        self.status_lbl.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.status_lbl)

        root.addWidget(box)

    def _open_version_switcher(self):
        dlg = VersionSwitchDialog(self.version_info, self._theme, self._lang, self)
        dlg.exec()

    def _copy_repo(self):
        QApplication.clipboard().setText(GITHUB_URL)
        self.copy_btn.setText(tr("donate_copied", self._lang))

    def _check_update(self):
        if self._checker and self._checker.isRunning():
            return
        self.upd_btn.setEnabled(False)
        self.status_lbl.setText(
            "Checking GitHub..." if self._lang == "en" else "Memeriksa GitHub..."
        )
        self._checker = UpdateChecker(self.version_info)
        self._checker.update_available.connect(self._on_update_found)
        self._checker.up_to_date.connect(self._on_up_to_date)
        self._checker.check_failed.connect(self._on_check_failed)
        self._checker.finished.connect(self._on_check_done)
        self._checker.start()

    def _on_update_found(self, info: dict):
        self.status_lbl.setText(f"Update available: v{info.get('version')}")
        self.update_found.emit(info)

    def _on_up_to_date(self, _ver: str):
        self.status_lbl.setText(
            "You are using the latest version."
            if self._lang == "en"
            else "Anda sudah memakai versi terbaru."
        )

    def _on_check_failed(self, err: str):
        self.status_lbl.setText(
            f"Update check failed: {err}"
            if self._lang == "en"
            else f"Gagal memeriksa pembaruan: {err}"
        )

    def _on_check_done(self):
        self.upd_btn.setEnabled(True)

    def done(self, result: int):
        if self._checker and self._checker.isRunning():
            self._checker.wait(1500)
        super().done(result)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None

class WhatsNewDialog(QDialog):
    def __init__(self, version_info: dict, theme: str = "dark", lang: str = "id", parent=None):
        super().__init__(parent)
        self._lang = "en" if str(lang).lower().startswith("en") else "id"
        self._drag_offset = None
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(380)
        self.setStyleSheet(get_theme_qss(theme))

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        box = QFrame()
        box.setObjectName("MainContainer")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)

        hdr = QHBoxLayout()
        ver = (version_info or {}).get("version", "0.2.1-beta")
        title_txt = f"What's New in v{ver}" if self._lang == "en" else f"Apa yang Baru di v{ver}"
        title = QLabel(title_txt)
        title.setObjectName("TitleLabel")
        close_btn = QPushButton("✕")
        close_btn.setObjectName("IconBtn")
        close_btn.setFixedSize(26, 26)
        close_btn.clicked.connect(self.accept)
        hdr.addWidget(title, 1)
        hdr.addWidget(close_btn)
        layout.addLayout(hdr)

        sub = QLabel(
            "KLS has been updated successfully! Here is what changed:"
            if self._lang == "en"
            else "KLS berhasil diperbarui! Berikut ringkasan fitur dan perubahan terbaru:"
        )
        sub.setObjectName("SubtitleLabel")
        sub.setWordWrap(True)
        layout.addWidget(sub)

        notes = (version_info or {}).get("changelog") or (
            "Bug fixes and performance improvements."
            if self._lang == "en"
            else "Perbaikan bug dan peningkatan performa sistem."
        )
        body_card = QFrame()
        body_card.setObjectName("Card")
        b_lay = QVBoxLayout(body_card)
        b_lay.setContentsMargins(12, 10, 12, 10)
        body_lbl = QLabel(notes)
        body_lbl.setObjectName("BodyText")
        body_lbl.setWordWrap(True)
        b_lay.addWidget(body_lbl)
        layout.addWidget(body_card)

        ok_btn = QPushButton("Got it" if self._lang == "en" else "Mengerti")
        ok_btn.setObjectName("PrimaryBtn")
        ok_btn.clicked.connect(self.accept)
        layout.addWidget(ok_btn)

        root.addWidget(box)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None


class _FetchTagsWorker(QThread):
    done = Signal(list)

    def __init__(self, repo: str):
        super().__init__()
        self.repo = repo

    def run(self):
        self.done.emit(fetch_available_versions(self.repo))


class VersionSwitchDialog(QDialog):
    def __init__(self, version_info: dict, theme: str = "dark", lang: str = "id", parent=None):
        super().__init__(parent)
        self._lang = "en" if str(lang).lower().startswith("en") else "id"
        self._repo = (version_info or {}).get("repo", "dudungtoa/kangtoa-lokal-server")
        self._drag_offset = None
        self._tags_worker = None
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(360)
        self.setStyleSheet(get_theme_qss(theme))

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        box = QFrame()
        box.setObjectName("MainContainer")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)

        hdr = QHBoxLayout()
        title = QLabel("Switch / Downgrade Version" if self._lang == "en" else "Pilih Versi / Downgrade")
        title.setObjectName("TitleLabel")
        close_btn = QPushButton("✕")
        close_btn.setObjectName("IconBtn")
        close_btn.setFixedSize(26, 26)
        close_btn.clicked.connect(self.reject)
        hdr.addWidget(title, 1)
        hdr.addWidget(close_btn)
        layout.addLayout(hdr)

        desc = QLabel(
            "Select an available Git tag to switch or roll back if the latest version has an issue."
            if self._lang == "en"
            else "Pilih versi (Git Tag) yang tersedia untuk berpindah atau kembali ke versi stabil."
        )
        desc.setObjectName("SubtitleLabel")
        desc.setWordWrap(True)
        layout.addWidget(desc)

        self.combo = QComboBox()
        self.combo.setItemDelegate(QStyledItemDelegate(self.combo))
        self.combo.setCursor(Qt.PointingHandCursor)
        self.combo.addItem("Loading versions..." if self._lang == "en" else "Memuat daftar versi...", "")
        self.combo.setEnabled(False)
        layout.addWidget(self.combo)

        btn_row = QHBoxLayout()
        cancel_btn = QPushButton(tr("btn_cancel", self._lang))
        cancel_btn.setObjectName("IconBtn")
        cancel_btn.clicked.connect(self.reject)

        self.apply_btn = QPushButton("Switch Version" if self._lang == "en" else "Pindah Versi")
        self.apply_btn.setObjectName("PrimaryBtn")
        self.apply_btn.setEnabled(False)
        self.apply_btn.clicked.connect(self._apply_switch)

        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(self.apply_btn, 1)
        layout.addLayout(btn_row)
        root.addWidget(box)

        self._tags_worker = _FetchTagsWorker(self._repo)
        self._tags_worker.done.connect(self._on_tags_loaded)
        self._tags_worker.start()

    def _on_tags_loaded(self, tags: list):
        self.combo.clear()
        if tags:
            for t in tags:
                if t.endswith("-beta-stable"):
                    label = t[:-12] + " (beta stabil)"
                elif t.endswith("-stable"):
                    label = t[:-7] + " (stabil)"
                else:
                    label = t
                self.combo.addItem(label, t)
            self.combo.setEnabled(True)
            self.apply_btn.setEnabled(True)
        else:
            self.combo.addItem("No Git tags found" if self._lang == "en" else "Belum ada Git Tag", "")
            self.combo.setEnabled(False)
            self.apply_btn.setEnabled(False)

    def done(self, result: int):
        if self._tags_worker and self._tags_worker.isRunning():
            self._tags_worker.wait(1500)
        super().done(result)

    def _apply_switch(self):
        target = str(self.combo.currentData() or "").strip()
        if not target:
            return
        ans = QMessageBox.question(
            self,
            "Confirm Version Switch" if self._lang == "en" else "Konfirmasi Pindah Versi",
            f"Switch KLS to {target} and restart?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if ans == QMessageBox.Yes:
            run_version_switch_script(target, self._repo)
            QApplication.quit()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
