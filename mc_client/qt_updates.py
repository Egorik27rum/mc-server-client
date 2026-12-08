"""Qt controls for the Windows installer update."""

import subprocess
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QMessageBox

from .updates import download_setup, installed_client, latest_release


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
