"""First-run setup and the local NeoForge console."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess

from PySide6.QtCore import QProcess, QTimer
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QLabel,
    QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QSpinBox,
)

from .neoforge import install, java21, java_arguments, versions
from .profile import Profile, game_address, save_profile
from .sftp_files import ServerFiles
from .ssh import SshSession


def check_remote(profile):
    session = SshSession(profile.host, port=profile.port, directory=profile.directory,
                         identity=profile.identity)
    try:
        ServerFiles(session).list("")
        session.send("status")
    except FileNotFoundError as error:
        raise RuntimeError("Установите клиент OpenSSH и добавьте ssh в PATH.") from error
    finally:
        session.close()


class Setup(QDialog):
    def __init__(self, parent=None, profile=None):
        super().__init__(parent)
        self.setWindowTitle("Настройка Minecraft Server Client")
        self.resize(650, 400)
        self.profile = None
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.pending = None
        self.form = QFormLayout(self)
        self.mode = QComboBox()
        self.mode.addItems(["Локальный сервер", "Удалённый · домен", "Удалённый · IP или имя хоста", "Удалённый · Termux"])
        self.form.addRow("Сценарий", self.mode)
        self.help = QLabel(wordWrap=True)
        self.help.setOpenExternalLinks(True)
        self.form.addRow(self.help)
        self.directory = QLineEdit()
        self.form.addRow("Каталог сервера", self.directory)
        self.browse = QPushButton("Выбрать пустой каталог")
        self.browse.clicked.connect(self.choose_directory)
        self.form.addRow(self.browse)
        self.host = QLineEdit()
        self.form.addRow("SSH · пользователь@хост", self.host)
        self.port = QSpinBox(minimum=1, maximum=65535, value=22)
        self.form.addRow("Порт SSH", self.port)
        self.identity = QLineEdit(placeholderText="Путь к ключу или оставьте пустым для OpenSSH")
        self.form.addRow("Приватный ключ SSH", self.identity)
        self.key_browse = QPushButton("Выбрать файл ключа")
        self.key_browse.clicked.connect(self.choose_key)
        self.form.addRow(self.key_browse)
        self.game = QLineEdit()
        self.game.setPlaceholderText("Например play.example.org:25565")
        self.form.addRow("Адрес Minecraft", self.game)
        self.version = QComboBox()
        self.form.addRow("NeoForge для Minecraft 1.21.1", self.version)
        self.load = QPushButton("Загрузить версии")
        self.load.clicked.connect(lambda: self.work(versions, self.set_versions))
        self.form.addRow(self.load)
        self.eula = QCheckBox("Принимаю Minecraft EULA")
        self.form.addRow(self.eula)
        self.submit = QPushButton()
        self.submit.clicked.connect(self.apply)
        self.form.addRow(self.submit)
        self.timer = QTimer(self, interval=100)
        self.timer.timeout.connect(self.poll)
        self.mode.currentIndexChanged.connect(self.update_mode)
        self.update_mode()
        if profile and profile.mode == "remote":
            self.mode.setCurrentIndex(1)
            self.directory.setText(profile.directory)
            self.host.setText(profile.host)
            self.port.setValue(profile.port)
            self.game.setText(profile.game)
            self.identity.setText(profile.identity)

    def update_mode(self):
        index = self.mode.currentIndex()
        local = index == 0
        self.port.setValue(8022 if index == 3 else 22)
        self.host.setPlaceholderText(("admin@server.example.org", "admin@192.168.1.50", "u0_a123@192.168.1.50")[max(0, index - 1)])
        self.directory.setPlaceholderText("Пустой каталог" if local else "/абсолютный/путь/к/серверу")
        for field in (self.browse, self.version, self.load, self.eula):
            self.form.setRowVisible(field, local)
        for field in (self.host, self.port, self.game, self.identity, self.key_browse):
            self.form.setRowVisible(field, not local)
        if local:
            self.help.setText('Установите Java 21. Выберите версию и прочитайте <a href="https://www.minecraft.net/eula">Minecraft EULA</a>.')
        else:
            platform = (
                "В Termux установите openssh, Java 21, bash и tmux, запустите sshd, узнайте имя через whoami."
                if index == 3 else
                "На сервере установите Java 21, bash, tmux и OpenSSH Server, включите sshd и подсистему SFTP."
            )
            self.help.setText(
                platform + ' Добавьте публичный ключ в ~/.ssh/authorized_keys. Один раз подключитесь '
                'системным ssh -p ПОРТ пользователь@хост и сверьте отпечаток ключа сервера. '
                'В каталоге сервера запустите официальный <a href="https://neoforged.net/">'
                'установщик NeoForge</a> командой java -jar installer.jar --installServer. '
                'Примите EULA в eula.txt. Скачайте <a href="https://github.com/Egorik27rum/mc-server-client/raw/refs/tags/v1.1.0/serverctl.sh">'
                'serverctl.sh</a> в тот же каталог и создайте start.sh с командой bash ./run.sh "$@". '
                'Укажите абсолютный путь из pwd и игровой адрес, если он отличается от SSH.'
            )
        self.submit.setText("Установить NeoForge" if local else "Проверить SSH/SFTP и сохранить")

    def choose_directory(self):
        path = QFileDialog.getExistingDirectory(self, "Каталог сервера", self.directory.text())
        if path:
            self.directory.setText(path)

    def choose_key(self):
        path, _ = QFileDialog.getOpenFileName(self, "Приватный ключ SSH", str(Path.home() / ".ssh"))
        if path:
            self.identity.setText(path)

    def set_versions(self, values):
        self.version.clear()
        self.version.addItems(values)

    def apply(self):
        try:
            directory = self.directory.text().strip()
            if self.mode.currentIndex() == 0:
                if not directory or not self.version.currentText() or not self.eula.isChecked():
                    raise ValueError("Выберите каталог и версию NeoForge, затем примите EULA.")
                directory = str(Path(directory).resolve(strict=True))
                profile = Profile("local", directory, "localhost:25565")
                version = self.version.currentText()
                self.work(lambda: install(directory, version), lambda _: self.finish(profile))
            else:
                host = self.host.text().strip()
                profile = Profile("remote", directory, self.game.text().strip() or game_address(host),
                                  host, self.port.value(), self.identity.text().strip())
                if profile.identity and not Path(profile.identity).is_file():
                    raise ValueError("Файл приватного ключа SSH не найден.")
                self.work(lambda: check_remote(profile), lambda _: self.finish(profile))
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Настройка сервера", str(error))

    def work(self, operation, done):
        self.pending = self.executor.submit(operation), done
        self.setEnabled(False)
        self.timer.start()

    def poll(self):
        future, done = self.pending
        if not future.done():
            return
        self.pending = None
        self.timer.stop()
        self.setEnabled(True)
        try:
            done(future.result())
        except Exception as error:
            QMessageBox.warning(self, "Настройка сервера", str(error))

    def reject(self):
        if self.pending is None:
            super().reject()

    def finish(self, profile):
        save_profile(profile)
        self.profile = profile
        self.accept()


class LocalServer(QDialog):
    def __init__(self, profile):
        super().__init__()
        self.setWindowTitle("Minecraft Server Client · локальный сервер")
        self.resize(800, 560)
        self.root = Path(profile.directory)
        form = QFormLayout(self)
        address = QLineEdit(profile.game, readOnly=True)
        form.addRow("Адрес Minecraft на этом компьютере", address)
        form.addRow("Каталог", QLabel(str(self.root)))
        self.log = QPlainTextEdit(readOnly=True, maximumBlockCount=5000)
        form.addRow(self.log)
        self.command = QLineEdit(placeholderText="Команда Minecraft")
        self.command.returnPressed.connect(self.send)
        form.addRow(self.command)
        self.start = QPushButton("Запустить")
        self.start.clicked.connect(self.launch)
        form.addRow(self.start)
        self.stop = QPushButton("Остановить")
        self.stop.clicked.connect(self.stop_server)
        form.addRow(self.stop)
        self.process = QProcess(self)
        self.process.setWorkingDirectory(str(self.root))
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.readyReadStandardOutput.connect(self.read_log)
        self.process.stateChanged.connect(self.update_controls)
        self.process.errorOccurred.connect(lambda _: self.log.appendPlainText(self.process.errorString()))
        self.update_controls()

    def update_controls(self):
        running = self.process.state() != QProcess.ProcessState.NotRunning
        self.start.setEnabled(not running)
        self.stop.setEnabled(running)
        self.command.setEnabled(running)

    def launch(self):
        try:
            self.process.start(java21(), java_arguments(self.root))
        except (OSError, RuntimeError, subprocess.SubprocessError) as error:
            QMessageBox.warning(self, "Запуск сервера", str(error))

    def read_log(self):
        self.log.moveCursor(self.log.textCursor().MoveOperation.End)
        self.log.insertPlainText(bytes(self.process.readAllStandardOutput()).decode("utf-8", "replace"))

    def send(self):
        self.process.write((self.command.text().removeprefix("/") + "\n").encode())
        self.command.clear()

    def stop_server(self):
        self.process.write(b"stop\n")

    def reject(self):
        if self.process.state() != QProcess.ProcessState.NotRunning:
            self.stop_server()
            QMessageBox.information(self, "Minecraft", "Сервер сохраняет мир. Закройте окно после остановки.")
            return
        super().reject()
