"""Assistant panel in the existing Qt editor area."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event

from PySide6.QtCore import QSettings, Qt, QTimer
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget,
)

from .assistant import READ, WRITE, ask, permission, validate


class Assistant(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.settings = QSettings("Minecraft Server Client", "Assistant")
        self.key = ""
        self.history = []
        self.snapshots = {}
        self.scope = None
        self.job = None
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="assistant")
        self.timer = QTimer(self, interval=80)
        self.timer.timeout.connect(self.poll)
        self.timer.start()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 8, 16, 12)
        top = QHBoxLayout()
        self.provider = QComboBox()
        for name, value in (("Codex CLI", "codex"), ("Claude Code", "claude"),
                            ("OpenAI API", "api"), ("Приложение Codex", "app")):
            self.provider.addItem(name, value)
        self.provider.setCurrentIndex(max(0, self.provider.findData(self.settings.value("provider", "codex"))))
        self.provider.currentIndexChanged.connect(self.provider_changed)
        top.addWidget(self.provider)
        self.mode = QComboBox()
        for name, value in (("С подтверждением", "confirm"), ("Только чтение", "read-only"),
                            ("Полный доступ", "full")):
            self.mode.addItem(name, value)
        top.addWidget(self.mode)
        top.addStretch()
        settings = QPushButton("Настройки")
        settings.clicked.connect(self.configure)
        top.addWidget(settings)
        layout.addWidget(QLabel("Ассистент"))
        layout.addLayout(top)
        self.transcript = QPlainTextEdit(readOnly=True)
        self.transcript.setObjectName("assistantTranscript")
        self.transcript.setMaximumBlockCount(1200)
        layout.addWidget(self.transcript, 1)
        bottom = QHBoxLayout()
        self.message = QLineEdit(placeholderText="Сообщение ассистенту Minecraft")
        self.message.returnPressed.connect(self.submit)
        bottom.addWidget(self.message, 1)
        self.send = QPushButton("Отправить")
        self.send.setObjectName("send")
        self.send.clicked.connect(self.submit)
        bottom.addWidget(self.send)
        self.cancel = QPushButton("Отменить")
        self.cancel.clicked.connect(self.cancel_request)
        self.cancel.setEnabled(False)
        bottom.addWidget(self.cancel)
        layout.addLayout(bottom)

    def provider_changed(self):
        self.settings.setValue("provider", self.provider.currentData())
        self.reset()

    def configure(self):
        if self.provider.currentData() == "api":
            dialog = QDialog(self)
            dialog.setWindowTitle("OpenAI API")
            layout = QFormLayout(dialog)
            model = QLineEdit(self.settings.value("model", "gpt-5-mini"))
            key = QLineEdit(self.key, echoMode=QLineEdit.EchoMode.Password)
            layout.addRow("Модель", model)
            layout.addRow("Ключ (до закрытия клиента)", key)
            buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                                       QDialogButtonBox.StandardButton.Cancel)
            buttons.accepted.connect(dialog.accept)
            buttons.rejected.connect(dialog.reject)
            layout.addRow(buttons)
            if dialog.exec():
                self.key = key.text().strip()
                self.settings.setValue("model", model.text().strip())
        else:
            QMessageBox.information(self, "Провайдер",
                                    "Для установленного CLI выполните вход в терминале. "
                                    "Прямое подключение к приложению Codex недоступно.")

    def current_scope(self):
        window = self.window
        connection = window.connection
        return connection, getattr(connection, "session", None), getattr(window.files, "files", None)

    def reset(self):
        self.cancel_request()
        if self.job:
            self.job[1].set()
        self.history.clear()
        self.snapshots.clear()
        self.transcript.clear()

    def post(self, role, content):
        self.history.append({"role": role, "content": content})
        self.history = self.history[-12:]
        title = {"user": "Вы", "assistant": "Ассистент", "tool": "Клиент"}[role]
        self.transcript.appendPlainText(f"{title} · {content}")

    def submit(self):
        message = self.message.text().strip()
        if self.job or not message:
            return
        if self.scope != self.current_scope():
            self.reset()
            self.scope = self.current_scope()
        self.post("user", message)
        self.message.clear()
        flag = Event()
        future = self.executor.submit(ask, self.provider.currentData(), self.key,
                                      self.settings.value("model", "gpt-5-mini"),
                                      self.history.copy(), flag)
        self.set_job(future, flag, "provider")

    def set_job(self, future, flag, kind):
        self.job = (future, flag, kind)
        self.send.setEnabled(False)
        self.cancel.setEnabled(kind == "provider")

    def cancel_request(self):
        if self.job and self.job[2] == "provider" and not self.job[1].is_set():
            future, flag, _ = self.job
            flag.set()
            future.cancel()
            self.post("tool", "Запрос отменён.")

    def poll(self):
        if self.scope != self.current_scope():
            self.reset()
            self.scope = self.current_scope()
            self.message.clear()
        if not self.job or not self.job[0].done():
            return
        future, flag, kind = self.job
        self.job = None
        self.send.setEnabled(True)
        self.cancel.setEnabled(False)
        if flag.is_set():
            return
        try:
            result = future.result()
        except ValueError as error:
            # Provider errors can contain credential material in exception details.
            if kind == "provider" and type(error) is not ValueError:
                self.post("tool", "Провайдер вернул некорректный ответ.")
            else:
                self.post("tool", str(error))
            return
        except Exception:
            self.post("tool", "Ошибка запроса. Проверьте подключение, вход и настройки провайдера."
                      if kind == "provider" else "Операция сервера не выполнена.")
            return
        if kind == "provider":
            self.post("assistant", result["reply"])
            self.apply_result(result, flag)
        else:
            argument, snapshot, output = result
            if snapshot is not None:
                self.snapshots[argument] = snapshot
            self.post("tool", output)

    def apply_result(self, result, flag):
        action, argument, content = (result[name] for name in ("action", "argument", "text"))
        if action == "none":
            return
        mode = self.mode.currentData()
        decision = permission(mode, action)
        if decision == "deny":
            self.post("tool", "Действие заблокировано правилами доступа.")
            return
        scope = self.scope
        if decision == "confirm":
            if not self.confirm_action(action, argument, content):
                self.post("tool", "Пользователь отклонил действие.")
                return
        if (scope != self.current_scope() or flag.is_set() or not self.isVisible()
                or mode != self.mode.currentData()):
            return
        if action not in READ | WRITE:
            self.post("tool", "Неподдерживаемое действие.")
            return
        try:
            validate(action, argument, content)
        except ValueError as error:
            self.post("tool", str(error))
            return
        connection, session, files = scope
        if action == "logs" and (session is not None or files is not None):
            self.post("tool", self.window.output.toPlainText()[-12000:])
        elif action in {"read", "list", "save"} and files is not None:
            snapshot = self.snapshots.get(argument)
            self.set_job(self.executor.submit(self.file_action, files, action, argument, content,
                                              snapshot), flag, "tool")
        elif session is not None and action in {"status", "command", "start", "stop", "restart"}:
            self.set_job(self.executor.submit(self.remote_action, session, action, argument),
                         flag, "tool")
        elif connection is not None and session is None and hasattr(connection, "process") and action in {
            "status", "command", "start", "stop", "restart"
        }:
            if action == "status":
                self.post("tool", connection.process.state().name)
            else:
                button = self.window.send if action == "command" else self.window.server_buttons.get(action)
                if button and button.isEnabled():
                    connection.run(action, argument)
                    self.post("tool", "Запрос передан локальному серверу.")
                else:
                    self.post("tool", "Действие недоступно в текущем состоянии сервера.")
        else:
            self.post("tool", "Подключите профиль Minecraft.")

    def confirm_action(self, action, argument, content):
        dialog = QMessageBox(self)
        dialog.setWindowTitle("Подтвердите действие")
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setText(f"{action} {argument}"[:1100])
        if content:
            dialog.setDetailedText(content)
        dialog.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        dialog.setDefaultButton(QMessageBox.StandardButton.No)
        return dialog.exec() == QMessageBox.StandardButton.Yes

    @staticmethod
    def remote_action(session, action, argument):
        return "", None, session.send(action, argument if action == "command" else None)[-12000:]

    @staticmethod
    def file_action(files, action, argument, content, snapshot):
        if action == "list":
            return "", None, "\n".join(name + ("/" if folder else "")
                                       for name, folder in files.list("")[:200])
        if action == "read":
            snapshot, text = files.read(argument)
            if len(snapshot.data) > 65536:
                raise ValueError("Размер файла превышает 64 КиБ.")
            return argument, snapshot, text.text
        if snapshot is None:
            raise ValueError("Сначала прочитайте текущую версию файла.")
        updated = files.save(argument, snapshot, content.encode("utf-8"))
        return argument, updated, f"Файл сохранён · {argument}"

    def shutdown(self):
        self.cancel_request()
        self.executor.shutdown(wait=False, cancel_futures=True)
