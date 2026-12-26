"""Bootstrap aplikasi WedPick (lintas platform Windows & macOS)."""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from wedpick.config.constants import APP_DOMAIN, APP_NAME, APP_ORG, APP_VERSION
from wedpick.config.settings import AppSettings
from wedpick.ui.icons import load_app_logo_icon
from wedpick.ui.main_window import MainWindow
from wedpick.ui.theme import ThemeManager


def create_application(
    argv: list[str] | None = None,
    settings: AppSettings | None = None,
) -> tuple[QApplication, MainWindow]:
    """Membuat QApplication dan MainWindow WedPick yang sudah dikonfigurasi."""
    app = QApplication.instance()
    if app is None:
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )
        app = QApplication(argv if argv is not None else sys.argv)
    assert isinstance(app, QApplication)

    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_ORG)
    app.setOrganizationDomain(APP_DOMAIN)
    app.setApplicationVersion(APP_VERSION)
    app.setStyle("Fusion")
    app.setWindowIcon(load_app_logo_icon(size=64))

    app_settings = settings if settings is not None else AppSettings()
    theme_manager = ThemeManager(app, initial_theme=app_settings.theme)
    window = MainWindow(theme_manager=theme_manager, settings=app_settings)
    return app, window


def run(argv: list[str] | None = None) -> int:
    """Menjalankan loop utama aplikasi WedPick."""
    app, window = create_application(argv)
    window.show()
    return app.exec()
