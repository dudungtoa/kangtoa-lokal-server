import os
import sys
from PySide6.QtCore import Qt, QRectF, QTimer
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from core.config_manager import load_config, load_version_info, save_config
from core.ping_monitor import PingWorker
from core.updater import UpdateChecker
from ui.help_drawer import OnboardingDialog
from ui.main_window import MainWindow
from ui.pill_window import PillWindow


def get_app_icon() -> QIcon:
    logo_path = os.path.join("assets", "logo-kangtoa.png")
    pix = QPixmap(64, 64)
    pix.fill(QColor(0, 0, 0, 0))
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setRenderHint(QPainter.SmoothPixmapTransform)

    if os.path.exists(logo_path):
        path = QPainterPath()
        path.addEllipse(QRectF(0, 0, 64, 64))
        painter.setClipPath(path)
        src = QPixmap(logo_path).scaled(64, 64, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        painter.drawPixmap(0, 0, src)
    else:
        painter.setBrush(QColor("#2AABEE"))
        painter.setPen(QColor("#FFFFFF"))
        painter.drawRoundedRect(4, 4, 56, 56, 14, 14)
        painter.drawText(pix.rect(), Qt.AlignCenter, "KLS")

    painter.end()
    return QIcon(pix)


def run_gui():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app_icon = get_app_icon()
    app.setWindowIcon(app_icon)

    config = load_config()
    version_info = load_version_info()
    current_theme = config.get("theme", "dark")

    main_win = MainWindow(version_info, theme=current_theme, initial_pos=config.get("main_pos"))
    pill_win = PillWindow(theme=current_theme, initial_pos=config.get("pill_pos"))

    def on_theme_changed(new_theme: str):
        pill_win.apply_theme(new_theme)
        cfg = load_config()
        cfg["theme"] = new_theme
        save_config(cfg)

    main_win.theme_changed.connect(on_theme_changed)

    def save_main_pos(pos):
        cfg = load_config()
        cfg["main_pos"] = pos
        save_config(cfg)

    def save_pill_pos(pos):
        cfg = load_config()
        cfg["pill_pos"] = pos
        save_config(cfg)

    main_win.position_changed.connect(save_main_pos)
    pill_win.position_changed.connect(save_pill_pos)

    def to_pill_mode():
        main_win.hide()
        pill_win.show()

    def to_normal_mode():
        pill_win.hide()
        main_win.show()
        main_win.raise_()
        main_win.activateWindow()

    main_win.minimize_pill_requested.connect(to_pill_mode)
    pill_win.expand_requested.connect(to_normal_mode)

    tray = QSystemTrayIcon(app_icon, app)
    tray_menu = QMenu()

    act_normal = QAction("Buka Mode Normal", app)
    act_normal.triggered.connect(to_normal_mode)

    act_pill = QAction("Buka Mode Minimalis (Pill)", app)
    act_pill.triggered.connect(to_pill_mode)

    ping_worker = PingWorker(
        target=config.get("ping_target", "1.1.1.1"),
        interval=config.get("ping_interval_sec", 3)
    )

    def quit_app():
        ping_worker.stop()
        tray.hide()
        app.quit()

    act_quit = QAction("Keluar dari KLS", app)
    act_quit.triggered.connect(quit_app)

    tray_menu.addAction(act_normal)
    tray_menu.addAction(act_pill)
    tray_menu.addSeparator()
    tray_menu.addAction(act_quit)

    tray.setContextMenu(tray_menu)
    tray.setToolTip("KLS - KangToa Lokal Server")
    tray.activated.connect(lambda reason: to_normal_mode() if reason == QSystemTrayIcon.DoubleClick else None)
    tray.show()

    main_win.minimize_tray_requested.connect(main_win.hide)
    pill_win.minimize_tray_requested.connect(pill_win.hide)

    ping_worker.ping_updated.connect(main_win.update_ping)
    ping_worker.ping_updated.connect(pill_win.update_ping)
    ping_worker.start()

    main_win.show()

    if config.get("first_run", True):
        OnboardingDialog(theme=current_theme, parent=main_win).exec()
        cfg = load_config()
        cfg["first_run"] = False
        save_config(cfg)

    updater = UpdateChecker(version_info)
    updater.update_available.connect(main_win.prompt_update)
    QTimer.singleShot(3000, updater.start)

    sys.exit(app.exec())


if __name__ == "__main__":
    if "--bridge" in sys.argv:
        print("Mode VPS Bridge akan tersedia pada Fase 4.")
    else:
        run_gui()