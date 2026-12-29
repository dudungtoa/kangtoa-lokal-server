import os
import re
from PySide6.QtCore import Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPixmap, QTextOption
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton,
    QComboBox, QMessageBox, QStyledItemDelegate, QTextBrowser, QVBoxLayout
)
from core.i18n import tr
from core.updater import (
    UpdateChecker,
    VersionOperationWorker,
    fetch_available_versions,
    spawn_relaunch_script,
)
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

        self.check_progress = QProgressBar()
        self.check_progress.setRange(0, 0)
        self.check_progress.setTextVisible(False)
        self.check_progress.setFixedHeight(8)
        self.check_progress.hide()
        layout.addWidget(self.check_progress)

        self.status_lbl = QLabel("")
        self.status_lbl.setObjectName("SubtitleLabel")
        self.status_lbl.setAlignment(Qt.AlignCenter)
        self.status_lbl.setWordWrap(True)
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
        self.check_progress.show()
        self.status_lbl.setText(
            "Checking GitHub..." if self._lang == "en" else "Memeriksa pembaruan di GitHub..."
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
        self.check_progress.hide()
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
        self._has_backdrop = parent is not None and parent.isVisible()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet(get_theme_qss(theme))

        is_light = theme == "light"
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        backdrop = QFrame()
        backdrop.setObjectName("WhatsNewBackdrop")
        if self._has_backdrop:
            backdrop_bg = "rgba(15, 23, 42, 0.50)" if is_light else "rgba(2, 6, 23, 0.72)"
            backdrop.setStyleSheet(
                f"QFrame#WhatsNewBackdrop {{ background-color: {backdrop_bg}; border-radius: 18px; }}"
            )
            self.setGeometry(parent.geometry())
        else:
            backdrop.setStyleSheet("QFrame#WhatsNewBackdrop { background: transparent; }")
            self.setFixedWidth(410)
            self.setMaximumHeight(500)

        b_lay = QVBoxLayout(backdrop)
        b_lay.setContentsMargins(18, 18, 18, 18) if self._has_backdrop else b_lay.setContentsMargins(0, 0, 0, 0)
        b_lay.setAlignment(Qt.AlignCenter)

        box = QFrame()
        box.setObjectName("WhatsNewModalCard")
        box.setFixedWidth(410)
        box.setMaximumHeight(500)
        modal_bg = "#FFFFFF" if is_light else "#0E1621"
        modal_bd = "#CBD5E1" if is_light else "#2AABEE"
        box.setStyleSheet(
            f"QFrame#WhatsNewModalCard {{ background-color: {modal_bg}; "
            f"border: 1.5px solid {modal_bd}; border-radius: 16px; }}"
        )
        layout = QVBoxLayout(box)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)

        # 1. PINNED HEADER
        hdr = QHBoxLayout()
        ver = (version_info or {}).get("version", "0.2.1-beta")
        title_txt = f"What's New in v{ver}" if self._lang == "en" else f"Apa yang Baru di v{ver}"
        title = QLabel(title_txt)
        title.setObjectName("TitleLabel")
        close_btn = QPushButton("✕")
        close_btn.setObjectName("IconBtn")
        close_btn.setFixedSize(26, 26)
        close_btn.setCursor(Qt.PointingHandCursor)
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

        # 2. SCROLLABLE MARKDOWN BODY
        raw_notes = (version_info or {}).get("changelog") or (
            "Bug fixes and performance improvements."
            if self._lang == "en"
            else "Perbaikan bug dan peningkatan performa sistem."
        )
        md_lines = []
        for ln in str(raw_notes).strip().splitlines():
            s = ln.lstrip()
            md_lines.append(("- " + s[2:]) if s.startswith("• ") else ln)
        md_notes = "\n".join(md_lines)

        notes_view = QTextBrowser()
        notes_view.setOpenExternalLinks(True)
        notes_view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        notes_view.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        notes_view.setMinimumHeight(130)
        notes_view.setMaximumHeight(280)

        body_bg = "#F8FAFC" if is_light else "#090E15"
        body_fg = "#1E293B" if is_light else "#E2E8F0"
        h_color = "#0284C7" if is_light else "#38BDF8"
        body_bd = "#CBD5E1" if is_light else "#1E2C3A"
        code_bg = "#E2E8F0" if is_light else "#17212B"
        notes_view.setStyleSheet(
            f"QTextBrowser {{ background-color: {body_bg}; color: {body_fg}; "
            f"border: 1px solid {body_bd}; border-radius: 10px; padding: 10px; "
            f"font-family: 'Segoe UI', 'Inter', sans-serif; font-size: 12px; }}"
        )
        notes_view.document().setDefaultStyleSheet(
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
        notes_view.setMarkdown(md_notes)
        layout.addWidget(notes_view, 1)

        # 3. PINNED FOOTER
        ok_btn = QPushButton("Got it" if self._lang == "en" else "Mengerti")
        ok_btn.setObjectName("PrimaryBtn")
        ok_btn.setMinimumHeight(30)
        ok_btn.setCursor(Qt.PointingHandCursor)
        ok_btn.clicked.connect(self.accept)
        layout.addWidget(ok_btn)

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


class _FetchTagsWorker(QThread):
    done = Signal(list)

    def __init__(self, repo: str):
        super().__init__()
        self.repo = repo

    def run(self):
        self.done.emit(fetch_available_versions(self.repo))


def _is_prerelease_tag(tag: str) -> bool:
    low = str(tag or "").strip().lower()
    return any(tok in low for tok in ("-beta", "-alpha", "-rc"))


class VersionSwitchDialog(QDialog):
    def __init__(self, version_info: dict, theme: str = "dark", lang: str = "id", parent=None):
        super().__init__(parent)
        self._lang = "en" if str(lang).lower().startswith("en") else "id"
        self._repo = (version_info or {}).get("repo", "dudungtoa/kangtoa-lokal-server")
        self._drag_offset = None
        self._tags_worker = None
        self._switch_worker = None
        self._is_switching = False
        self._all_tags = []
        self._tags_loaded = False
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(380)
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
        self.close_btn = QPushButton("✕")
        self.close_btn.setObjectName("IconBtn")
        self.close_btn.setFixedSize(26, 26)
        self.close_btn.clicked.connect(self.reject)
        hdr.addWidget(title, 1)
        hdr.addWidget(self.close_btn)
        layout.addLayout(hdr)

        desc = QLabel(
            "Select an available Git tag to switch or roll back if the latest version has an issue."
            if self._lang == "en"
            else "Pilih versi (Git Tag) yang tersedia untuk berpindah atau kembali ke versi stabil."
        )
        desc.setObjectName("SubtitleLabel")
        desc.setWordWrap(True)
        layout.addWidget(desc)

        opt_row = QHBoxLayout()
        opt_row.setSpacing(8)
        self.beta_cb = QCheckBox(
            "Include beta versions" if self._lang == "en" else "Sertakan versi beta"
        )
        self.beta_cb.setChecked(False)
        self.beta_cb.setCursor(Qt.PointingHandCursor)
        self.beta_cb.toggled.connect(self._refresh_combo_items)

        self.refresh_btn = QPushButton("↻ Refresh")
        self.refresh_btn.setObjectName("IconBtn")
        self.refresh_btn.setCursor(Qt.PointingHandCursor)
        self.refresh_btn.setFixedHeight(26)
        self.refresh_btn.clicked.connect(self._reload_tags)

        opt_row.addWidget(self.beta_cb, 1)
        opt_row.addWidget(self.refresh_btn)
        layout.addLayout(opt_row)

        self.combo = QComboBox()
        self.combo.setItemDelegate(QStyledItemDelegate(self.combo))
        self.combo.setCursor(Qt.PointingHandCursor)
        self.combo.addItem("Loading versions..." if self._lang == "en" else "Memuat daftar versi...", "")
        self.combo.setEnabled(False)
        layout.addWidget(self.combo)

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
        self.cancel_btn = QPushButton(tr("btn_cancel", self._lang))
        self.cancel_btn.setObjectName("IconBtn")
        self.cancel_btn.clicked.connect(self.reject)

        self.apply_btn = QPushButton("Switch Version" if self._lang == "en" else "Pindah Versi")
        self.apply_btn.setObjectName("PrimaryBtn")
        self.apply_btn.setEnabled(False)
        self.apply_btn.clicked.connect(self._apply_switch)

        btn_row.addWidget(self.cancel_btn)
        btn_row.addWidget(self.apply_btn, 1)
        layout.addLayout(btn_row)
        root.addWidget(box)

        self._reload_tags(initial=True)

    def _reload_tags(self, initial: bool = False):
        if self._is_switching:
            return
        if self._tags_worker and self._tags_worker.isRunning():
            return
        self.refresh_btn.setEnabled(False)
        self.combo.setEnabled(False)
        self.apply_btn.setEnabled(False)
        self.status_lbl.setText(
            "Refreshing tag list..." if self._lang == "en" else "Memuat ulang daftar tag..."
        )
        self.status_lbl.show()
        if initial:
            self.combo.clear()
            self.combo.addItem("Loading versions..." if self._lang == "en" else "Memuat daftar versi...", "")
        self._tags_worker = _FetchTagsWorker(self._repo)
        self._tags_worker.done.connect(self._on_tags_loaded)
        self._tags_worker.start()

    def _on_tags_loaded(self, tags: list):
        self._all_tags = list(tags or [])
        self._tags_loaded = True
        self.refresh_btn.setEnabled(not self._is_switching)
        if self._all_tags:
            self.status_lbl.setText(
                f"Tag list updated ({len(self._all_tags)} tags)."
                if self._lang == "en"
                else f"Daftar tag diperbarui ({len(self._all_tags)} tag)."
            )
            self.status_lbl.show()
        else:
            self.status_lbl.hide()
        self._refresh_combo_items()

    def _refresh_combo_items(self):
        if not self._tags_loaded:
            return
        self.combo.clear()
        if not self._all_tags:
            self.combo.addItem("No Git tags found" if self._lang == "en" else "Belum ada Git Tag", "")
            self.combo.setEnabled(False)
            self.apply_btn.setEnabled(False)
            return

        include_beta = self.beta_cb.isChecked()
        visible = (
            self._all_tags
            if include_beta
            else [t for t in self._all_tags if not _is_prerelease_tag(t)]
        )
        if not visible:
            self.combo.addItem(
                "No stable versions (check beta versions)"
                if self._lang == "en"
                else "Tidak ada versi stabil (centang versi beta)",
                "",
            )
            self.combo.setEnabled(False)
            self.apply_btn.setEnabled(False)
            return

        for t in visible:
            if t.endswith("-beta-stable"):
                label = t[:-12] + " (beta stabil)"
            elif t.endswith("-stable"):
                label = t[:-7] + " (stabil)"
            else:
                label = t
            self.combo.addItem(label, t)
        self.combo.setEnabled(not self._is_switching)
        self.apply_btn.setEnabled(not self._is_switching)

    def _set_controls_busy(self, busy: bool):
        self._is_switching = busy
        self.apply_btn.setEnabled(not busy)
        self.cancel_btn.setEnabled(not busy)
        self.close_btn.setEnabled(not busy)
        self.refresh_btn.setEnabled(not busy)
        self.combo.setEnabled(not busy)
        self.beta_cb.setEnabled(not busy)

    def _on_switch_progress(self, pct: int, msg: str):
        self.progress_bar.setValue(max(0, min(100, int(pct))))
        self.status_lbl.setText(msg)
        self.status_lbl.show()

    def _on_switch_finished(self, ok: bool, msg: str):
        if ok:
            self.progress_bar.setValue(100)
            done_txt = (
                "Done! Version updated. Restarting KLS..."
                if self._lang == "en"
                else "Selesai! Versi berhasil diperbarui. Memulai ulang KLS..."
            )
            self.status_lbl.setText(done_txt)
            self.status_lbl.show()
            spawn_relaunch_script()
            QTimer.singleShot(1200, QApplication.quit)
        else:
            self.status_lbl.setText(msg)
            self.status_lbl.show()
            self._set_controls_busy(False)
            self._refresh_combo_items()

    def done(self, result: int):
        if self._is_switching and self._switch_worker and self._switch_worker.isRunning():
            return
        if self._tags_worker and self._tags_worker.isRunning():
            self._tags_worker.wait(1500)
        if self._switch_worker and self._switch_worker.isRunning():
            self._switch_worker.wait(1500)
        super().done(result)

    def _apply_switch(self):
        if self._is_switching:
            return
        target = str(self.combo.currentData() or "").strip()
        if not target:
            return
        ans = QMessageBox.question(
            self,
            "Confirm Version Switch" if self._lang == "en" else "Konfirmasi Pindah Versi",
            f"Switch KLS to {target} and restart?" if self._lang == "en" else f"Pindahkan KLS ke {target} dan mulai ulang?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if ans == QMessageBox.Yes:
            self._set_controls_busy(True)
            self.progress_bar.setValue(5)
            self.progress_bar.show()
            self.status_lbl.setText("Menyiapkan perpindahan versi...")
            self.status_lbl.show()
            self._switch_worker = VersionOperationWorker(
                mode="switch",
                target_tag=target,
                repo=self._repo,
            )
            self._switch_worker.progress.connect(self._on_switch_progress)
            self._switch_worker.finished_result.connect(self._on_switch_finished)
            self._switch_worker.start()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
