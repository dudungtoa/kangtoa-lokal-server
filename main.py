import ctypes
import os
import sys
from PySide6.QtCore import Qt, QRectF, QTimer
from PySide6.QtGui import QAction, QColor, QGuiApplication, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from core.config_manager import load_config, load_version_info, save_config
from core.icon_helper import ensure_transparent_icons
from core.ping_monitor import PingWorker
from core.printer_manager import disable_multiple_host_sharing
from core.single_instance import SingleInstanceGuard
from core.updater import UpdateChecker
from ui.help_drawer import OnboardingDialog
from ui.main_window import MainWindow
from ui.pill_window import PillWindow
from ui.toast import show_toast

APP_DISPLAY_NAME = "KLS - KangToa Lokal Server"
APP_USER_MODEL_ID = "KangToa.KLS.LokalServer.v02"


def _bring_window_to_front(win):
    """Memastikan jendela benar-benar muncul di depan layar (termasuk di Windows)."""
    screen = QGuiApplication.primaryScreen()
    if screen:
        geo = screen.availableGeometry()
        x = max(geo.left(), min(win.x(), geo.right() - win.width()))
        y = max(geo.top(), min(win.y(), geo.bottom() - win.height()))
        if x != win.x() or y != win.y():
            win.move(x, y)

    win.setWindowState((win.windowState() & ~Qt.WindowMinimized) | Qt.WindowActive)
    win.showNormal()
    win.show()
    win.raise_()
    win.activateWindow()

    if os.name == "nt":
        try:
            hwnd = int(win.winId())
            user32 = ctypes.windll.user32
            SW_RESTORE = 9
            HWND_TOPMOST = -1
            HWND_NOTOPMOST = -2
            SWP_NOMOVE = 0x0002
            SWP_NOSIZE = 0x0001
            SWP_SHOWWINDOW = 0x0040
            user32.ShowWindow(hwnd, SW_RESTORE)
            user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
            user32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
            user32.SetForegroundWindow(hwnd)
        except Exception:
            pass


def _build_logo_pixmap(size: int) -> QPixmap:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    logo_path = os.path.join(base_dir, "assets", "logo-kangtoa.png")
    pix = QPixmap(size, size)
    pix.fill(QColor(0, 0, 0, 0))
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setRenderHint(QPainter.SmoothPixmapTransform)

    if os.path.exists(logo_path):
        path = QPainterPath()
        path.addEllipse(QRectF(0, 0, size, size))
        painter.setClipPath(path)
        src = QPixmap(logo_path).scaled(
            size, size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
        )
        painter.drawPixmap(0, 0, src)
    else:
        painter.setBrush(QColor("#2AABEE"))
        painter.setPen(QColor("#FFFFFF"))
        painter.drawRoundedRect(
            QRectF(size * 0.06, size * 0.06, size * 0.88, size * 0.88),
            size * 0.22,
            size * 0.22,
        )
        painter.drawText(pix.rect(), Qt.AlignCenter, "KLS")

    painter.end()
    return pix


def get_app_icon() -> QIcon:
    icon = QIcon()
    for sz in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(_build_logo_pixmap(sz))
    return icon


