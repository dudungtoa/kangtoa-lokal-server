import os
import socket
from PySide6.QtCore import QTimer, QUrl, Qt, QThread, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel,
    QMessageBox, QProgressBar, QPushButton, QScrollArea, QSizePolicy,
    QStyledItemDelegate, QVBoxLayout, QWidget
)
from core.i18n import tr
from core.localsend_sync import (
    DEFAULT_SAVE_DIR,
    LOCALSEND_PORT,
    LocalSendService,
    ensure_localsend_firewall,
    get_local_ip as ls_get_local_ip,
)
from core.printer_manager import (
    PrinterClientListener,
    PrinterHostBroadcaster,
    connect_shared_printer,
    control_print_job,
    detect_connected_network_printers,
    detect_physical_printers,
    disable_host_sharing,
    disable_multiple_host_sharing,
    disconnect_shared_printer,
    enable_host_sharing,
    enable_keep_printed_jobs,
    force_reset_spooler_queue,
    get_local_ip,
    get_print_jobs,
    get_spooler_status,
    get_windows_boot_id,
    is_admin,
    is_windows,
    reconcile_setup_status,
    setup_printer_environment,
)
from datetime import datetime
from ui.help_drawer import HelpDialog
from ui.toast import show_toast
from ui.styles import get_theme_qss


def format_bytes(size: int) -> str:
    val = float(max(0, size))
    for unit in ("B", "KB", "MB", "GB"):
        if val < 1024.0 or unit == "GB":
            return f"{val:.0f} {unit}" if unit == "B" else f"{val:.1f} {unit}"
        val /= 1024.0
    return f"{size} B"


def _clear_layout(layout):
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.deleteLater()


def _badge_style(color: str, theme: str) -> str:
    bg = "#F8FAFC" if theme == "light" else "#0E1621"
    return (
        f"background-color: {bg}; color: {color}; border: 1px solid {color}; "
        "border-radius: 6px; padding: 1px 6px; font-size: 10px; font-weight: 700; "
        "max-height: 20px; min-height: 20px;"
    )


def _progress_style(theme: str, chunk_color: str = "#2AABEE") -> str:
    track = "#E2E8F0" if theme == "light" else "#0E1621"
    border = "#CBD5E1" if theme == "light" else "#243447"
    text = "#0F172A" if theme == "light" else "#F1F5F9"
    return (
        f"QProgressBar {{ background-color: {track}; border: 1px solid {border}; "
        f"border-radius: 7px; height: 16px; text-align: center; font-size: 10px; "
        f"font-weight: 700; color: {text}; }}"
        f"QProgressBar::chunk {{ background-color: {chunk_color}; border-radius: 6px; }}"
    )


def _progress_color(state: str) -> str:
    if state == "ok":
        return "#16A34A"
    if state == "error":
        return "#DC2626"
    return "#2AABEE"


def _setup_help_btn_style(theme: str) -> str:
    if theme == "light":
        bg, fg = "#E0F2FE", "#0284C7"
    else:
        bg, fg = "#243447", "#2AABEE"
    return (
        f"QPushButton {{ background-color: {bg}; color: {fg}; border: none; "
        "border-radius: 17px; font-size: 13px; font-weight: 700; padding: 0px; }"
        "QPushButton:hover { background-color: #2AABEE; color: #FFFFFF; }"
    )


_ID_MONTHS = {
    1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr", 5: "Mei", 6: "Jun",
    7: "Jul", 8: "Agu", 9: "Sep", 10: "Okt", 11: "Nov", 12: "Des",
}


def _format_setup_time(dt=None) -> str:
    now = dt or datetime.now()
    return f"{now.day:02d} {_ID_MONTHS.get(now.month, now.strftime('%b'))} {now.year} {now.hour:02d}:{now.minute:02d}"


def _is_retained_job(job: dict) -> bool:
    """Mengembalikan True jika job sudah selesai dicetak dan hanya tersimpan di cache Spooler (Printed/Retained)."""
    st = str((job or {}).get("status") or "").strip().lower()
    if any(k in st for k in ("printed", "retained", "complete")):
        if any(k in st for k in ("printing", "spooling", "restarted")):
            return False
        return True
    if st.isdigit():
        bits = int(st)
        is_done = bool(bits & (128 | 4096 | 8192))
        is_active = bool(bits & (8 | 16 | 2048))
        return is_done and not is_active
    return False



class DetectPrintersWorker(QThread):
    done = Signal(list, list)

    def run(self):
        physical = detect_physical_printers()
        connected = detect_connected_network_printers()
        self.done.emit(physical, connected)


class NetPrintersWorker(QThread):
    done = Signal(list)

    def run(self):
        self.done.emit(detect_connected_network_printers())


class KeepPrintedJobsWorker(QThread):
    done = Signal(dict)

    def __init__(self, printer_names: list):
        super().__init__()
        self.printer_names = list(printer_names)

    def run(self):
        self.done.emit(enable_keep_printed_jobs(self.printer_names))


class BatchJobControlWorker(QThread):
    log_emitted = Signal(str)
    done = Signal()

    def __init__(self, tasks: list):
        super().__init__()
        self.tasks = list(tasks)

    def run(self):
        for printer_name, job_id, action, custom_log in self.tasks:
            ok, msg = control_print_job(printer_name, int(job_id), action)
            if ok and custom_log:
                self.log_emitted.emit(custom_log)
            elif not ok:
                self.log_emitted.emit(msg)
        self.done.emit()


class SharePrinterWorker(QThread):
    progress = Signal(int, str, str)
    done = Signal(dict)

    def __init__(self, printer_name: str, share_name: str):
        super().__init__()
        self.printer_name = printer_name
        self.share_name = share_name

    def run(self):
        res = enable_host_sharing(
            self.printer_name,
            self.share_name,
            progress_cb=lambda pct, stage, line: self.progress.emit(pct, stage, line),
        )
        self.done.emit(res)


class DisableShareWorker(QThread):
    progress = Signal(int, str, str)
    done = Signal(dict)

    def __init__(self, printer_name: str):
        super().__init__()
        self.printer_name = printer_name

    def run(self):
        res = disable_host_sharing(
            self.printer_name,
            progress_cb=lambda pct, stage, line: self.progress.emit(pct, stage, line),
        )
        self.done.emit(res)


class HostSetupWorker(QThread):
    progress = Signal(int, str, str)
    done = Signal(dict)

    def __init__(self, mode: str = "hybrid"):
        super().__init__()
        self.mode = mode

    def run(self):
        res = setup_printer_environment(
            mode=self.mode,
            emit=lambda pct, stage, line: self.progress.emit(pct, stage, line),
        )
        self.done.emit(res)


class SpoolerRecoveryWorker(QThread):
    progress = Signal(int, str, str)
    done = Signal(dict)

    def run(self):
        res = force_reset_spooler_queue(
            emit=lambda pct, stage, line: self.progress.emit(pct, stage, line),
        )
        self.done.emit(res)


class SetupStatusCheckWorker(QThread):
    done = Signal(str, str)

    def run(self):
        boot_id = get_windows_boot_id()
        spooler_st = get_spooler_status()
        self.done.emit(boot_id, spooler_st)


class UnshareBatchWorker(QThread):
    done = Signal(dict)

    def __init__(self, printer_names: list):
        super().__init__()
        self.printer_names = list(printer_names)

    def run(self):
        self.done.emit(disable_multiple_host_sharing(self.printer_names))


class ConnectPrinterWorker(QThread):
    progress = Signal(int, str, str)
    done = Signal(dict)

    def __init__(self, host_ip: str, share_name: str, host_name: str = "", printer_name: str = "", driver_name: str = ""):
        super().__init__()
        self.host_ip = host_ip
        self.share_name = share_name
        self.host_name = host_name
        self.printer_name = printer_name
        self.driver_name = driver_name

    def run(self):
        res = connect_shared_printer(
            self.host_ip,
            self.share_name,
            progress_cb=lambda pct, stage, line: self.progress.emit(pct, stage, line),
            host_name=self.host_name,
            printer_name=self.printer_name,
            driver_name=self.driver_name,
        )
        self.done.emit(res)




class DisconnectPrinterWorker(QThread):
    done = Signal(dict)

    def __init__(self, target_name: str):
        super().__init__()
        self.target_name = target_name

    def run(self):
        self.done.emit(disconnect_shared_printer(self.target_name))

class QueuePollWorker(QThread):
    done = Signal(dict)

    def __init__(self, printer_names: list):
        super().__init__()
        self.printer_names = list(printer_names)

    def run(self):
        queues = {}
        for name in self.printer_names:
            queues[name] = get_print_jobs(name)
        self.done.emit(queues)


class JobControlWorker(QThread):
    done = Signal(bool, str)

    def __init__(self, printer_name: str, job_id: int, action: str):
        super().__init__()
        self.printer_name = printer_name
        self.job_id = job_id
        self.action = action

    def run(self):
        ok, msg = control_print_job(self.printer_name, self.job_id, self.action)
        self.done.emit(ok, msg)


class FirewallWorker(QThread):
    done = Signal(bool, str)

    def run(self):
        ok, msg = ensure_localsend_firewall(LOCALSEND_PORT)
        self.done.emit(ok, msg)


class IncomingTransferDialog(QDialog):
    def __init__(self, request_info: dict, theme: str = "dark", parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(365)
        self.setStyleSheet(get_theme_qss(theme))

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        box = QFrame()
        box.setObjectName("MainContainer")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)

        title = QLabel("File Masuk (LocalSend)")
        title.setObjectName("TitleLabel")
        layout.addWidget(title)

        sender = request_info.get("sender_alias", "Perangkat")
        sender_ip = request_info.get("sender_ip", "-")
        count = request_info.get("file_count", 0)
        total = format_bytes(int(request_info.get("total_size", 0) or 0))
        info = QLabel(f"Dari: {sender} ({sender_ip})\nJumlah: {count} file ({total})")
        info.setObjectName("InfoText")
        info.setWordWrap(True)
        layout.addWidget(info)

        files = request_info.get("files") or []
        preview = "\n".join(f"• {name}" for name in files[:5])
        if len(files) > 5:
            preview += f"\n• ... dan {len(files) - 5} file lainnya"
        if preview:
            list_lbl = QLabel(preview)
            list_lbl.setObjectName("BodyText")
            list_lbl.setWordWrap(True)
            layout.addWidget(list_lbl)

        btn_row = QHBoxLayout()
        reject_btn = QPushButton("Tolak")
        reject_btn.setObjectName("IconBtn")
        reject_btn.clicked.connect(self.reject)

        accept_btn = QPushButton("Terima File")
        accept_btn.setObjectName("PrimaryBtn")
        accept_btn.clicked.connect(self.accept)

        btn_row.addWidget(reject_btn)
        btn_row.addWidget(accept_btn, 1)
        layout.addLayout(btn_row)
        root.addWidget(box)

        self._timeout_timer = QTimer(self)
        self._timeout_timer.setSingleShot(True)
        self._timeout_timer.timeout.connect(self.reject)
        self._timeout_timer.start(58000)


