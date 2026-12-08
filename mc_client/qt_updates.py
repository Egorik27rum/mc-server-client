"""Qt controls for the Windows installer update."""

import os
from pathlib import Path
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QObject, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMessageBox

from .updates import (
    APPIMAGE, FLATPAK, REPOSITORY, download_setup, install_flatpak_update,
    installed_client, latest_release, linux_version, replace_appimage,
)


class UpdateCheck(QObject):
    def __init__(self, window, button):
        super().__init__(window)
        self.window = window
        self.button = button
        self.installing = False
        self.job = None
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="update")
        self.timer = QTimer(self, interval=100)
        self.timer.timeout.connect(self.finish)
        button.clicked.connect(self.check)
        window.destroyed.connect(lambda: self.executor.shutdown(wait=False, cancel_futures=True))

    def submit(self, operation, *args, done):
        self.button.setEnabled(False)
        self.job = self.executor.submit(operation, *args), done
        self.timer.start()

    def check(self):
        if sys.platform.startswith("linux"):
            version = linux_version()
            image = os.environ.get("APPIMAGE")
            if version and image:
                self.submit(latest_release, version, APPIMAGE,
                            done=lambda release: self.offer_appimage(Path(image), release))
            elif version and Path("/.flatpak-info").is_file():
                self.submit(latest_release, version, FLATPAK, done=self.offer_flatpak)
            else:
                QDesktopServices.openUrl(QUrl(f"https://github.com/{REPOSITORY}/releases/latest"))
            return
        installation = installed_client()
        if installation is None:
            QMessageBox.information(self.window, "Обновление", "Откройте клиент, установленный официальным Setup.")
            return
        directory, current = installation
        self.submit(latest_release, current, done=lambda release: self.offer(directory, release))

    def finish(self):
        future, done = self.job
        if not future.done():
            return
        self.timer.stop()
        self.job = None
        self.button.setEnabled(True)
        try:
            done(future.result())
        except (OSError, ValueError, KeyError) as error:
            QMessageBox.warning(self.window, "Обновление", str(error))

    def offer_flatpak(self, release):
        if release is None:
            QMessageBox.information(self.window, "Обновление", "Установлена актуальная версия.")
            return
        tag, url, digest, size = release
        if QMessageBox.question(self.window, "Обновление", f"Обновить Flatpak до {tag}?") == QMessageBox.StandardButton.Yes:
            self.submit(install_flatpak_update, url, digest, size, done=lambda _: QMessageBox.information(
                self.window, "Обновление", "Flatpak обновлён. Перезапустите клиент."))

    def offer_appimage(self, path, release):
        if release is None:
            QMessageBox.information(self.window, "Обновление", "Установлена актуальная версия.")
            return
        tag, url, digest, size = release
        if QMessageBox.question(self.window, "Обновление", f"Обновить AppImage до {tag}?") == QMessageBox.StandardButton.Yes:
            self.submit(replace_appimage, path, url, digest, size, done=lambda _: QMessageBox.information(
                self.window, "Обновление", "AppImage обновлён. Перезапустите клиент."))

    def offer(self, directory, release):
        if release is None:
            QMessageBox.information(self.window, "Обновление", "Установлена актуальная версия.")
            return
        tag, url, digest, size = release
        if QMessageBox.question(self.window, "Обновление", f"Скачать и установить {tag}?") == QMessageBox.StandardButton.Yes:
            self.submit(download_setup, url, digest, size, done=lambda setup: self.install(directory, setup))

    def install(self, directory, setup):
        try:
            if self.window.can_close():
                subprocess.Popen([str(setup), f"/DIR={directory}", "/CLOSEAPPLICATIONS"])
                self.installing = True
                self.window.close()
                return
        except OSError:
            setup.unlink(missing_ok=True)
            raise
        setup.unlink(missing_ok=True)