def run_gui():
    if os.name == "nt":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
        except Exception:
            pass

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName(APP_DISPLAY_NAME)
    app.setApplicationDisplayName(APP_DISPLAY_NAME)

    single_instance = SingleInstanceGuard(parent=app)
    wait_sec = 4.0 if "--relaunch" in sys.argv else 0.0
    if not single_instance.acquire(wait_for_release_sec=wait_sec, message="SHOW_NORMAL"):
        # Instance KLS lain sudah aktif dan baru saja menerima perintah tampilkan Mode Normal
        sys.exit(0)

    app_icon = get_app_icon()
    app.setWindowIcon(app_icon)

    config = load_config()
    version_info = load_version_info()
    current_theme = config.get("theme", "dark")
    theme_state = {"theme": current_theme}

    main_win = MainWindow(
        version_info,
        config=config,
        theme=current_theme,
        initial_pos=config.get("main_pos"),
        check_leftover_shares=("--relaunch" not in sys.argv),
    )
    main_win.setWindowTitle(APP_DISPLAY_NAME)
    main_win.setWindowIcon(app_icon)

    pill_win = PillWindow(theme=current_theme, initial_pos=config.get("pill_pos"))
    pill_win.setWindowTitle(APP_DISPLAY_NAME)
    pill_win.setWindowIcon(app_icon)

    def update_config_values(updates: dict):
        cfg = load_config()
        cfg.update(updates)
        save_config(cfg)

    def on_theme_changed(new_theme: str):
        theme_state["theme"] = new_theme
        pill_win.apply_theme(new_theme)
        update_config_values({"theme": new_theme})

    main_win.theme_changed.connect(on_theme_changed)
    main_win.config_update_requested.connect(update_config_values)
    main_win.position_changed.connect(lambda pos: update_config_values({"main_pos": pos}))
    pill_win.position_changed.connect(lambda pos: update_config_values({"pill_pos": pos}))

    main_win.printer_status_changed.connect(pill_win.update_printer_status)
    main_win.localsend_status_changed.connect(pill_win.update_localsend_status)

    def to_pill_mode():
        main_win.hide()
        pill_win.show()

    def to_normal_mode(tab_index: int = None):
        pill_win.hide()
        if tab_index is not None:
            main_win.switch_tab(tab_index)
        _bring_window_to_front(main_win)

    def on_second_instance_activated(_cmd: str):
        was_hidden = (not main_win.isVisible()) or main_win.isMinimized() or pill_win.isVisible()
        to_normal_mode(None)
        if was_hidden:
            msg = "KLS sedang aktif di latar belakang. Membuka kembali jendela Mode Normal."
        else:
            msg = "KLS sudah berjalan di perangkat ini. Menampilkan jendela yang aktif."
        main_win.append_log(f"[SingleInstance] {msg}")
        show_toast(
            "KLS Sedang Berjalan",
            msg,
            accent="#2AABEE",
            theme=theme_state["theme"],
            duration_ms=5000,
        )

    single_instance.activation_requested.connect(on_second_instance_activated)

    main_win.minimize_pill_requested.connect(to_pill_mode)
    pill_win.expand_requested.connect(lambda: to_normal_mode(None))
    pill_win.open_tab_requested.connect(to_normal_mode)

    tray = QSystemTrayIcon(app_icon, app)
    tray_menu = QMenu()

    act_normal = QAction("Buka Mode Normal", app)
    act_normal.triggered.connect(lambda: to_normal_mode(None))

    act_printer = QAction("Sharing Printer", app)
    act_printer.triggered.connect(lambda: to_normal_mode(2))

    act_localsend = QAction("Transfer File (LocalSend)", app)
    act_localsend.triggered.connect(lambda: to_normal_mode(3))

    act_pill = QAction("Buka Mode Minimalis (Pill)", app)
    act_pill.triggered.connect(to_pill_mode)

    ping_worker = PingWorker(
        target=config.get("ping_target", "1.1.1.1"),
        interval=config.get("ping_interval_sec", 3),
    )
    updater = UpdateChecker(version_info)
    cleanup_state = {"done": False, "skip_unshare": False, "unshare_done": False}

    def perform_auto_unshare_on_exit():
        if cleanup_state["skip_unshare"] or cleanup_state["unshare_done"]:
            return
        if getattr(main_win, "_is_relaunching", False):
            return
        cleanup_state["unshare_done"] = True
        cfg = load_config()
        if not bool(cfg.get("auto_unshare_on_exit", True)):
            return
        active_shared = main_win.printer_page.get_active_shared_printers()
        if not active_shared:
            active_shared = list(cfg.get("last_shared_printers") or [])
        if not active_shared:
            return
        res = disable_multiple_host_sharing(active_shared)
        failed_names = [n for n, _ in (res.get("failed") or [])]
        update_config_values({"last_shared_printers": failed_names})

    def cleanup_all():
        if cleanup_state["done"]:
            return
        cleanup_state["done"] = True
        perform_auto_unshare_on_exit()
        single_instance.release()
        ping_worker.stop()
        if updater.isRunning():
            updater.wait(1500)
        main_win.stop_background_services()
        tray.hide()

    def quit_app():
        cleanup_all()
        app.quit()

    _orig_close_event = main_win.closeEvent

    def _main_close_event(event):
        if not getattr(main_win, "_is_relaunching", False):
            cleanup_all()
            _orig_close_event(event)
            app.quit()
            return
        _orig_close_event(event)

    main_win.closeEvent = _main_close_event

    def relaunch_as_admin():
        if os.name != "nt":
            return
        script = os.path.abspath(sys.argv[0])
        work_dir = os.path.dirname(script) or os.getcwd()
        py_exec = sys.executable
        if py_exec.lower().endswith("python.exe"):
            pyw = os.path.join(os.path.dirname(py_exec), "pythonw.exe")
            if os.path.exists(pyw):
                py_exec = pyw
        ret = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", py_exec, f'"{script}" --relaunch --tab-printer', work_dir, 1
        )
        if ret > 32:
            cleanup_state["skip_unshare"] = True
            quit_app()
        else:
            main_win.append_log("Permintaan akses Administrator dibatalkan.")

    main_win.relaunch_admin_requested.connect(relaunch_as_admin)
    app.aboutToQuit.connect(cleanup_all)

    act_quit = QAction("Keluar dari KLS", app)
    act_quit.triggered.connect(quit_app)

    tray_menu.addAction(act_normal)
    tray_menu.addAction(act_printer)
    tray_menu.addAction(act_localsend)
    tray_menu.addAction(act_pill)
    tray_menu.addSeparator()
    tray_menu.addAction(act_quit)

    tray.setContextMenu(tray_menu)
    tray.setToolTip(APP_DISPLAY_NAME)
    tray.activated.connect(
        lambda reason: to_normal_mode(None) if reason == QSystemTrayIcon.DoubleClick else None
    )
    tray.show()

    main_win.minimize_tray_requested.connect(main_win.hide)
    pill_win.minimize_tray_requested.connect(pill_win.hide)

    ping_worker.ping_updated.connect(main_win.update_ping)
    ping_worker.ping_updated.connect(pill_win.update_ping)
    ping_worker.start()

    main_win.show()
    if "--tab-printer" in sys.argv:
        main_win.switch_tab(2)
    main_win.start_phase2_services()

    if config.get("first_run", True):
        OnboardingDialog(theme=current_theme, parent=main_win).exec()
        update_config_values({"first_run": False})

    main_win.show_whats_new_if_needed()

    updater.update_available.connect(main_win.prompt_update)
    QTimer.singleShot(3000, updater.start)

    sys.exit(app.exec())


if __name__ == "__main__":
    try:
        ensure_transparent_icons()
    except Exception:
        pass
    if "--bridge" in sys.argv:
        print("Mode VPS Bridge akan tersedia pada Fase 4.")
    else:
        run_gui()