class PrinterPage(QWidget):
    log_emitted = Signal(str)
    status_changed = Signal(bool, str)
    relaunch_admin_requested = Signal()
    shared_printers_changed = Signal(list)
    setup_mode_changed = Signal(str)
    setup_status_changed = Signal(dict)

    def __init__(
        self,
        branch_name: str = "KANTOR-UTAMA",
        device_name: str = "",
        theme: str = "dark",
        lang: str = "id",
        auto_unshare_on_exit: bool = True,
        prev_shared_printers: list = None,
        check_leftover_shares: bool = True,
        printer_setup_mode: str = "auto",
        last_setup_mode: str = "",
        last_setup_status: str = "",
        last_setup_time: str = "",
        last_setup_boot_id: str = "",
        parent=None,
    ):
        super().__init__(parent)
        self._theme = theme
        self._lang = lang
        self._branch_name = (branch_name or "KANTOR-UTAMA").strip()
        self._device_name = (device_name or socket.gethostname()).strip()
        self._auto_unshare_on_exit = bool(auto_unshare_on_exit)
        self._saved_setup_mode = str(printer_setup_mode or "auto").strip().lower()
        if self._saved_setup_mode not in ("auto", "host", "client", "hybrid"):
            self._saved_setup_mode = "auto"
        self._last_setup_mode = str(last_setup_mode or "").strip().lower()
        self._last_setup_status = str(last_setup_status or "").strip().lower()
        self._last_setup_time = str(last_setup_time or "").strip()
        self._last_setup_boot_id = str(last_setup_boot_id or "").strip()
        self._auto_mode_applied = False
        self._setup_status_worker = None
        self._pending_leftover_shares = list(prev_shared_printers or []) if check_leftover_shares else []
        self._last_reported_shared = None
        self._local_printers = []
        self._remote_hosts = []
        self._connected_net_printers = []
        self._compact_mode = False
        self._disconnect_worker = None
        self._net_printers_worker = None
        self._batch_job_worker = None
        self._keep_jobs_worker = None
        self._unshare_batch_worker = None
        self._keep_jobs_attempted = set()
        self._seen_job_ids = set()
        self._spooler_job_keys = set()
        self._initial_queue_polled = False
        self._max_retained_per_printer = 30
        self._recent_jobs = []
        self._history_page = 1
        self._history_page_size = 5
        self._history_selected = set()
        self._history_expanded = set()
        self._local_queues = {}
        self._broadcaster = None
        self._listener = None
        self._detect_worker = None
        self._share_worker = None
        self._disable_worker = None
        self._host_setup_worker = None
        self._spooler_recovery_worker = None
        self._connect_worker = None
        self._queue_worker = None
        self._job_worker = None
        self._busy = False
        self._busy_target = None
        self._progress_state = "idle"
        self._build_ui()

        self._queue_timer = QTimer(self)
        self._queue_timer.timeout.connect(self._poll_queues)
        self._queue_timer.start(4000)

    def _identity_text(self) -> str:
        return f"Nama: {self._device_name} • Cabang: {self._branch_name} • IP: {get_local_ip()}"

    def update_identity(self, device_name: str, branch_name: str):
        self._device_name = (device_name or socket.gethostname()).strip()
        self._branch_name = (branch_name or "KANTOR-UTAMA").strip()
        self.ip_lbl.setText(self._identity_text())
        if self._broadcaster and self._broadcaster.isRunning():
            self._broadcaster.update_identity(self._device_name, self._branch_name)

    def set_auto_unshare(self, enabled: bool):
        self._auto_unshare_on_exit = bool(enabled)

    def get_active_shared_printers(self) -> list:
        return [p["name"] for p in self._local_printers if p.get("shared") and p.get("name")]

    def apply_language(self, lang: str):
        self._lang = lang
        self.section_lbl.setText(tr("printer_section", lang))
        self.host_title_lbl.setText(tr("printer_host_list", lang))
        self.client_title_lbl.setText(tr("printer_client_list", lang))
        self.queue_title_lbl.setText(tr("printer_queue_title", lang))
        self.scan_btn.setText(tr("printer_scan", lang))
        self.guide_client_btn.setText(tr("printer_guide_client", lang))
        if not (self._busy and self._busy_target == ("host_setup", "all")):
            self.host_setup_btn.setText(tr("printer_host_setup", lang))
        self.host_setup_btn.setToolTip(tr("printer_host_setup_tip", lang))
        self.host_setup_help_btn.setToolTip(tr("printer_host_setup_help_tip", lang))
        if hasattr(self, "setup_mode_combo"):
            self.setup_mode_combo.setItemText(0, tr("printer_mode_host", lang))
            self.setup_mode_combo.setItemText(1, tr("printer_mode_client", lang))
            self.setup_mode_combo.setItemText(2, tr("printer_mode_hybrid", lang))
            self.setup_mode_combo.setToolTip(tr("printer_mode_combo_tip", lang))
        self._refresh_setup_status_ui()
        self._render_host_cards()
        self._render_client_cards()
        self._render_queue_cards()
        self._render_recent_jobs()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        top = QHBoxLayout()
        self.section_lbl = QLabel(tr("printer_section", self._lang))
        self.section_lbl.setObjectName("SectionTitle")
        help_btn = QPushButton("?")
        help_btn.setObjectName("HelpBtn")
        help_btn.clicked.connect(
            lambda: HelpDialog("printer", self._theme, self, lang=self._lang).exec()
        )
        top.addWidget(self.section_lbl)
        top.addStretch()
        top.addWidget(help_btn)
        layout.addLayout(top)

        status_card = QFrame()
        status_card.setObjectName("Card")
        s_lay = QVBoxLayout(status_card)
        s_lay.setContentsMargins(12, 10, 12, 10)
        s_lay.setSpacing(6)

        row_top = QHBoxLayout()
        self.role_lbl = QLabel("Memindai printer fisik...")
        self.role_lbl.setObjectName("CardTitle")
        self.admin_badge = QLabel("ADMIN" if is_admin() else "NON-ADMIN")
        self.admin_badge.setStyleSheet(
            _badge_style("#16A34A" if is_admin() else "#D97706", self._theme)
        )
        row_top.addWidget(self.role_lbl, 1)
        row_top.addWidget(self.admin_badge)
        s_lay.addLayout(row_top)

        self.ip_lbl = QLabel(self._identity_text())
        self.ip_lbl.setObjectName("SubtitleLabel")
        self.ip_lbl.setWordWrap(True)
        s_lay.addWidget(self.ip_lbl)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        self.scan_btn = QPushButton(tr("printer_scan", self._lang))
        self.scan_btn.setObjectName("IconBtn")
        self.scan_btn.setMinimumHeight(28)
        self.scan_btn.setCursor(Qt.PointingHandCursor)
        self.scan_btn.clicked.connect(self.refresh_printers)
        btn_row.addWidget(self.scan_btn)

        self.guide_client_btn = QPushButton(tr("printer_guide_client", self._lang))
        self.guide_client_btn.setObjectName("IconBtn")
        self.guide_client_btn.setMinimumHeight(28)
        self.guide_client_btn.setCursor(Qt.PointingHandCursor)
        self.guide_client_btn.setToolTip(
            "Panduan cetak Client (termasuk solusi jika Windows meminta User name & Password / Guest)"
        )
        self.guide_client_btn.clicked.connect(
            lambda: HelpDialog("printer_client", self._theme, self, lang=self._lang).exec()
        )
        btn_row.addWidget(self.guide_client_btn)

        self.compact_btn = QPushButton("Mode Ringkas")
        self.compact_btn.setObjectName("IconBtn")
        self.compact_btn.setMinimumHeight(28)
        self.compact_btn.setCursor(Qt.PointingHandCursor)
        self.compact_btn.setCheckable(True)
        self.compact_btn.clicked.connect(self._toggle_compact_mode)
        btn_row.addWidget(self.compact_btn)

        if is_windows() and not is_admin():
            self.admin_btn = QPushButton("Admin")
            self.admin_btn.setObjectName("IconBtn")
            self.admin_btn.setMinimumHeight(28)
            self.admin_btn.setCursor(Qt.PointingHandCursor)
            self.admin_btn.setToolTip("Jalankan sebagai Administrator")
            self.admin_btn.clicked.connect(self.relaunch_admin_requested.emit)
            btn_row.addWidget(self.admin_btn)
        else:
            btn_row.addStretch()
        s_lay.addLayout(btn_row)

        # Baris aksi pinned: Dropdown 3 Mode (Host / Client / Hybrid) + Terapkan Setup + ikon panduan (?)
        setup_row = QHBoxLayout()
        setup_row.setSpacing(6)
        setup_row.setAlignment(Qt.AlignVCenter)
        self.setup_mode_combo = QComboBox()
        self.setup_mode_combo.setItemDelegate(QStyledItemDelegate(self.setup_mode_combo))
        self.setup_mode_combo.setFixedHeight(34)
        self.setup_mode_combo.setMinimumWidth(140)
        self.setup_mode_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setup_mode_combo.setCursor(Qt.PointingHandCursor)
        self.setup_mode_combo.addItem(tr("printer_mode_host", self._lang), "host")
        self.setup_mode_combo.addItem(tr("printer_mode_client", self._lang), "client")
        self.setup_mode_combo.addItem(tr("printer_mode_hybrid", self._lang), "hybrid")
        self.setup_mode_combo.setToolTip(tr("printer_mode_combo_tip", self._lang))
        initial_mode = self._saved_setup_mode if self._saved_setup_mode in ("host", "client", "hybrid") else "hybrid"
        self._select_setup_mode(initial_mode)
        self.setup_mode_combo.activated.connect(self._on_setup_mode_user_selected)
        setup_row.addWidget(self.setup_mode_combo, 1)

        self.host_setup_btn = QPushButton(tr("printer_host_setup", self._lang))
        self.host_setup_btn.setObjectName("PrimaryBtn")
        self.host_setup_btn.setFixedHeight(34)
        self.host_setup_btn.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.host_setup_btn.setStyleSheet("QPushButton#PrimaryBtn { padding: 0px 14px; font-size: 12px; }")
        self.host_setup_btn.setCursor(Qt.PointingHandCursor)
        self.host_setup_btn.setToolTip(tr("printer_host_setup_tip", self._lang))
        self.host_setup_btn.clicked.connect(self._run_host_setup)
        setup_row.addWidget(self.host_setup_btn, 0)

        self.host_setup_help_btn = QPushButton("?")
        self.host_setup_help_btn.setFixedSize(34, 34)
        self.host_setup_help_btn.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.host_setup_help_btn.setStyleSheet(_setup_help_btn_style(self._theme))
        self.host_setup_help_btn.setCursor(Qt.PointingHandCursor)
        self.host_setup_help_btn.setToolTip(tr("printer_host_setup_help_tip", self._lang))
        self.host_setup_help_btn.clicked.connect(
            lambda: HelpDialog("host_setup", self._theme, self, lang=self._lang).exec()
        )
        setup_row.addWidget(self.host_setup_help_btn, 0)
        s_lay.addLayout(setup_row)

        # Baris indikator status setup (Belum Dikonfigurasi / Menunggu Restart PC / Aktif)
        setup_st_row = QHBoxLayout()
        setup_st_row.setSpacing(8)
        setup_st_row.setAlignment(Qt.AlignVCenter)
        self.setup_status_badge = QLabel("Belum Dikonfigurasi")
        self.setup_status_badge.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.setup_status_detail = QLabel("")
        self.setup_status_detail.setObjectName("SubtitleLabel")
        self.setup_status_detail.setWordWrap(True)
        setup_st_row.addWidget(self.setup_status_badge, 0)
        setup_st_row.addWidget(self.setup_status_detail, 1)
        s_lay.addLayout(setup_st_row)
        self._refresh_setup_status_ui()

        self.action_status = QLabel("Siap mengelola printer fisik dan antrian cetak.")
        self.action_status.setObjectName("InfoText")
        self.action_status.setWordWrap(True)
        s_lay.addWidget(self.action_status)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setFormat("%p%")
        self.progress_bar.setStyleSheet(_progress_style(self._theme))
        self.progress_bar.hide()
        s_lay.addWidget(self.progress_bar)

        layout.addWidget(status_card)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.viewport().setObjectName("ScrollViewport")
        scroll.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
            "QWidget#ScrollViewport { background: transparent; }"
        )

        body = QWidget()
        body.setObjectName("ScrollBody")
        body.setStyleSheet("QWidget#ScrollBody { background: transparent; }")
        b_lay = QVBoxLayout(body)
        b_lay.setContentsMargins(0, 0, 4, 0)
        b_lay.setSpacing(8)

        self.host_title_lbl = QLabel(tr("printer_host_list", self._lang))
        self.host_title_lbl.setObjectName("SectionTitle")
        b_lay.addWidget(self.host_title_lbl)

        self.host_list_layout = QVBoxLayout()
        self.host_list_layout.setSpacing(6)
        b_lay.addLayout(self.host_list_layout)

        self.queue_title_lbl = QLabel(tr("printer_queue_title", self._lang))
        self.queue_title_lbl.setObjectName("SectionTitle")
        b_lay.addWidget(self.queue_title_lbl)

        self.queue_list_layout = QVBoxLayout()
        self.queue_list_layout.setSpacing(6)
        b_lay.addLayout(self.queue_list_layout)

        self.recent_title_lbl = QLabel("RIWAYAT CETAK (5 PER HALAMAN)")
        self.recent_title_lbl.setObjectName("SectionLabel")
        b_lay.addWidget(self.recent_title_lbl)

        self.recent_jobs_box = QVBoxLayout()
        self.recent_jobs_box.setSpacing(6)
        b_lay.addLayout(self.recent_jobs_box)
        self._render_recent_jobs()

        self.client_title_lbl = QLabel(tr("printer_client_list", self._lang))
        self.client_title_lbl.setObjectName("SectionTitle")
        b_lay.addWidget(self.client_title_lbl)

        self.client_list_layout = QVBoxLayout()
        self.client_list_layout.setSpacing(6)
        b_lay.addLayout(self.client_list_layout)

        b_lay.addStretch()
        scroll.setWidget(body)
        layout.addWidget(scroll, 1)

    def apply_theme(self, theme: str):
        self._theme = theme
        self.admin_badge.setStyleSheet(
            _badge_style("#16A34A" if is_admin() else "#D97706", self._theme)
        )
        self.progress_bar.setStyleSheet(
            _progress_style(self._theme, _progress_color(self._progress_state))
        )
        if hasattr(self, "host_setup_help_btn"):
            self.host_setup_help_btn.setStyleSheet(_setup_help_btn_style(self._theme))
        self._refresh_setup_status_ui()
        self._render_host_cards()
        self._render_queue_cards()
        self._render_recent_jobs()
        self._render_client_cards()

    def start_services(self):
        if self._listener is None or not self._listener.isRunning():
            self._listener = PrinterClientListener()
            self._listener.hosts_updated.connect(self._on_hosts_updated)
            self._listener.start()
        self._reconcile_setup_status_async()
        self.refresh_printers()

    def _reconcile_setup_status_async(self):
        if self._last_setup_status != "pending_restart" or not is_windows():
            return
        if self._setup_status_worker and self._setup_status_worker.isRunning():
            return
        self._setup_status_worker = SetupStatusCheckWorker()
        self._setup_status_worker.done.connect(self._on_setup_status_checked)
        self._setup_status_worker.start()

    def _on_setup_status_checked(self, current_boot_id: str, spooler_status: str):
        new_status, changed = reconcile_setup_status(
            self._last_setup_status,
            self._last_setup_boot_id,
            current_boot_id,
            spooler_status,
        )
        if changed:
            self._last_setup_status = new_status
            self._last_setup_boot_id = current_boot_id
            self._emit_setup_status_config()
            self._refresh_setup_status_ui()
            mode_short = {"host": "Host", "client": "Client", "hybrid": "Hybrid"}.get(self._last_setup_mode, "Printer")
            msg = f"Restart PC terdeteksi & Print Spooler aktif: Setup Mode {mode_short} otomatis berstatus Aktif."
            self.action_status.setText(msg)
            self.log_emitted.emit(msg)

    def _emit_setup_status_config(self):
        self.setup_status_changed.emit({
            "last_setup_mode": self._last_setup_mode,
            "last_setup_status": self._last_setup_status,
            "last_setup_time": self._last_setup_time,
            "last_setup_boot_id": self._last_setup_boot_id,
        })

    def _refresh_setup_status_ui(self):
        if not hasattr(self, "setup_status_badge") or not hasattr(self, "host_setup_btn"):
            return
        mode_short_map = {"host": "Host", "client": "Client", "hybrid": "Hybrid"}
        saved_short = mode_short_map.get(self._last_setup_mode, "")
        selected_mode = str(self.setup_mode_combo.currentData() or "hybrid") if hasattr(self, "setup_mode_combo") else "hybrid"
        is_light = self._theme == "light"
        same_mode = bool(saved_short) and (selected_mode == self._last_setup_mode)

        if self._last_setup_status == "active" and saved_short:
            badge_color = "#16A34A" if is_light else "#22C55E"
            self.setup_status_badge.setText(f"✓ Setup {saved_short} Aktif")
            self.setup_status_badge.setStyleSheet(_badge_style(badge_color, self._theme))
            t_txt = self._last_setup_time or "-"
            self.setup_status_detail.setText(f"Terakhir diterapkan: {t_txt} • Layanan cetak normal")
            use_secondary = same_mode
        elif self._last_setup_status == "pending_restart" and saved_short:
            badge_color = "#D97706" if is_light else "#F59E0B"
            self.setup_status_badge.setText("Menunggu Restart PC")
            self.setup_status_badge.setStyleSheet(_badge_style(badge_color, self._theme))
            self.setup_status_detail.setText(
                f"Pengaturan Mode {saved_short} sudah tersimpan. Silakan restart PC satu kali agar aktif."
            )
            use_secondary = same_mode
        else:
            self.setup_status_badge.setText("Belum Dikonfigurasi")
            self.setup_status_badge.setStyleSheet(_badge_style("#64748B", self._theme))
            self.setup_status_detail.setText("Pilih mode di atas lalu klik Terapkan Setup.")
            use_secondary = False

        # Atur gaya tombol: sekunder 'Terapkan Ulang' bila mode sama & sudah dikonfigurasi; biru terang 'Terapkan Setup' bila belum atau ganti mode
        is_setup_busy = self._busy and self._busy_target in (("host_setup", "all"), ("spooler_recovery", "all"))
        if use_secondary:
            self.host_setup_btn.setObjectName("IconBtn")
            self.host_setup_btn.setStyleSheet("QPushButton#IconBtn { padding: 0px 14px; font-size: 12px; }")
            if not is_setup_busy:
                self.host_setup_btn.setText("Re-apply" if self._lang == "en" else "Terapkan Ulang")
        else:
            self.host_setup_btn.setObjectName("PrimaryBtn")
            self.host_setup_btn.setStyleSheet("QPushButton#PrimaryBtn { padding: 0px 14px; font-size: 12px; }")
            if not is_setup_busy:
                self.host_setup_btn.setText(tr("printer_host_setup", self._lang))
        self.host_setup_btn.style().unpolish(self.host_setup_btn)
        self.host_setup_btn.style().polish(self.host_setup_btn)

    def stop_services(self):
        self._queue_timer.stop()
        if self._broadcaster and self._broadcaster.isRunning():
            self._broadcaster.stop()
        if self._listener and self._listener.isRunning():
            self._listener.stop()
        for w in (
            self._detect_worker,
            self._share_worker,
            self._disable_worker,
            self._host_setup_worker,
            self._spooler_recovery_worker,
            self._setup_status_worker,
            self._unshare_batch_worker,
            self._connect_worker,
            self._disconnect_worker,
            self._net_printers_worker,
            self._queue_worker,
            self._job_worker,
            self._batch_job_worker,
            self._keep_jobs_worker,
        ):
            if w and w.isRunning():
                w.wait(1500)

    def refresh_printers(self):
        if self._busy or (self._detect_worker and self._detect_worker.isRunning()):
            return
        self.scan_btn.setEnabled(False)
        self.scan_btn.setText("Memindai...")
        self.ip_lbl.setText(self._identity_text())
        self._detect_worker = DetectPrintersWorker()
        self._detect_worker.done.connect(self._on_printers_detected)
        self._detect_worker.start()

    def _toggle_compact_mode(self):
        self._compact_mode = self.compact_btn.isChecked()
        self.compact_btn.setText("Mode Normal" if self._compact_mode else "Mode Ringkas")
        self._render_host_cards()
        self._render_client_cards()

    def _find_connected_match(self, host_ip: str, share_name: str, printer_name: str, host_name: str = "") -> str:
        unc_ip = f"\\\\{host_ip}\\{share_name}".lower()
        unc_host = f"\\\\{host_name}\\{share_name}".lower() if host_name else ""
        name_low = (printer_name or "").lower()
        host_low = (host_name or "").lower()
        for item in self._connected_net_printers:
            cname = str(item.get("name") or "")
            clow = cname.lower()
            plow = str(item.get("port") or "").lower()
            if (
                unc_ip in clow
                or unc_ip in plow
                or (unc_host and (unc_host in clow or unc_host in plow))
                or (host_ip in clow and name_low and name_low in clow)
                or (host_low and host_low in clow and name_low and name_low in clow)
            ):
                return cname
        return ""

    def _select_setup_mode(self, mode: str):
        idx = self.setup_mode_combo.findData(mode)
        if idx >= 0:
            self.setup_mode_combo.setCurrentIndex(idx)
        self._refresh_setup_status_ui()

    def _on_setup_mode_user_selected(self, _index: int):
        mode = str(self.setup_mode_combo.currentData() or "hybrid")
        self._saved_setup_mode = mode
        self._auto_mode_applied = True
        self.setup_mode_changed.emit(mode)
        self._refresh_setup_status_ui()

    def _disconnect_host(self, matched_name: str):
        self._busy = True
        self._busy_target = ("disconnect", matched_name)
        self.host_setup_btn.setEnabled(False)
        self.setup_mode_combo.setEnabled(False)
        self.action_status.setText(f"Memutus koneksi dari {matched_name}...")
        self._render_client_cards()
        self._disconnect_worker = DisconnectPrinterWorker(matched_name)
        self._disconnect_worker.done.connect(self._on_disconnect_done)
        self._disconnect_worker.start()

    def _refresh_connected_net_printers_async(self):
        if self._net_printers_worker and self._net_printers_worker.isRunning():
            return
        self._net_printers_worker = NetPrintersWorker()
        self._net_printers_worker.done.connect(self._on_connected_net_printers_ready)
        self._net_printers_worker.start()

    def _on_connected_net_printers_ready(self, connected: list):
        self._connected_net_printers = connected or []
        self._render_client_cards()

    def _on_disconnect_done(self, result: dict):
        if result.get("ok"):
            show_toast("Koneksi Diputuskan", result.get("msg") or "Koneksi diputus.", accent="#F59E0B", theme=self._theme)
        self._busy = False
        self._busy_target = None
        self.host_setup_btn.setEnabled(True)
        self.setup_mode_combo.setEnabled(True)
        msg = result.get("msg") or "Proses putus koneksi selesai."
        self.action_status.setText(msg)
        self.log_emitted.emit(msg)
        self._render_client_cards()
        self._refresh_connected_net_printers_async()

    def _on_printers_detected(self, printers: list, connected_net: list = None):
        self._local_printers = printers
        self._connected_net_printers = connected_net if connected_net is not None else self._connected_net_printers
        self.scan_btn.setEnabled(not self._busy)
        self.scan_btn.setText(tr("printer_scan", self._lang))

        shared = [p for p in printers if p.get("shared")]
        if printers:
            self.role_lbl.setText(f"Mode Host • {len(printers)} printer fisik")
        else:
            self.role_lbl.setText("Mode Client • Tidak ada printer USB/fisik")

        # Auto-recommend mode saat pertama kali dibuka ('auto'): 0 printer -> Client, >=1 printer -> Hybrid
        if self._saved_setup_mode == "auto" and not self._auto_mode_applied:
            self._auto_mode_applied = True
            recommended = "hybrid" if len(printers) >= 1 else "client"
            self._select_setup_mode(recommended)

        if shared:
            if self._broadcaster and self._broadcaster.isRunning():
                self._broadcaster.update_printers(shared)
                self._broadcaster.update_identity(self._device_name, self._branch_name)
                self._broadcaster.update_queues(self._local_queues)
            else:
                self._broadcaster = PrinterHostBroadcaster(
                    shared,
                    branch_name=self._branch_name,
                    device_name=self._device_name,
                )
                self._broadcaster.status_changed.connect(self.log_emitted.emit)
                self._broadcaster.start()
        elif self._broadcaster and self._broadcaster.isRunning():
            self._broadcaster.update_printers([])

        self._render_host_cards()
        self._render_client_cards()
        self._poll_queues()
        self._emit_pill_status()
        self._ensure_keep_printed_jobs()

        shared_names = [p["name"] for p in shared if p.get("name")]
        if self._pending_leftover_shares:
            prev_set = set(self._pending_leftover_shares)
            self._pending_leftover_shares = []
            leftover = [n for n in shared_names if n in prev_set]
            if self._auto_unshare_on_exit and leftover:
                QTimer.singleShot(250, lambda items=leftover: self._prompt_leftover_shares(items))
            elif shared_names != self._last_reported_shared:
                self._last_reported_shared = list(shared_names)
                self.shared_printers_changed.emit(list(shared_names))
        elif shared_names != self._last_reported_shared:
            self._last_reported_shared = list(shared_names)
            self.shared_printers_changed.emit(list(shared_names))

    def _prompt_leftover_shares(self, leftover_names: list):
        if not leftover_names or not self._auto_unshare_on_exit:
            return
        names_bullet = "\n".join(f"• {n}" for n in leftover_names)
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle(tr("leftover_share_title", self._lang))
        box.setText(tr("leftover_share_body", self._lang).format(printers=names_bullet))
        box.setStyleSheet(get_theme_qss(self._theme))
        btn_clean = box.addButton(tr("leftover_share_clean", self._lang), QMessageBox.AcceptRole)
        btn_keep = box.addButton(tr("leftover_share_keep", self._lang), QMessageBox.RejectRole)
        btn_clean.setCursor(Qt.PointingHandCursor)
        btn_keep.setCursor(Qt.PointingHandCursor)
        box.setDefaultButton(btn_clean)
        box.exec()
        if box.clickedButton() == btn_clean:
            if not is_admin() and is_windows():
                self.log_emitted.emit("Butuh akses Administrator untuk mematikan sisa sharing printer dari sesi sebelumnya.")
                self.relaunch_admin_requested.emit()
                return
            self._busy = True
            self._busy_target = ("unshare_batch", "leftover")
            self.scan_btn.setEnabled(False)
            self.host_setup_btn.setEnabled(False)
            self.action_status.setText(f"Mematikan sisa sharing pada {len(leftover_names)} printer...")
            self._render_host_cards()
            self._unshare_batch_worker = UnshareBatchWorker(leftover_names)
            self._unshare_batch_worker.done.connect(self._on_leftover_unshare_done)
            self._unshare_batch_worker.start()
        else:
            current_shared = self.get_active_shared_printers()
            self._last_reported_shared = list(current_shared)
            self.shared_printers_changed.emit(list(current_shared))
            self.log_emitted.emit("Pengguna memilih membiarkan sisa sharing printer tetap aktif.")

    def _on_leftover_unshare_done(self, result: dict):
        self._busy = False
        self._busy_target = None
        self.scan_btn.setEnabled(True)
        self.host_setup_btn.setEnabled(True)
        ok_list = list(result.get("ok") or [])
        fail_list = list(result.get("failed") or [])
        if ok_list:
            msg = f"Sisa sharing dari sesi sebelumnya berhasil dimatikan ({', '.join(ok_list)})."
            self.action_status.setText(msg)
            self.log_emitted.emit(msg)
            show_toast("Sisa Sharing Dibersihkan", msg, accent="#16A34A", theme=self._theme)
        if fail_list:
            detail = "; ".join(f"{n} ({e})" for n, e in fail_list)
            msg = f"Sebagian sisa sharing gagal dimatikan: {detail}"
            self.action_status.setText(msg)
            self.log_emitted.emit(msg)
            show_toast("Pembersihan Sharing Sebagian Gagal", msg, accent="#F59E0B", theme=self._theme)
        self.refresh_printers()

    def _ensure_keep_printed_jobs(self):
        """Otomatis aktifkan KeepPrintedJobs pada printer shared yang belum aktif (senyap, sekali per printer per sesi)."""
        if not is_windows() or not is_admin():
            return
        if self._keep_jobs_worker and self._keep_jobs_worker.isRunning():
            return
        targets = [
            p["name"]
            for p in self._local_printers
            if p.get("shared") and not p.get("keep_printed") and p["name"] not in self._keep_jobs_attempted
        ]
        if not targets:
            return
        self._keep_jobs_attempted.update(targets)
        self._keep_jobs_worker = KeepPrintedJobsWorker(targets)
        self._keep_jobs_worker.done.connect(self._on_keep_printed_jobs_done)
        self._keep_jobs_worker.start()

    def _on_keep_printed_jobs_done(self, result: dict):
        ok_names = list(result.get("ok") or [])
        failed = list(result.get("failed") or [])
        ok_set = set(ok_names)
        for p in self._local_printers:
            if p["name"] in ok_set:
                p["keep_printed"] = True
        if ok_names:
            self.log_emitted.emit(
                f"Cache Cetak Ulang (KeepPrintedJobs) otomatis diaktifkan pada {len(ok_names)} printer: {', '.join(ok_names)}."
            )
        if failed:
            detail = "; ".join(f"{n} ({err})" for n, err in failed)
            self.log_emitted.emit(f"Gagal mengaktifkan KeepPrintedJobs otomatis: {detail}")

    def _poll_queues(self):
        if not self._local_printers:
            self._render_queue_cards()
            return
        if self._queue_worker and self._queue_worker.isRunning():
            return
        names = [p["name"] for p in self._local_printers]
        self._queue_worker = QueuePollWorker(names)
        self._queue_worker.done.connect(self._on_queues_polled)
        self._queue_worker.start()

    def _on_queues_polled(self, queues: dict):
        raw_queues = queues or {}
        active_queues = {}
        retained_by_printer = {}
        new_spooler_keys = set()

        for p_name, jobs in raw_queues.items():
            act_list = []
            ret_list = []
            for j in (jobs or []):
                jid = int(j.get("id") or 0)
                if jid:
                    new_spooler_keys.add((p_name, jid))
                if _is_retained_job(j):
                    ret_list.append(j)
                else:
                    act_list.append(j)
            active_queues[p_name] = act_list
            retained_by_printer[p_name] = ret_list

        spooler_keys_changed = new_spooler_keys != self._spooler_job_keys
        self._spooler_job_keys = new_spooler_keys
        self._local_queues = active_queues
        if self._broadcaster and self._broadcaster.isRunning():
            self._broadcaster.update_queues(self._local_queues)

        history_changed = False
        ts = datetime.now().strftime("%H:%M:%S")
        existing_ids = {
            (e.get("printer"), int(e.get("id") or 0))
            for e in self._recent_jobs
            if isinstance(e, dict)
        }

        for p_name, jobs in raw_queues.items():
            for j in (jobs or []):
                jid = int(j.get("id") or 0)
                if not jid:
                    continue
                j_key = (p_name, jid)
                is_ret = _is_retained_job(j)
                if j_key not in self._seen_job_ids:
                    self._seen_job_ids.add(j_key)
                    doc = str(j.get("document") or j.get("name") or f"Job #{jid}")
                    if j_key not in existing_ids:
                        self._recent_jobs.insert(0, {
                            "time": ts,
                            "printer": p_name,
                            "id": jid,
                            "doc": doc,
                        })
                        existing_ids.add(j_key)
                        history_changed = True
                    # Hindari spam toast saat startup untuk job Printed/Retained lama yang sudah ada di Spooler
                    if self._initial_queue_polled or not is_ret:
                        show_toast(
                            "Job Cetak Masuk",
                            f"{doc} -> {p_name}",
                            accent="#38BDF8",
                            theme=self._theme,
                        )
                        self.log_emitted.emit(f"Job masuk: {doc} pada {p_name}.")

        self._initial_queue_polled = True

        # Batasi maksimal 30 job retained per printer di Windows Spooler & Riwayat Cetak
        batch_tasks = []
        pruned_keys = set()
        for p_name, ret_list in retained_by_printer.items():
            if len(ret_list) > self._max_retained_per_printer:
                sorted_ret = sorted(ret_list, key=lambda x: int(x.get("id") or 0))
                excess = sorted_ret[:-self._max_retained_per_printer]
                for old_j in excess:
                    old_id = int(old_j.get("id") or 0)
                    if old_id:
                        pruned_keys.add((p_name, old_id))
                        batch_tasks.append((
                            p_name,
                            old_id,
                            "cancel",
                            f"Auto-Bersih Spooler: hapus cache lama job #{old_id} pada {p_name}.",
                        ))

        if pruned_keys:
            self._recent_jobs = [
                e for e in self._recent_jobs
                if not (isinstance(e, dict) and (e.get("printer"), int(e.get("id") or 0)) in pruned_keys)
            ]
            history_changed = True

        # Pastikan daftar riwayat per printer tidak melebihi batas 30 job
        per_printer_count = {}
        trimmed_history = []
        for entry in self._recent_jobs:
            if isinstance(entry, dict):
                pn = entry.get("printer", "")
                cnt = per_printer_count.get(pn, 0)
                if cnt >= self._max_retained_per_printer:
                    history_changed = True
                    continue
                per_printer_count[pn] = cnt + 1
            trimmed_history.append(entry)
        self._recent_jobs = trimmed_history

        if history_changed or spooler_keys_changed:
            self._render_recent_jobs()

        # Jalankan auto-pause hanya untuk job AKTIF (bukan Printed/Retained) di background thread
        for p in self._local_printers:
            hw_state = str(p.get("hw_state") or "ready").lower()
            jobs = self._local_queues.get(p["name"]) or []
            if hw_state in ("offline", "error") and jobs:
                for j in jobs:
                    jid = int(j.get("id") or 0)
                    st = str(j.get("status") or "").lower()
                    if jid and "paused" not in st:
                        batch_tasks.append((
                            p["name"],
                            jid,
                            "pause",
                            f"Auto-Pause: job #{jid} pada {p['name']} dijeda karena printer {hw_state.upper()}.",
                        ))
        if batch_tasks and not (self._batch_job_worker and self._batch_job_worker.isRunning()):
            self._batch_job_worker = BatchJobControlWorker(batch_tasks)
            self._batch_job_worker.log_emitted.connect(self.log_emitted.emit)
            self._batch_job_worker.done.connect(self._poll_queues)
            self._batch_job_worker.start()

        self._render_queue_cards()

    def _on_hosts_updated(self, hosts: list):
        self._remote_hosts = hosts
        self._render_client_cards()
        self._render_queue_cards()
        self._emit_pill_status()

    def _emit_pill_status(self):
        shared_count = sum(1 for p in self._local_printers if p.get("shared"))
        host_count = len(self._remote_hosts)
        if shared_count > 0:
            self.status_changed.emit(True, f"Printer Host aktif ({shared_count} dibagikan)")
        elif host_count > 0:
            self.status_changed.emit(True, f"{host_count} Host Printer tersedia di jaringan")
        else:
            self.status_changed.emit(False, "Printer: Siap (belum ada share aktif)")

    def _render_host_cards(self):
        if hasattr(self, "host_setup_btn"):
            self.host_setup_btn.setEnabled(not self._busy)
        if hasattr(self, "setup_mode_combo"):
            self.setup_mode_combo.setEnabled(not self._busy)
        _clear_layout(self.host_list_layout)
        if not self._local_printers:
            card = QFrame()
            card.setObjectName("Card")
            lay = QVBoxLayout(card)
            lay.setContentsMargins(12, 10, 12, 10)
            msg = QLabel("Tidak ada printer fisik terpasang. Laptop otomatis bertindak sebagai Client.")
            msg.setObjectName("CardDesc")
            msg.setWordWrap(True)
            lay.addWidget(msg)
            self.host_list_layout.addWidget(card)
            return

        for p in self._local_printers:
            card = QFrame()
            card.setObjectName("Card")
            row = QHBoxLayout(card)
            v_pad = 5 if self._compact_mode else 9
            row.setContentsMargins(12, v_pad, 10, v_pad)
            row.setSpacing(6)

            info = QVBoxLayout()
            info.setSpacing(1 if self._compact_mode else 2)
            t = QLabel(p["name"])
            t.setObjectName("CardTitle")
            t.setWordWrap(True)
            info.addWidget(t)
            if not self._compact_mode:
                d = QLabel(f"Port: {p['port']} • Share: {p['share_name']}")
                d.setObjectName("CardDesc")
                d.setWordWrap(True)
                info.addWidget(d)

            is_shared = bool(p.get("shared"))
            hw_state = str(p.get("hw_state") or "ready").lower()
            hw_map = {
                "ready": ("READY", "#16A34A"),
                "offline": ("OFFLINE", "#64748B"),
                "error": ("ERROR", "#DC2626"),
            }
            hw_txt, hw_color = hw_map.get(hw_state, ("READY", "#16A34A"))
            hw_badge = QLabel(hw_txt)
            hw_badge.setStyleSheet(_badge_style(hw_color, self._theme))

            badge = QLabel("SHARED" if is_shared else "LOKAL")
            badge.setStyleSheet(_badge_style("#16A34A" if is_shared else "#64748B", self._theme))

            row.addLayout(info, 1)
            row.addWidget(hw_badge)
            row.addWidget(badge)

            is_current = self._busy and self._busy_target == ("host", p["name"])
            if is_shared:
                upd_btn = QPushButton("Memproses..." if is_current else tr("printer_update", self._lang))
                upd_btn.setObjectName("IconBtn")
                upd_btn.setEnabled(not self._busy)
                upd_btn.clicked.connect(lambda _=False, item=p: self._enable_share(item))

                stop_btn = QPushButton(tr("printer_stop_share", self._lang))
                stop_btn.setObjectName("IconBtn")
                stop_btn.setStyleSheet("color: #DC2626; font-weight: 700;")
                stop_btn.setEnabled(not self._busy)
                stop_btn.clicked.connect(lambda _=False, item=p: self._disable_share(item))

                row.addWidget(upd_btn)
                row.addWidget(stop_btn)
            else:
                share_btn = QPushButton("Memproses..." if is_current else tr("printer_share", self._lang))
                share_btn.setObjectName("PrimaryBtn")
                share_btn.setEnabled(not self._busy)
                share_btn.clicked.connect(lambda _=False, item=p: self._enable_share(item))
                row.addWidget(share_btn)

            self.host_list_layout.addWidget(card)

    def _render_queue_cards(self):
        _clear_layout(self.queue_list_layout)
        all_jobs = []

        for printer_name, jobs in self._local_queues.items():
            for j in jobs:
                if not _is_retained_job(j):
                    all_jobs.append((True, printer_name, j))

        for host in self._remote_hosts:
            for printer_name, jobs in (host.get("queues") or {}).items():
                for j in jobs:
                    if not _is_retained_job(j):
                        all_jobs.append((False, f"{printer_name} ({host['hostname']})", j))

        if not all_jobs:
            card = QFrame()
            card.setObjectName("Card")
            lay = QVBoxLayout(card)
            lay.setContentsMargins(12, 9, 12, 9)
            msg = QLabel("Tidak ada dokumen dalam antrian cetak saat ini.")
            msg.setObjectName("CardDesc")
            lay.addWidget(msg)
            self.queue_list_layout.addWidget(card)
            return

        for is_host_job, p_label, j in all_jobs:
            card = QFrame()
            card.setObjectName("Card")
            lay = QVBoxLayout(card)
            lay.setContentsMargins(12, 8, 12, 8)
            lay.setSpacing(4)

            top = QHBoxLayout()
            doc_lbl = QLabel(f"#{j.get('id')} {j.get('document', 'Dokumen')}")
            doc_lbl.setObjectName("CardTitle")
            doc_lbl.setWordWrap(True)
            st_lbl = QLabel(str(j.get("status", "Spooling")))
            st_lbl.setStyleSheet(_badge_style("#0284C7", self._theme))
            top.addWidget(doc_lbl, 1)
            top.addWidget(st_lbl)
            lay.addLayout(top)

            total = int(j.get("total_pages") or 0)
            printed = int(j.get("pages_printed") or 0)
            page_txt = f"Halaman {printed}/{total}" if total > 0 else "Progres halaman tidak dilaporkan driver"
            meta = QLabel(f"Printer: {p_label} • Dari: {j.get('origin', '-')} • {page_txt}")
            meta.setObjectName("CardDesc")
            meta.setWordWrap(True)
            lay.addWidget(meta)

            bar = QProgressBar()
            bar.setTextVisible(True)
            if total > 0:
                pct = int(min(100, (printed / total) * 100))
                if pct <= 0:
                    bar.setRange(0, 0)
                    bar.setFormat("Memproses...")
                else:
                    bar.setRange(0, 100)
                    bar.setValue(pct)
                    bar.setFormat(f"{pct}%")
            else:
                bar.setRange(0, 0)
                bar.setFormat(str(j.get("status", "Mencetak...")))
            bar.setStyleSheet(_progress_style(self._theme))
            lay.addWidget(bar)

            if is_host_job:
                ctrl_row = QHBoxLayout()
                ctrl_row.setSpacing(4)
                p_name = j.get("printer_name", p_label)
                jid = int(j.get("id") or 0)

                for action, key_lbl, color in (
                    ("pause", "job_pause", "#D97706"),
                    ("resume", "job_resume", "#16A34A"),
                    ("restart", "job_restart", "#0284C7"),
                    ("cancel", "job_cancel", "#DC2626"),
                ):
                    b = QPushButton(tr(key_lbl, self._lang))
                    b.setObjectName("IconBtn")
                    b.setStyleSheet(f"color: {color}; font-weight: 700; padding: 3px 8px;")
                    b.clicked.connect(
                        lambda _=False, pn=p_name, idx=jid, act=action: self._control_job(pn, idx, act)
                    )
                    ctrl_row.addWidget(b)
                ctrl_row.addStretch()
                lay.addLayout(ctrl_row)

            self.queue_list_layout.addWidget(card)

    def _control_job(self, printer_name: str, job_id: int, action: str):
        if action in ("cancel", "restart"):
            ans = QMessageBox.question(
                self,
                "Konfirmasi Antrian Cetak",
                f"Yakin ingin menjalankan '{action}' pada job #{job_id} ({printer_name})?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if ans != QMessageBox.Yes:
                return
        self._job_worker = JobControlWorker(printer_name, job_id, action)
        self._job_worker.done.connect(self._on_job_control_done)
        self._job_worker.start()

    def _reprint_history_job(self, printer_name: str, job_id: int):
        if (printer_name, int(job_id)) not in self._spooler_job_keys:
            msg = (
                f"Cache job #{job_id} ({printer_name}) sudah tidak tersedia di Windows Spooler "
                "sehingga tidak bisa dicetak ulang. Pastikan Host sudah klik 'Share'/'Perbarui' agar dokumen baru tersimpan."
            )
            self.action_status.setText(msg)
            self.log_emitted.emit(msg)
            show_toast("Cache Cetak Tidak Tersedia", msg, accent="#F59E0B", theme=self._theme)
            return
        self._control_job(printer_name, int(job_id), "restart")

    def _on_job_control_done(self, ok: bool, msg: str):
        self.action_status.setText(msg)
        self.log_emitted.emit(msg)
        if not ok:
            show_toast("Kontrol Antrian Gagal", msg, accent="#DC2626", theme=self._theme)
        self._poll_queues()

    def _hist_key(self, entry):
        if isinstance(entry, dict):
            return (entry.get("printer", ""), int(entry.get("id") or 0), entry.get("time", ""))
        return ("", 0, str(entry))

    def _toggle_hist_expand(self, key):
        if key in self._history_expanded:
            self._history_expanded.discard(key)
        else:
            self._history_expanded.add(key)
        self._render_recent_jobs()

    def _toggle_hist_select(self, key, checked: bool):
        if checked:
            self._history_selected.add(key)
        else:
            self._history_selected.discard(key)
        self._render_recent_jobs()

    def _cancel_active_jobs_async(self, entries: list):
        tasks = []
        for entry in entries:
            if isinstance(entry, dict) and entry.get("printer") and entry.get("id"):
                key = (entry["printer"], int(entry["id"]))
                if key in self._spooler_job_keys:
                    tasks.append((key[0], key[1], "cancel", f"Cache/job #{key[1]} pada {key[0]} dihapus dari Windows Spooler."))
        if tasks and not (self._batch_job_worker and self._batch_job_worker.isRunning()):
            self._batch_job_worker = BatchJobControlWorker(tasks)
            self._batch_job_worker.log_emitted.connect(self.log_emitted.emit)
            self._batch_job_worker.done.connect(self._poll_queues)
            self._batch_job_worker.start()

    def _delete_hist_selected(self):
        if not self._history_selected:
            return
        removed = []
        for entry in list(self._recent_jobs):
            k = self._hist_key(entry)
            if k in self._history_selected:
                removed.append(entry)
                self._recent_jobs.remove(entry)
        self._cancel_active_jobs_async(removed)
        self._history_selected.clear()
        self._history_expanded.clear()
        self._render_recent_jobs()

    def _clear_hist_all(self):
        removed = list(self._recent_jobs)
        self._cancel_active_jobs_async(removed)
        self._recent_jobs.clear()
        self._history_selected.clear()
        self._history_expanded.clear()
        self._history_page = 1
        self._render_recent_jobs()

    def _change_hist_page(self, delta: int):
        total = max(1, (len(self._recent_jobs) + self._history_page_size - 1) // self._history_page_size)
        self._history_page = max(1, min(total, self._history_page + delta))
        self._render_recent_jobs()

    def _render_recent_jobs(self):
        if not hasattr(self, "recent_jobs_box"):
            return
        while self.recent_jobs_box.count():
            child = self.recent_jobs_box.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
            elif child.layout():
                while child.layout().count():
                    sub = child.layout().takeAt(0)
                    if sub.widget():
                        sub.widget().deleteLater()

        is_dark = getattr(self, "_theme", "dark") == "dark"
        fg_main = "#F8FAFC" if is_dark else "#0F172A"
        fg_muted = "#94A3B8" if is_dark else "#64748B"
        btn_neutral_bg = "rgba(148, 163, 184, 0.16)" if is_dark else "rgba(15, 23, 42, 0.08)"
        btn_neutral_hover = "rgba(148, 163, 184, 0.28)" if is_dark else "rgba(15, 23, 42, 0.14)"
        btn_neutral_bd = "rgba(148, 163, 184, 0.28)" if is_dark else "rgba(15, 23, 42, 0.16)"

        danger_style = (
            "QPushButton { background: rgba(239, 68, 68, 0.16); color: #F87171; "
            "border: 1px solid rgba(239, 68, 68, 0.45); border-radius: 7px; "
            "padding: 4px 12px; font-size: 11px; font-weight: 600; }"
            "QPushButton:hover { background: rgba(239, 68, 68, 0.30); color: #FFFFFF; }"
            "QPushButton:disabled { background: rgba(148, 163, 184, 0.10); color: #64748B; "
            "border: 1px solid rgba(148, 163, 184, 0.20); }"
        )
        if not is_dark:
            danger_style = (
                "QPushButton { background: rgba(220, 38, 38, 0.10); color: #DC2626; "
                "border: 1px solid rgba(220, 38, 38, 0.35); border-radius: 7px; "
                "padding: 4px 12px; font-size: 11px; font-weight: 600; }"
                "QPushButton:hover { background: #DC2626; color: #FFFFFF; }"
                "QPushButton:disabled { background: rgba(15, 23, 42, 0.05); color: #94A3B8; "
                "border: 1px solid rgba(15, 23, 42, 0.12); }"
            )

        primary_style = (
            "QPushButton { background: #0EA5E9; color: #FFFFFF; border: none; "
            "border-radius: 7px; padding: 4px 14px; font-size: 11px; font-weight: 600; }"
            "QPushButton:hover { background: #0284C7; }"
        )
        neutral_style = (
            f"QPushButton {{ background: {btn_neutral_bg}; color: {fg_main}; "
            f"border: 1px solid {btn_neutral_bd}; border-radius: 7px; "
            f"padding: 4px 12px; font-size: 11px; font-weight: 600; }}"
            f"QPushButton:hover {{ background: {btn_neutral_hover}; }}"
            f"QPushButton:disabled {{ color: {fg_muted}; opacity: 0.5; }}"
        )

        # Pastikan warna judul section ikut serasi biru seperti Antrian Cetak
        if hasattr(self, "recent_title_lbl"):
            self.recent_title_lbl.setStyleSheet(
                "color: #38BDF8; font-size: 11px; font-weight: 700; letter-spacing: 0.6px; margin-top: 4px;"
                if is_dark
                else "color: #0284C7; font-size: 11px; font-weight: 700; letter-spacing: 0.6px; margin-top: 4px;"
            )

        if not self._recent_jobs:
            empty = QFrame()
            empty.setObjectName("Card")
            el = QHBoxLayout(empty)
            el.setContentsMargins(12, 10, 12, 10)
            lbl = QLabel("Belum ada riwayat cetak terbaru.")
            lbl.setObjectName("CardDesc")
            el.addWidget(lbl)
            self.recent_jobs_box.addWidget(empty)
            return

        total_pages = max(1, (len(self._recent_jobs) + self._history_page_size - 1) // self._history_page_size)
        self._history_page = max(1, min(total_pages, self._history_page))
        start = (self._history_page - 1) * self._history_page_size
        page_items = self._recent_jobs[start:start + self._history_page_size]

        # Toolbar kompak
        tb = QHBoxLayout()
        tb.setSpacing(8)
        del_btn = QPushButton(f"Hapus Terpilih ({len(self._history_selected)})")
        del_btn.setFixedHeight(28)
        del_btn.setCursor(Qt.PointingHandCursor)
        del_btn.setStyleSheet(danger_style)
        del_btn.setEnabled(bool(self._history_selected))
        del_btn.clicked.connect(self._delete_hist_selected)

        clr_btn = QPushButton("Bersihkan Semua")
        clr_btn.setFixedHeight(28)
        clr_btn.setCursor(Qt.PointingHandCursor)
        clr_btn.setStyleSheet(neutral_style)
        clr_btn.clicked.connect(self._clear_hist_all)

        tb.addWidget(del_btn)
        tb.addStretch(1)
        tb.addWidget(clr_btn)
        self.recent_jobs_box.addLayout(tb)

        for entry in page_items:
            k = self._hist_key(entry)
            is_exp = k in self._history_expanded
            card = QFrame()
            card.setObjectName("Card")
            vlay = QVBoxLayout(card)
            vlay.setContentsMargins(12, 9, 12, 9)
            vlay.setSpacing(6)

            row = QHBoxLayout()
            row.setSpacing(10)
            cb = QCheckBox()
            cb.setChecked(k in self._history_selected)
            cb.setCursor(Qt.PointingHandCursor)
            cb.toggled.connect(lambda checked, key=k: self._toggle_hist_select(key, checked))
            row.addWidget(cb)

            if isinstance(entry, dict):
                txt = f"[{entry['time']}]  {entry['doc']}  |  {entry['printer']}"
                p_name, j_id = entry["printer"], int(entry["id"])
            else:
                txt = str(entry).replace("?", "|")
                p_name, j_id = "", 0

            title_btn = QPushButton(txt)
            title_btn.setCursor(Qt.PointingHandCursor)
            title_btn.setStyleSheet(
                f"QPushButton {{ text-align: left; background: transparent; border: none; "
                f"padding: 2px 0; font-size: 11px; font-weight: 500; color: {fg_main}; }}"
                f"QPushButton:hover {{ color: #38BDF8; }}"
            )
            title_btn.clicked.connect(lambda _=False, key=k: self._toggle_hist_expand(key))
            row.addWidget(title_btn, 1)
            vlay.addLayout(row)

            if is_exp and p_name and j_id:
                act = QHBoxLayout()
                act.setContentsMargins(26, 2, 0, 2)
                act.setSpacing(8)
                has_cache = (p_name, j_id) in self._spooler_job_keys
                rbtn = QPushButton("Cetak Ulang")
                rbtn.setFixedHeight(28)
                rbtn.setCursor(Qt.PointingHandCursor)
                rbtn.setStyleSheet(primary_style if has_cache else neutral_style)
                rbtn.clicked.connect(lambda _=False, pn=p_name, jid=j_id: self._reprint_history_job(pn, jid))

                hbtn = QPushButton("Hapus")
                hbtn.setFixedHeight(28)
                hbtn.setCursor(Qt.PointingHandCursor)
                hbtn.setStyleSheet(danger_style)
                hbtn.clicked.connect(lambda _=False, key=k: (self._history_selected.add(key), self._delete_hist_selected()))

                cache_lbl = QLabel("Cache siap" if has_cache else "Cache habis")
                cache_lbl.setStyleSheet(
                    f"color: {'#22C55E' if has_cache else fg_muted}; font-size: 10px; font-weight: 600;"
                )

                act.addWidget(rbtn)
                act.addWidget(hbtn)
                act.addWidget(cache_lbl)
                act.addStretch(1)
                vlay.addLayout(act)

            self.recent_jobs_box.addWidget(card)

        # Navigasi halaman
        nav = QHBoxLayout()
        nav.setSpacing(10)
        prev_b = QPushButton("< Sebelumnya")
        prev_b.setFixedHeight(26)
        prev_b.setCursor(Qt.PointingHandCursor)
        prev_b.setStyleSheet(neutral_style)
        prev_b.setEnabled(self._history_page > 1)
        prev_b.clicked.connect(lambda: self._change_hist_page(-1))

        page_lbl = QLabel(f"Hal. {self._history_page} / {total_pages}")
        page_lbl.setStyleSheet(f"color: {fg_muted}; font-size: 11px; font-weight: 600;")

        next_b = QPushButton("Berikutnya >")
        next_b.setFixedHeight(26)
        next_b.setCursor(Qt.PointingHandCursor)
        next_b.setStyleSheet(neutral_style)
        next_b.setEnabled(self._history_page < total_pages)
        next_b.clicked.connect(lambda: self._change_hist_page(1))

        nav.addStretch(1)
        nav.addWidget(prev_b)
        nav.addWidget(page_lbl)
        nav.addWidget(next_b)
        nav.addStretch(1)
        self.recent_jobs_box.addLayout(nav)


    def _render_client_cards(self):
        _clear_layout(self.client_list_layout)
        if not self._remote_hosts:
            card = QFrame()
            card.setObjectName("Card")
            lay = QVBoxLayout(card)
            lay.setContentsMargins(12, 10, 12, 10)
            msg = QLabel("Belum ada Host Printer KLS lain terdeteksi di jaringan lokal.")
            msg.setObjectName("CardDesc")
            msg.setWordWrap(True)
            lay.addWidget(msg)
            self.client_list_layout.addWidget(card)
            return

        for host in self._remote_hosts:
            for p in host.get("printers") or []:
                card = QFrame()
                card.setObjectName("Card")
                row = QHBoxLayout(card)
                v_pad = 5 if self._compact_mode else 9
                row.setContentsMargins(12, v_pad, 10, v_pad)
                row.setSpacing(8)

                info = QVBoxLayout()
                info.setSpacing(1 if self._compact_mode else 2)
                t = QLabel(p.get("name", p.get("share_name", "Printer")))
                t.setObjectName("CardTitle")
                t.setWordWrap(True)
                info.addWidget(t)
                if not self._compact_mode:
                    d = QLabel(f"Host: {host['hostname']} ({host['ip']}) • {host['branch']}")
                    d.setObjectName("CardDesc")
                    d.setWordWrap(True)
                    info.addWidget(d)

                host_net_name = str(host.get("raw_host") or host.get("hostname") or "").strip()
                matched_name = self._find_connected_match(
                    host["ip"], p["share_name"], p.get("name", ""), host_name=host_net_name
                )
                row.addLayout(info, 1)
                if matched_name:
                    conn_badge = QLabel("TERHUBUNG")
                    conn_badge.setStyleSheet(_badge_style("#16A34A", self._theme))
                    row.addWidget(conn_badge, alignment=Qt.AlignVCenter)

                    disc_btn = QPushButton("Putuskan")
                    disc_btn.setObjectName("IconBtn")
                    disc_btn.setStyleSheet("color: #DC2626; font-weight: 700;")
                    disc_btn.setEnabled(not self._busy)
                    disc_btn.clicked.connect(
                        lambda _=False, mn=matched_name: self._disconnect_host(mn)
                    )
                    row.addWidget(disc_btn, alignment=Qt.AlignVCenter)
                else:
                    target_key = f"{host['ip']}|{p['share_name']}"
                    is_current = self._busy and self._busy_target == ("client", target_key)
                    btn = QPushButton("Menyambung..." if is_current else tr("printer_connect", self._lang))
                    btn.setObjectName("PrimaryBtn")
                    btn.setEnabled(not self._busy)
                    btn.setToolTip(
                        "Jika Windows meminta User name & Password, isi nama akun PC Host atau 'Guest', "
                        "centang 'Remember my password', lalu klik OK."
                    )
                    btn.clicked.connect(
                        lambda _=False, ip=host["ip"], sn=p["share_name"], hn=host_net_name, pn=p.get("name", ""), dn=p.get("driver", ""): self._connect_host(ip, sn, hn, pn, dn)
                    )
                    row.addWidget(btn, alignment=Qt.AlignVCenter)
                self.client_list_layout.addWidget(card)

    def _on_worker_progress(self, pct: int, stage: str, log_line: str):
        pct_clamped = max(0, min(100, int(pct)))
        self.progress_bar.setValue(pct_clamped)
        self.action_status.setText(f"[{pct_clamped}%] {stage}")
        if log_line:
            self.log_emitted.emit(log_line)

    def _enable_share(self, printer: dict):
        if not is_admin() and is_windows():
            msg = "Butuh izin Administrator untuk mengaktifkan Sharing Printer."
            self.action_status.setText(msg)
            self.log_emitted.emit(msg)
            return

        self._busy = True
        self._busy_target = ("host", printer["name"])
        self._progress_state = "running"
        self.scan_btn.setEnabled(False)
        self.progress_bar.setStyleSheet(_progress_style(self._theme, _progress_color("running")))
        self.progress_bar.setValue(5)
        self.progress_bar.show()
        self._render_host_cards()
        self._render_client_cards()
        self.action_status.setText(f"[5%] Mengonfigurasi share untuk {printer['name']}...")
        self.log_emitted.emit(f"Memulai konfigurasi Host Printer: {printer['name']}")

        self._share_worker = SharePrinterWorker(printer["name"], printer["share_name"])
        self._share_worker.progress.connect(self._on_worker_progress)
        self._share_worker.done.connect(self._on_share_done)
        self._share_worker.start()

    def _disable_share(self, printer: dict):
        if not is_admin() and is_windows():
            msg = "Butuh izin Administrator untuk menghentikan Sharing Printer."
            self.action_status.setText(msg)
            self.log_emitted.emit(msg)
            return

        active_jobs = self._local_queues.get(printer["name"]) or []
        if active_jobs:
            ans = QMessageBox.warning(
                self,
                "Antrian Masih Aktif",
                f"Masih ada {len(active_jobs)} dokumen di antrian {printer['name']}. Tetap hentikan sharing?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if ans != QMessageBox.Yes:
                return

        self._busy = True
        self._busy_target = ("host", printer["name"])
        self._progress_state = "running"
        self.scan_btn.setEnabled(False)
        self.progress_bar.setStyleSheet(_progress_style(self._theme, _progress_color("running")))
        self.progress_bar.setValue(30)
        self.progress_bar.show()
        self._render_host_cards()

        self._disable_worker = DisableShareWorker(printer["name"])
        self._disable_worker.progress.connect(self._on_worker_progress)
        self._disable_worker.done.connect(self._on_share_done)
        self._disable_worker.start()

    def _on_share_done(self, result: dict):
        self._busy = False
        self._busy_target = None
        if result.get("ok"):
            self._progress_state = "ok"
            self.progress_bar.setValue(100)
            self.progress_bar.setStyleSheet(_progress_style(self._theme, _progress_color("ok")))
            last = (result.get("logs") or ["Operasi sharing selesai."])[-1]
            self.action_status.setText(f"[100%] {last}")
        else:
            self._progress_state = "error"
            self.progress_bar.setStyleSheet(_progress_style(self._theme, _progress_color("error")))
            last = (result.get("logs") or ["Operasi sharing gagal."])[-1]
            self.action_status.setText(last)
            if not result.get("logs"):
                self.log_emitted.emit(last)
        self.scan_btn.setEnabled(True)
        self.refresh_printers()

    def _connect_host(self, host_ip: str, share_name: str, host_name: str = "", printer_name: str = "", driver_name: str = ""):
        self._busy = True
        self._busy_target = ("client", f"{host_ip}|{share_name}")
        self._progress_state = "running"
        self.scan_btn.setEnabled(False)
        self.progress_bar.setStyleSheet(_progress_style(self._theme, _progress_color("running")))
        self.progress_bar.setValue(5)
        self.progress_bar.show()
        self._render_host_cards()
        self._render_client_cards()
        self.action_status.setText(
            f"[5%] Menyambung ke \\\\{host_ip}\\{share_name} (pemasangan pertama bisa 1-2 menit)..."
        )

        self._connect_worker = ConnectPrinterWorker(host_ip, share_name, host_name, printer_name, driver_name)
        self._connect_worker.progress.connect(self._on_worker_progress)
        self._connect_worker.done.connect(self._on_connect_done)
        self._connect_worker.start()

    def _on_connect_done(self, result: dict):
        self._busy = False
        self._busy_target = None
        last = (result.get("logs") or ["Proses koneksi selesai."])[-1]
        if result.get("ok"):
            show_toast("Koneksi Printer", last, accent="#16A34A", theme=self._theme)
            self._progress_state = "ok"
            self.progress_bar.setValue(100)
            self.progress_bar.setStyleSheet(_progress_style(self._theme, _progress_color("ok")))
            self.action_status.setText(f"[100%] {last}")
        elif result.get("needs_driver"):
            show_toast("Driver Printer Belum Terpasang", last, accent="#F59E0B", theme=self._theme)
            self._progress_state = "running"
            self.progress_bar.setValue(100)
            self.progress_bar.setStyleSheet(_progress_style(self._theme, "#F59E0B"))
            self.action_status.setText(last)
        else:
            show_toast("Koneksi Gagal", last, accent="#DC2626", theme=self._theme)
            self._progress_state = "error"
            self.progress_bar.setStyleSheet(_progress_style(self._theme, _progress_color("error")))
            self.action_status.setText(last)
        self.scan_btn.setEnabled(True)
        self._render_host_cards()
        self._render_client_cards()
        self._refresh_connected_net_printers_async()

    def _run_host_setup(self):
        if self._busy:
            return
        if not is_windows():
            msg = "Setup Printer Otomatis hanya berjalan di Windows."
            self.action_status.setText(msg)
            self.log_emitted.emit(msg)
            return

        selected_mode = str(self.setup_mode_combo.currentData() or "hybrid")
        mode_names = {
            "host": "Mode Host",
            "client": "Mode Client",
            "hybrid": "Mode Hybrid (Host + Client)",
        }
        mode_label = mode_names.get(selected_mode, "Mode Hybrid")

        # Konfirmasi singkat bila user menekan 'Terapkan Ulang' pada mode yang sudah aktif normal
        if self._last_setup_status == "active" and selected_mode == self._last_setup_mode:
            re_box = QMessageBox(self)
            re_box.setIcon(QMessageBox.Question)
            re_box.setWindowTitle("Terapkan Ulang Setup?")
            re_box.setText(
                f"{mode_label} sudah aktif dan berjalan normal di PC ini.\n\n"
                "Tetap ingin menerapkan ulang pengaturan?"
            )
            re_box.setStyleSheet(get_theme_qss(self._theme))
            btn_reapply = re_box.addButton("Tetap Terapkan Ulang", QMessageBox.AcceptRole)
            btn_cancel_re = re_box.addButton("Batal", QMessageBox.RejectRole)
            btn_reapply.setCursor(Qt.PointingHandCursor)
            btn_cancel_re.setCursor(Qt.PointingHandCursor)
            re_box.setDefaultButton(btn_cancel_re)
            re_box.exec()
            if re_box.clickedButton() != btn_reapply:
                return

        if not is_admin():
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Information)
            box.setWindowTitle("Butuh Akses Administrator")
            box.setText(
                f"Terapkan Setup ({mode_label}) memerlukan hak akses Administrator (UAC) untuk "
                "mengatur profil jaringan Private, Firewall/Registry Windows, dan menyegarkan layanan Print Spooler.\n\n"
                "Jalankan ulang KLS sebagai Administrator sekarang? (Akan langsung terbuka di tab Printer)"
            )
            box.setStyleSheet(get_theme_qss(self._theme))
            btn_admin = box.addButton("Jalankan sebagai Admin", QMessageBox.AcceptRole)
            btn_cancel = box.addButton("Batal", QMessageBox.RejectRole)
            btn_admin.setCursor(Qt.PointingHandCursor)
            btn_cancel.setCursor(Qt.PointingHandCursor)
            box.setDefaultButton(btn_admin)
            box.exec()
            if box.clickedButton() == btn_admin:
                self.log_emitted.emit(f"Meminta elevasi Administrator (UAC) untuk Setup Printer ({mode_label})...")
                self.relaunch_admin_requested.emit()
            return

        active_count = sum(len(jobs) for jobs in self._local_queues.values() if jobs)
        if active_count > 0:
            warn_box = QMessageBox(self)
            warn_box.setIcon(QMessageBox.Warning)
            warn_box.setWindowTitle("Antrian Cetak Sedang Aktif")
            warn_box.setText(
                f"Saat ini masih ada {active_count} dokumen aktif di antrian cetak lokal.\n"
                "Restart Print Spooler dapat menghentikan sementara cetakan yang sedang berlangsung.\n\n"
                f"Tetap lanjutkan Setup ({mode_label}) sekarang?"
            )
            warn_box.setStyleSheet(get_theme_qss(self._theme))
            btn_yes = warn_box.addButton("Lanjutkan", QMessageBox.AcceptRole)
            btn_no = warn_box.addButton("Batal", QMessageBox.RejectRole)
            btn_yes.setCursor(Qt.PointingHandCursor)
            btn_no.setCursor(Qt.PointingHandCursor)
            warn_box.setDefaultButton(btn_no)
            warn_box.exec()
            if warn_box.clickedButton() != btn_yes:
                return

        self._saved_setup_mode = selected_mode
        self.setup_mode_changed.emit(selected_mode)

        self._busy = True
        self._busy_target = ("host_setup", "all")
        self._progress_state = "running"
        self.scan_btn.setEnabled(False)
        self.host_setup_btn.setEnabled(False)
        self.setup_mode_combo.setEnabled(False)
        self.host_setup_btn.setText("Memproses...")
        self.progress_bar.setStyleSheet(_progress_style(self._theme, _progress_color("running")))
        self.progress_bar.setValue(5)
        self.progress_bar.show()
        self._render_host_cards()
        self._render_client_cards()
        self.action_status.setText(f"[5%] Menjalankan Setup Printer ({mode_label})...")
        self.log_emitted.emit(f"Memulai Setup Printer Otomatis — {mode_label}...")

        self._host_setup_worker = HostSetupWorker(mode=selected_mode)
        self._host_setup_worker.progress.connect(self._on_worker_progress)
        self._host_setup_worker.done.connect(self._on_host_setup_done)
        self._host_setup_worker.start()

    def _on_host_setup_done(self, result: dict):
        self._busy = False
        self._busy_target = None
        self.host_setup_btn.setEnabled(True)
        self.setup_mode_combo.setEnabled(True)
        self.scan_btn.setEnabled(True)

        summary = result.get("summary") or (result.get("logs") or ["Setup Printer selesai."])[-1]
        warnings = result.get("warnings") or []

        if result.get("ok") or result.get("spooler_stuck"):
            self._last_setup_mode = str(result.get("mode") or self.setup_mode_combo.currentData() or "hybrid")
            self._last_setup_status = str(
                result.get("setup_status") or ("pending_restart" if result.get("spooler_stuck") else "active")
            )
            self._last_setup_time = _format_setup_time()
            self._last_setup_boot_id = str(result.get("boot_id") or "")
            self._emit_setup_status_config()
        self._refresh_setup_status_ui()

        if result.get("ok"):
            self._progress_state = "ok"
            self.progress_bar.setValue(100)
            self.progress_bar.setStyleSheet(_progress_style(self._theme, _progress_color("ok")))
            self.action_status.setText(f"[100%] {summary}")
            show_toast(
                "Setup Printer Selesai",
                summary,
                accent="#F59E0B" if warnings else "#16A34A",
                theme=self._theme,
            )
            self.refresh_printers()
            return

        if result.get("spooler_stuck"):
            spooler_state = str(result.get("spooler_state") or "PENDING")
            self._progress_state = "running"
            self.progress_bar.setValue(96)
            self.progress_bar.setStyleSheet(_progress_style(self._theme, "#F59E0B"))
            self.action_status.setText(summary)

            rec_box = QMessageBox(self)
            rec_box.setIcon(QMessageBox.Warning)
            rec_box.setWindowTitle("Layanan Cetak Windows Sedang Macet")
            rec_box.setText(
                "Pengaturan utama (Jaringan Private, Firewall, dan Registry) sudah berhasil disimpan.\n\n"
                f"Namun layanan Print Spooler Windows masih macet (status: {spooler_state}), "
                "biasanya karena ada berkas antrian cetak lama yang tersangkut.\n\n"
                "Klik 'Perbaiki Otomatis' untuk membersihkan berkas antrian yang macet dan menyalakan "
                "ulang Print Spooler (tidak menghapus driver maupun pengaturan printer Anda)."
            )
            rec_box.setStyleSheet(get_theme_qss(self._theme))
            btn_fix = rec_box.addButton("Perbaiki Otomatis", QMessageBox.AcceptRole)
            btn_later = rec_box.addButton("Restart Nanti", QMessageBox.RejectRole)
            btn_fix.setCursor(Qt.PointingHandCursor)
            btn_later.setCursor(Qt.PointingHandCursor)
            rec_box.setDefaultButton(btn_fix)
            rec_box.exec()

            if rec_box.clickedButton() == btn_fix:
                self._start_spooler_recovery()
                return

            later_msg = (
                "Pengaturan utama sudah tersimpan. Silakan Restart PC satu kali kapan saja "
                "agar Print Spooler kembali normal dan pengaturan langsung aktif."
            )
            self.action_status.setText(later_msg)
            self.log_emitted.emit(later_msg)
            show_toast("Perlu Restart PC", later_msg, accent="#F59E0B", theme=self._theme)
            self.refresh_printers()
            return

        self._progress_state = "error"
        self.progress_bar.setStyleSheet(_progress_style(self._theme, _progress_color("error")))
        self.action_status.setText(summary)
        show_toast("Setup Printer Gagal", summary, accent="#DC2626", theme=self._theme)
        self.refresh_printers()

    def _start_spooler_recovery(self):
        if self._busy:
            return
        self._busy = True
        self._busy_target = ("spooler_recovery", "all")
        self._progress_state = "running"
        self.scan_btn.setEnabled(False)
        self.host_setup_btn.setEnabled(False)
        self.setup_mode_combo.setEnabled(False)
        self.host_setup_btn.setText("Memulihkan...")
        self.progress_bar.setStyleSheet(_progress_style(self._theme, _progress_color("running")))
        self.progress_bar.setValue(10)
        self.progress_bar.show()
        self._render_host_cards()
        self._render_client_cards()
        self.action_status.setText("[10%] Menjalankan pemulihan otomatis Print Spooler...")
        self.log_emitted.emit("Memulai pemulihan otomatis Print Spooler Tahap 2 atas konfirmasi pengguna...")

        self._spooler_recovery_worker = SpoolerRecoveryWorker()
        self._spooler_recovery_worker.progress.connect(self._on_worker_progress)
        self._spooler_recovery_worker.done.connect(self._on_spooler_recovery_done)
        self._spooler_recovery_worker.start()

    def _on_spooler_recovery_done(self, result: dict):
        self._busy = False
        self._busy_target = None
        self.host_setup_btn.setEnabled(True)
        self.setup_mode_combo.setEnabled(True)
        self.scan_btn.setEnabled(True)

        summary = result.get("summary") or (result.get("logs") or ["Pemulihan Print Spooler selesai."])[-1]
        self._last_setup_status = "active" if result.get("ok") else "pending_restart"
        self._last_setup_time = _format_setup_time()
        if result.get("boot_id"):
            self._last_setup_boot_id = str(result.get("boot_id"))
        self._emit_setup_status_config()
        self._refresh_setup_status_ui()
        if result.get("ok"):
            self._progress_state = "ok"
            self.progress_bar.setValue(100)
            self.progress_bar.setStyleSheet(_progress_style(self._theme, _progress_color("ok")))
            self.action_status.setText(f"[100%] {summary}")
            show_toast("Print Spooler Pulih", summary, accent="#16A34A", theme=self._theme)
        else:
            self._progress_state = "running"
            self.progress_bar.setStyleSheet(_progress_style(self._theme, "#F59E0B"))
            self.action_status.setText(summary)
            info_box = QMessageBox(self)
            info_box.setIcon(QMessageBox.Information)
            info_box.setWindowTitle("Silakan Restart PC Satu Kali")
            info_box.setText(
                "Seluruh pengaturan utama KLS (Jaringan Private, Firewall, dan Registry) sudah berhasil disimpan.\n\n"
                "Layanan Print Spooler Windows masih belum merespons setelah pemulihan otomatis. "
                "Silakan Restart PC Anda satu kali — setelah komputer menyala kembali, "
                "seluruh pengaturan printer KLS akan langsung aktif secara otomatis."
            )
            info_box.setStyleSheet(get_theme_qss(self._theme))
            btn_ok = info_box.addButton("Mengerti", QMessageBox.AcceptRole)
            btn_ok.setCursor(Qt.PointingHandCursor)
            info_box.exec()
            show_toast("Silakan Restart PC", summary, accent="#F59E0B", theme=self._theme)

        self.refresh_printers()


class LocalSendPage(QWidget):
    log_emitted = Signal(str)
    status_changed = Signal(str, str)
    config_changed = Signal(dict)
    rename_requested = Signal()

    def __init__(
        self,
        alias: str = "",
        save_dir: str = DEFAULT_SAVE_DIR,
        quick_save: bool = False,
        enabled: bool = True,
        theme: str = "dark",
        lang: str = "id",
        parent=None,
    ):
        super().__init__(parent)
        self._theme = theme
        self._lang = lang
        self._enabled = bool(enabled)
        self._selected_paths = []
        self._devices = []
        self._is_sending = False
        self._service_active = False
        self._prog_state = "idle"
        self._fw_worker = None

        self.service = LocalSendService(alias=alias, save_dir=save_dir, quick_save=quick_save)
        self.service.devices_updated.connect(self._on_devices_updated)
        self.service.transfer_progress.connect(self._on_transfer_progress)
        self.service.incoming_request.connect(self._on_incoming_request)
        self.service.file_received.connect(self._on_file_received)
        self.service.receive_failed.connect(self._on_receive_failed)
        self.service.transfer_finished.connect(self._on_transfer_finished)
        self.service.log_message.connect(self._on_service_log)

        self._build_ui()

    def update_alias(self, alias: str) -> str:
        new_alias = self.service.set_alias(alias)
        self.device_lbl.setText(new_alias)
        self.log_emitted.emit(f"Identitas LocalSend diperbarui menjadi: {new_alias}")
        return new_alias

    def apply_language(self, lang: str):
        self._lang = lang
        self.section_lbl.setText(tr("localsend_section", lang))
        self.quicksave_cb.setText(tr("localsend_quicksave", lang))
        self.file_btn.setText(tr("localsend_pick_file", lang))
        self.folder_btn.setText(tr("localsend_pick_folder", lang))
        self.clear_btn.setText(tr("localsend_clear", lang))
        self.dev_title_lbl.setText(tr("localsend_devices", lang))
        self._update_toggle_btn()
        self._render_device_cards()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        top = QHBoxLayout()
        self.section_lbl = QLabel(tr("localsend_section", self._lang))
        self.section_lbl.setObjectName("SectionTitle")
        help_btn = QPushButton("?")
        help_btn.setObjectName("HelpBtn")
        help_btn.clicked.connect(
            lambda: HelpDialog("localsend", self._theme, self, lang=self._lang).exec()
        )
        top.addWidget(self.section_lbl)
        top.addStretch()
        top.addWidget(help_btn)
        layout.addLayout(top)

        info_card = QFrame()
        info_card.setObjectName("Card")
        i_lay = QVBoxLayout(info_card)
        i_lay.setContentsMargins(12, 10, 12, 10)
        i_lay.setSpacing(5)

        row_top = QHBoxLayout()
        row_top.setSpacing(6)
        self.device_lbl = QLabel(f"{self.service.alias}")
        self.device_lbl.setObjectName("CardTitle")

        self.rename_btn = QPushButton("Ubah")
        self.rename_btn.setObjectName("IconBtn")
        self.rename_btn.setToolTip("Ubah nama laptop & cabang (Pengaturan)")
        self.rename_btn.clicked.connect(self.rename_requested.emit)

        self.toggle_btn = QPushButton(tr("localsend_toggle_on", self._lang))
        self.toggle_btn.setCheckable(True)
        self.toggle_btn.setChecked(self._enabled)
        self.toggle_btn.setCursor(Qt.PointingHandCursor)
        self.toggle_btn.clicked.connect(self._on_toggle_clicked)

        row_top.addWidget(self.device_lbl)
        row_top.addWidget(self.rename_btn)
        row_top.addStretch()
        row_top.addWidget(self.toggle_btn)
        i_lay.addLayout(row_top)

        self.addr_lbl = QLabel(f"Alamat: {ls_get_local_ip()}:{self.service.port} • Port 53317")
        self.addr_lbl.setObjectName("SubtitleLabel")
        i_lay.addWidget(self.addr_lbl)

        self.save_lbl = QLabel(f"Folder simpan: {self.service.save_dir}")
        self.save_lbl.setObjectName("CardDesc")
        self.save_lbl.setWordWrap(True)
        i_lay.addWidget(self.save_lbl)

        self.quicksave_cb = QCheckBox(tr("localsend_quicksave", self._lang))
        self.quicksave_cb.setChecked(self.service.quick_save)
        self.quicksave_cb.toggled.connect(self._on_quick_save_toggled)
        i_lay.addWidget(self.quicksave_cb)

        util_row = QHBoxLayout()
        util_row.setSpacing(5)
        scan_btn = QPushButton("↻ Pindai")
        scan_btn.setObjectName("IconBtn")
        scan_btn.clicked.connect(self._scan_devices)

        dir_btn = QPushButton("Ubah Folder")
        dir_btn.setObjectName("IconBtn")
        dir_btn.clicked.connect(self._choose_save_dir)

        open_btn = QPushButton("Buka")
        open_btn.setObjectName("IconBtn")
        open_btn.clicked.connect(self._open_save_dir)

        util_row.addWidget(scan_btn)
        util_row.addWidget(dir_btn)
        util_row.addWidget(open_btn)
        if is_windows():
            self.fw_btn = QPushButton("Firewall")
            self.fw_btn.setObjectName("IconBtn")
            self.fw_btn.setToolTip("Buka izin Firewall TCP/UDP 53317 (butuh Admin)")
            self.fw_btn.clicked.connect(self._apply_firewall)
            util_row.addWidget(self.fw_btn)
        i_lay.addLayout(util_row)

        tip_lbl = QLabel("HP LocalSend: matikan Enkripsi di Pengaturan HP (klik '?' untuk panduan lengkap).")
        tip_lbl.setObjectName("SubtitleLabel")
        tip_lbl.setWordWrap(True)
        i_lay.addWidget(tip_lbl)
        layout.addWidget(info_card)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.viewport().setObjectName("ScrollViewport")
        scroll.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
            "QWidget#ScrollViewport { background: transparent; }"
        )

        body = QWidget()
        body.setObjectName("ScrollBody")
        body.setStyleSheet("QWidget#ScrollBody { background: transparent; }")
        b_lay = QVBoxLayout(body)
        b_lay.setContentsMargins(0, 0, 4, 0)
        b_lay.setSpacing(8)

        pick_card = QFrame()
        pick_card.setObjectName("Card")
        p_lay = QVBoxLayout(pick_card)
        p_lay.setContentsMargins(12, 9, 12, 9)
        p_lay.setSpacing(6)

        pick_btns = QHBoxLayout()
        pick_btns.setSpacing(6)
        self.file_btn = QPushButton(tr("localsend_pick_file", self._lang))
        self.file_btn.setObjectName("PrimaryBtn")
        self.file_btn.clicked.connect(self._pick_files)

        self.folder_btn = QPushButton(tr("localsend_pick_folder", self._lang))
        self.folder_btn.setObjectName("IconBtn")
        self.folder_btn.clicked.connect(self._pick_folder)

        self.clear_btn = QPushButton(tr("localsend_clear", self._lang))
        self.clear_btn.setObjectName("IconBtn")
        self.clear_btn.clicked.connect(self._clear_selection)

        pick_btns.addWidget(self.file_btn)
        pick_btns.addWidget(self.folder_btn)
        pick_btns.addWidget(self.clear_btn)
        p_lay.addLayout(pick_btns)

        self.sel_lbl = QLabel("Belum ada file atau folder dipilih.")
        self.sel_lbl.setObjectName("CardDesc")
        self.sel_lbl.setWordWrap(True)
        p_lay.addWidget(self.sel_lbl)
        b_lay.addWidget(pick_card)

        self.dev_title_lbl = QLabel(tr("localsend_devices", self._lang))
        self.dev_title_lbl.setObjectName("SectionTitle")
        b_lay.addWidget(self.dev_title_lbl)

        self.devices_layout = QVBoxLayout()
        self.devices_layout.setSpacing(6)
        b_lay.addLayout(self.devices_layout)

        b_lay.addStretch()
        scroll.setWidget(body)
        layout.addWidget(scroll, 1)

        prog_card = QFrame()
        prog_card.setObjectName("Card")
        pr_lay = QVBoxLayout(prog_card)
        pr_lay.setContentsMargins(12, 8, 12, 8)
        pr_lay.setSpacing(4)

        pr_row = QHBoxLayout()
        self.prog_lbl = QLabel("Siap mengirim atau menerima file.")
        self.prog_lbl.setObjectName("InfoText")
        self.prog_lbl.setWordWrap(True)

        self.cancel_btn = QPushButton("Batal")
        self.cancel_btn.setObjectName("IconBtn")
        self.cancel_btn.clicked.connect(self.service.cancel_send)
        self.cancel_btn.hide()

        pr_row.addWidget(self.prog_lbl, 1)
        pr_row.addWidget(self.cancel_btn)
        pr_lay.addLayout(pr_row)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setStyleSheet(_progress_style(self._theme))
        pr_lay.addWidget(self.progress_bar)
        layout.addWidget(prog_card)

        self._update_toggle_btn()
        self._render_device_cards()

    def _update_toggle_btn(self):
        if self._service_active:
            self.toggle_btn.setText(tr("localsend_toggle_on", self._lang))
            self.toggle_btn.setStyleSheet(_badge_style("#16A34A", self._theme))
            self.toggle_btn.setChecked(True)
        else:
            self.toggle_btn.setText(tr("localsend_toggle_off", self._lang))
            self.toggle_btn.setStyleSheet(_badge_style("#64748B", self._theme))
            self.toggle_btn.setChecked(False)

    def _on_toggle_clicked(self):
        want_on = self.toggle_btn.isChecked()
        self._enabled = want_on
        self.config_changed.emit({"localsend_enabled": want_on})
        if want_on:
            self.start_services(force=True)
        else:
            self.service.stop()
            self._service_active = False
            self._devices = []
            self._update_toggle_btn()
            self._render_device_cards()
            self._set_progress_state("idle")
            self.prog_lbl.setText("LocalSend dinonaktifkan untuk menghemat sistem.")
            self.status_changed.emit("off", "LocalSend nonaktif")

    def _set_progress_state(self, state: str):
        self._prog_state = state
        self.progress_bar.setStyleSheet(_progress_style(self._theme, _progress_color(state)))

    def apply_theme(self, theme: str):
        self._theme = theme
        self._update_toggle_btn()
        self.progress_bar.setStyleSheet(_progress_style(self._theme, _progress_color(self._prog_state)))
        self._render_device_cards()

    def start_services(self, force: bool = False):
        if not self._enabled and not force:
            self._service_active = False
            self._update_toggle_btn()
            self.prog_lbl.setText("LocalSend sedang nonaktif (klik tombol NONAKTIF untuk menyalakan).")
            self.status_changed.emit("off", "LocalSend nonaktif")
            return
        ok = self.service.start()
        self._service_active = ok
        self._update_toggle_btn()
        if ok:
            self.status_changed.emit("on", f"LocalSend aktif ({len(self._devices)} perangkat)")
        else:
            self.prog_lbl.setText("Port 53317 sedang dipakai aplikasi lain.")
            self.status_changed.emit("off", "LocalSend gagal aktif (port 53317 sibuk)")

    def stop_services(self):
        if self._fw_worker and self._fw_worker.isRunning():
            self._fw_worker.wait(1500)
        self.service.stop()

    def _scan_devices(self):
        if not self._service_active:
            self.prog_lbl.setText("Nyalakan toggle LocalSend terlebih dahulu.")
            return
        self.addr_lbl.setText(f"Alamat: {ls_get_local_ip()}:{self.service.port} • Port 53317")
        self.service.scan_now()
        self._set_progress_state("idle")
        self.prog_lbl.setText("Memindai perangkat LocalSend di jaringan...")

    def _on_quick_save_toggled(self, checked: bool):
        self.service.set_quick_save(checked)
        self.config_changed.emit({"localsend_quick_save": bool(checked)})
        self.log_emitted.emit(f"LocalSend Quick Save: {'Aktif' if checked else 'Nonaktif'}.")

    def _choose_save_dir(self):
        folder = QFileDialog.getExistingDirectory(self, "Pilih Folder Penyimpanan", self.service.save_dir)
        if folder:
            self.service.set_save_dir(folder)
            self.save_lbl.setText(f"Folder simpan: {folder}")
            self.config_changed.emit({"localsend_save_dir": folder})
            self.log_emitted.emit(f"Folder terima LocalSend diubah ke: {folder}")

    def _open_save_dir(self):
        os.makedirs(self.service.save_dir, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.service.save_dir))

    def _apply_firewall(self):
        if self._fw_worker and self._fw_worker.isRunning():
            return
        self._set_progress_state("running")
        self.prog_lbl.setText("Mengonfigurasi izin Firewall LocalSend...")
        self._fw_worker = FirewallWorker()
        self._fw_worker.done.connect(self._on_fw_done)
        self._fw_worker.start()

    def _on_fw_done(self, ok: bool, msg: str):
        self._set_progress_state("ok" if ok else "error")
        self.prog_lbl.setText(msg)
        self.log_emitted.emit(msg)

    def _pick_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Pilih File untuk Dikirim")
        if files:
            self._selected_paths.extend(p for p in files if p not in self._selected_paths)
            self._update_selection_label()

    def _pick_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Pilih Folder untuk Dikirim")
        if folder and folder not in self._selected_paths:
            self._selected_paths.append(folder)
            self._update_selection_label()

    def _clear_selection(self):
        self._selected_paths = []
        self._update_selection_label()

    def _update_selection_label(self):
        if not self._selected_paths:
            self.sel_lbl.setText("Belum ada file atau folder dipilih.")
            return
        names = [os.path.basename(p.rstrip("\\/")) for p in self._selected_paths]
        preview = ", ".join(names[:3])
        if len(names) > 3:
            preview += f", +{len(names) - 3} lainnya"
        self.sel_lbl.setText(f"{len(names)} item siap dikirim: {preview}")

    def _on_devices_updated(self, devices: list):
        self._devices = devices
        self._render_device_cards()
        if self._service_active and not self._is_sending:
            self.status_changed.emit("on", f"LocalSend aktif ({len(devices)} perangkat)")

    def _render_device_cards(self):
        _clear_layout(self.devices_layout)
        if not self._devices:
            card = QFrame()
            card.setObjectName("Card")
            lay = QVBoxLayout(card)
            lay.setContentsMargins(12, 10, 12, 10)
            msg = QLabel("Belum ada perangkat LocalSend lain terdeteksi di Wi-Fi yang sama.")
            msg.setObjectName("CardDesc")
            msg.setWordWrap(True)
            lay.addWidget(msg)
            self.devices_layout.addWidget(card)
            return

        for dev in self._devices:
            card = QFrame()
            card.setObjectName("Card")
            row = QHBoxLayout(card)
            row.setContentsMargins(12, 9, 10, 9)
            row.setSpacing(8)

            info = QVBoxLayout()
            info.setSpacing(2)
            t = QLabel(dev.get("alias", dev.get("ip", "Perangkat")))
            t.setObjectName("CardTitle")
            d = QLabel(f"{dev.get('device_model', '-')} • {dev.get('ip')}:{dev.get('port')}")
            d.setObjectName("CardDesc")
            d.setWordWrap(True)
            info.addWidget(t)
            info.addWidget(d)

            proto_badge = QLabel(str(dev.get("protocol", "http")).upper())
            proto_badge.setStyleSheet(_badge_style("#0284C7", self._theme))

            send_btn = QPushButton(tr("localsend_send", self._lang))
            send_btn.setObjectName("PrimaryBtn")
            send_btn.setEnabled(not self._is_sending)
            send_btn.clicked.connect(lambda _=False, target=dev: self._send_to_device(target))

            row.addLayout(info, 1)
            row.addWidget(proto_badge)
            row.addWidget(send_btn)
            self.devices_layout.addWidget(card)

    def _send_to_device(self, device: dict):
        if not self._selected_paths:
            self._pick_files()
            if not self._selected_paths:
                return
        self._is_sending = True
        self._set_progress_state("running")
        self.cancel_btn.show()
        self.progress_bar.setValue(0)
        self._render_device_cards()
        self.status_changed.emit("busy", f"Mengirim file ke {device.get('alias', '-')}")
        self.service.send_paths_async(device, list(self._selected_paths))

    def _on_transfer_progress(self, direction: str, pct: float, label: str):
        self._set_progress_state("running" if pct < 1.0 else "ok")
        self.progress_bar.setValue(int(max(0.0, min(1.0, pct)) * 100))
        self.prog_lbl.setText(label)
        if pct < 1.0:
            self.status_changed.emit("busy", label)

    def _on_incoming_request(self, req: dict):
        dlg = IncomingTransferDialog(req, self._theme, self)
        accepted = bool(dlg.exec())
        self.service.respond_incoming(req["session_id"], accepted)

    def _on_file_received(self, sender_alias: str, dest_path: str):
        self._set_progress_state("ok")
        self.progress_bar.setValue(100)
        self.prog_lbl.setText(f"Diterima dari {sender_alias}: {os.path.basename(dest_path)}")
        if self._service_active and not self._is_sending:
            self.status_changed.emit("on", f"LocalSend aktif ({len(self._devices)} perangkat)")

    def _on_receive_failed(self, msg: str):
        self._set_progress_state("error")
        self.prog_lbl.setText(msg)
        if self._service_active and not self._is_sending:
            self.status_changed.emit("on", f"LocalSend aktif ({len(self._devices)} perangkat)")

    def _on_transfer_finished(self, ok: bool, msg: str):
        self._is_sending = False
        self.cancel_btn.hide()
        self._set_progress_state("ok" if ok else "error")
        self.prog_lbl.setText(msg)
        self.log_emitted.emit(msg)
        if ok:
            self.progress_bar.setValue(100)
        self._render_device_cards()
        if self._service_active:
            self.status_changed.emit("on", f"LocalSend aktif ({len(self._devices)} perangkat)")

    def _on_service_log(self, msg: str):
        self.log_emitted.emit(msg)

