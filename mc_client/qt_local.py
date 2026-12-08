"""Drive the existing console and controls from the local Java process."""

import codecs
import subprocess
from pathlib import Path

from PySide6.QtCore import QObject, QProcess
from PySide6.QtWidgets import QMessageBox

from .host_tools import host_command
from .local_files import LocalFiles
from .neoforge import java21, java_arguments


class LocalConnection(QObject):
    def __init__(self, window, profile):
        super().__init__(window)
        self.window = window
        self.root = Path(profile.directory)
        self.profile = profile
        self.decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self.log_prefix = ""
        self.stopping = False
        self.process = QProcess(self)
        self.process.setWorkingDirectory(str(self.root))
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.readyReadStandardOutput.connect(self.read_log)
        self.process.stateChanged.connect(self.update_controls)
        self.process.finished.connect(self.finished)
        self.process.errorOccurred.connect(self.process_error)
        window.send.clicked.connect(self.send)
        window.command.returnPressed.connect(self.send)
        for action, button in window.server_buttons.items():
            button.clicked.connect(lambda checked=False, name=action: self.run(name))
        window.connection_button.hide()
        try:
            files = LocalFiles(profile.directory)
            window.files.attach(files.session, files=files)
        except (OSError, ValueError) as error:
            window.files.set_status("Ошибка", str(error))
        self.update_controls()

    def update_controls(self):
        running = self.process.state() == QProcess.ProcessState.Running
        stopped = self.process.state() == QProcess.ProcessState.NotRunning
        available = running and not self.stopping
        window = self.window
        window.ssh_status.setText(f"●  Локально · {self.profile.game}")
        window.ssh_status.setToolTip(str(self.root))
        window.ssh_status.setStyleSheet("color: #55e5ca")
        window.send.setEnabled(available)
        window.command.setEnabled(available)
        window.set_quick_available(available)
        window.server_buttons["start"].setEnabled(stopped)
        for action in ("stop", "restart", "players"):
            window.server_buttons[action].setEnabled(available)

    def run(self, action, command=None):
        if action == "start":
            try:
                self.decoder.reset()
                program, *args = host_command(java21(), *java_arguments(self.root), directory=self.root)
                self.process.start(program, args)
            except (OSError, RuntimeError, subprocess.SubprocessError) as error:
                QMessageBox.warning(self.window, "Запуск сервера", str(error))
        elif action in ("stop", "restart"):
            self.stopping = action
            self.write("stop")
            self.update_controls()
        elif action == "players":
            self.write("list")
        elif action == "command":
            self.write(command)

    def write(self, text):
        if text and self.process.state() == QProcess.ProcessState.Running:
            self.process.write((text.removeprefix("/") + "\n").encode("utf-8"))

    def send(self):
        command = self.window.command
        text = command.toPlainText().strip()
        if text:
            self.write(text)
            command.remember(text)
            command.clear()

    def read_log(self, final=False):
        text = self.decoder.decode(bytes(self.process.readAllStandardOutput()), final=final)
        if text:
            self.log_prefix = self.window.append_server_log(text, self.log_prefix)

    def finished(self, code, status):
        self.read_log(final=True)
        restart = self.stopping == "restart"
        self.stopping = False
        self.log_prefix = ""
        self.window.refresh_tree()
        if restart and code == 0:
            self.run("start")
        self.update_controls()

    def process_error(self, error):
        self.window.write_log_parts(((f"[Клиент] {self.process.errorString()}\n", "#f48771"),))

    def can_close(self):
        if self.process.state() == QProcess.ProcessState.NotRunning:
            return True
        if not self.stopping:
            self.run("stop")
        QMessageBox.information(self.window, "Minecraft", "Сервер сохраняет мир. Закройте окно после остановки.")
        return False

    def close(self):
        pass
