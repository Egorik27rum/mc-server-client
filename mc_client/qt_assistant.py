"""Assistant panel in the existing Qt editor area."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
from threading import Event

from PySide6.QtCore import QIODevice, QSaveFile, QSettings, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget,
)

from .assistant import READ, WRITE, ask, permission, validate
from .assistant_web import DOWNLOAD_LIMIT, fetch, read_page, target
from .qt_assistant_skills import SkillSelection
from .qt_editor import paint_background_dots


class AssistantInput(QPlainTextEdit):
    submitted = Signal()

    def keyPressEvent(self, event):
        if (event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                and event.modifiers() in (Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.KeypadModifier)):
            self.submitted.emit()
        else:
            super().keyPressEvent(event)


class Assistant(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.setObjectName("assistantPanel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.window = window
        self.settings = QSettings("Minecraft Server Client", "Assistant")
        self.key = ""
        self.skills = SkillSelection(self.settings)
        self.download_path = None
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
        self.provider.addItem("Codex", "codex")
        self.provider.addItem("Claude Code", "claude")
        previous = self.settings.value("provider", "codex")
        if previous in {"api", "app"}:
            self.settings.setValue("codexConnection", "api" if previous == "api" else "cli")
            self.settings.setValue("provider", "codex")
        self.provider.setCurrentIndex(1 if previous == "claude" else 0)
        self.provider.currentIndexChanged.connect(self.provider_changed)
        top.addWidget(self.provider)
        self.mode = QComboBox()
        for name, value in (("С подтверждением", "confirm"), ("Только чтение", "read-only"),
                            ("Полный доступ", "full")):
            self.mode.addItem(name, value)
        top.addWidget(self.mode)
        top.addStretch()
        skills = QPushButton("Навыки")
        skills.clicked.connect(lambda: self.skills.edit(self))
        top.addWidget(skills)
        settings = QPushButton("Настройки")
        settings.clicked.connect(self.configure)
        top.addWidget(settings)
        layout.addWidget(QLabel("Ассистент"))
        layout.addLayout(top)
        self.transcript = QPlainTextEdit(readOnly=True)
        self.transcript.setObjectName("assistantTranscript")
        self.transcript.setMaximumBlockCount(1200)
        layout.addWidget(self.transcript, 1)
        activity_row = QHBoxLayout()
        thinking = QPushButton("▸  Думаю")
        thinking.setCheckable(True)
        self.stage = QLabel()
        self.stage.setTextFormat(Qt.TextFormat.PlainText)
        activity_row.addWidget(thinking)
        activity_row.addWidget(self.stage, 1)
        layout.addLayout(activity_row)
        self.activity = QPlainTextEdit(readOnly=True)
        self.activity.setObjectName("assistantActivity")
        self.activity.setMaximumHeight(90)
        self.activity.setMaximumBlockCount(30)
        self.activity.hide()

        def toggle_activity(visible):
            thinking.setText("▾  Думаю" if visible else "▸  Думаю")
            self.activity.setVisible(visible)

        thinking.toggled.connect(toggle_activity)
        layout.addWidget(self.activity)
        composer = QWidget()
        composer.setObjectName("assistantComposer")
        group = QVBoxLayout(composer)
        group.setContentsMargins(10, 7, 10, 8)
        group.setSpacing(3)
        self.message = AssistantInput(placeholderText="Сообщение ассистенту Minecraft")
        self.message.setObjectName("assistantInput")
        self.message.setFixedHeight(45)
        self.message.setTabChangesFocus(True)
        self.message.submitted.connect(self.submit)
        group.addWidget(self.message)
        bottom = QHBoxLayout()
        internet = QPushButton("Интернет")
        internet.clicked.connect(self.open_internet)
        bottom.addWidget(internet)
        bottom.addStretch()
        self.send = QPushButton("Отправить")
        self.send.setObjectName("send")
        self.send.clicked.connect(self.submit)
        bottom.addWidget(self.send)
        self.cancel = QPushButton("Отменить")
        self.cancel.clicked.connect(self.cancel_request)
        self.cancel.setEnabled(False)
        bottom.addWidget(self.cancel)
        group.addLayout(bottom)
        layout.addWidget(composer)

    def event_status(self, summary):
        self.stage.setText(summary)
        self.activity.appendPlainText(summary)

    def user_web_url(self, url):
        for item in reversed(self.history):
            if item["role"] == "user":
                links = re.findall(r"""https://[^\s<>"']+""", item["content"])
                return any(url in (link, link.rstrip(".,;:!?)]}")) for link in links)
        return False

    def open_internet(self):
        if self.job:
            return
        scope = self.current_scope()
        dialog = QDialog(self)
        dialog.setWindowTitle("Интернет")
        form = QFormLayout(dialog)
        address = QLineEdit(placeholderText="https://…")
        address.setMaxLength(2048)
        form.addRow("Публичный HTTPS-адрес", address)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        read = buttons.addButton("Прочитать", QDialogButtonBox.ButtonRole.AcceptRole)
        download = buttons.addButton("Скачать…", QDialogButtonBox.ButtonRole.ActionRole)
        download.setEnabled(permission(self.mode.currentData(), "web_download") != "deny")
        read.clicked.connect(dialog.accept)
        download.clicked.connect(lambda: dialog.done(2))
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        choice = dialog.exec()
        if not choice or self.job or scope != self.current_scope() or not self.isVisible():
            return
        url = address.text().strip()
        try:
            target(url)
        except ValueError:
            self.event_status("Введите корректный публичный HTTPS-адрес.")
            return
        if self.scope != scope:
            self.reset()
            self.scope = scope
        if choice == 2:
            decision = permission(self.mode.currentData(), "web_download")
            if decision == "deny":
                return
            path, _ = QFileDialog.getSaveFileName(self, "Скачать файл (до 8 МиБ)", "download")
            if (not path or self.job or scope != self.current_scope() or not self.isVisible()
                    or decision != permission(self.mode.currentData(), "web_download")):
                return
            self.download_path = Path(path)
            flag = Event()
            self.event_status("Скачивание выбранного файла…")
            self.set_job(self.executor.submit(fetch, url, DOWNLOAD_LIMIT, flag), flag, "download")
        else:
            self.start_web_read(url, Event())

    def start_web_read(self, url, flag):
        self.event_status("Чтение публичной страницы…")
        self.set_job(self.executor.submit(read_page, url, flag), flag, "web")

    def complete_download(self, data):
        path = self.download_path
        self.download_path = None
        if (path is None or not self.isVisible()
                or permission(self.mode.currentData(), "web_download") == "deny"):
            self.event_status("Сохранение отменено.")
            return
        output = QSaveFile(str(path))
        if (not output.open(QIODevice.OpenModeFlag.WriteOnly) or output.write(data) != len(data)
                or not output.commit()):
            self.event_status("Не удалось сохранить файл.")
            return
        self.event_status(f"Файл сохранён · {len(data)} байт")

    def paintEvent(self, event):
        super().paintEvent(event)
        paint_background_dots(self, event.rect())

    def provider_changed(self):
        self.settings.setValue("provider", self.provider.currentData())
        self.reset()

    def configure(self):
        if self.provider.currentData() == "claude":
            QMessageBox.information(self, "Claude Code", "Выполните вход в Claude Code в терминале.")
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Подключение Codex")
        layout = QFormLayout(dialog)
        connection = QComboBox()
        connection.addItem("Установленный Codex", "cli")
        connection.addItem("OpenAI API · ключ", "api")
        previous = self.settings.value("codexConnection", "cli")
        connection.setCurrentIndex(1 if previous == "api" else 0)
        layout.addRow("Способ подключения", connection)
        cli_fields = QWidget(dialog)
        cli_layout = QFormLayout(cli_fields)
        executable = QLineEdit(self.settings.value("codexExecutable", ""))
        executable.setPlaceholderText("Автоматический поиск Codex")
        browse = QPushButton("Обзор…")

        def choose_executable():
            path, _ = QFileDialog.getOpenFileName(dialog, "Исполняемый файл Codex")
            if path:
                executable.setText(path)

        browse.clicked.connect(choose_executable)
        cli_layout.addRow(executable, browse)
        cli_note = QLabel("В Windows используется также Codex из установленного приложения.")
        cli_layout.addRow(cli_note)
        layout.addRow(cli_fields)
        api_fields = QWidget(dialog)
        api_layout = QFormLayout(api_fields)
        model = QLineEdit(self.settings.value("model", "gpt-5-mini"))
        key = QLineEdit(self.key, echoMode=QLineEdit.EchoMode.Password)
        api_layout.addRow("Модель", model)
        api_layout.addRow("Ключ (до закрытия клиента)", key)
        layout.addRow(api_fields)

        def update_fields():
            uses_api = connection.currentData() == "api"
            cli_fields.setVisible(not uses_api)
            api_fields.setVisible(uses_api)

        connection.currentIndexChanged.connect(update_fields)
        update_fields()
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                                   QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addRow(buttons)
        if dialog.exec():
            selected = connection.currentData()
            path = executable.text().strip()
            new_model = model.text().strip()
            new_key = key.text().strip()
            if (selected != previous or path != self.settings.value("codexExecutable", "")
                    or new_model != self.settings.value("model", "gpt-5-mini") or new_key != self.key):
                self.reset()
            self.key = new_key
            self.settings.setValue("codexConnection", selected)
            self.settings.setValue("codexExecutable", path)
            self.settings.setValue("model", new_model)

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
        self.activity.clear()
        self.stage.clear()
        self.download_path = None

    def post(self, role, content):
        self.history.append({"role": role, "content": content})
        self.history = self.history[-12:]
        title = {"user": "Вы", "assistant": "Ассистент", "tool": "Клиент"}[role]
        self.transcript.appendPlainText(f"{title} · {content}")

    def submit(self):
        message = self.message.toPlainText().strip()
        if self.job or not message:
            return
        if self.scope != self.current_scope():
            self.reset()
            self.scope = self.current_scope()
        self.post("user", message)
        self.message.clear()
        flag = Event()
        provider = self.provider.currentData()
        if provider == "codex" and self.settings.value("codexConnection", "cli") == "api":
            provider = "api"
        skills = self.skills.instructions()
        self.event_status("Запрос отправлен провайдеру" + (
            f" · навыков: {len(skills)}" if skills else "") + "…")
        future = self.executor.submit(ask, provider, self.key,
                                      self.settings.value("model", "gpt-5-mini"),
                                      self.history.copy(), flag,
                                      codex_path=self.settings.value("codexExecutable", ""), skills=skills)
        self.set_job(future, flag, "provider")

    def set_job(self, future, flag, kind):
        self.job = (future, flag, kind)
        self.send.setEnabled(False)
        self.cancel.setEnabled(kind in {"provider", "web", "download"})

    def cancel_request(self):
        if self.job and self.job[2] in {"provider", "web", "download"} and not self.job[1].is_set():
            future, flag, _ = self.job
            flag.set()
            future.cancel()
            self.download_path = None
            self.event_status("Запрос отменён.")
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
            self.event_status("Операция завершилась ошибкой.")
            if kind == "download":
                self.download_path = None
            # Provider errors can contain credential material in exception details.
            if kind == "provider" and type(error) is not ValueError:
                self.post("tool", "Провайдер вернул некорректный ответ.")
            else:
                self.post("tool", str(error))
            return
        except Exception:
            self.event_status("Операция завершилась ошибкой.")
            if kind in {"web", "download"}:
                self.download_path = None
                self.post("tool", "Не удалось получить публичный HTTPS-ответ.")
                return
            self.post("tool", "Ошибка запроса. Проверьте подключение, вход и настройки провайдера."
                      if kind == "provider" else "Операция сервера не выполнена.")
            return
        if kind == "web":
            host, body = result
            self.event_status(f"Страница прочитана · {len(body)} знаков")
            self.post("tool", f"Публичный источник {host}\n{body}")
        elif kind == "download":
            self.complete_download(result[2])
        elif kind == "provider":
            self.event_status("Ответ получен.")
            self.post("assistant", result["reply"])
            self.apply_result(result, flag)
        else:
            argument, snapshot, output = result
            if snapshot is not None:
                self.snapshots[argument] = snapshot
            public_status = output if output in {"running", "stopped", "Running", "NotRunning"} else ""
            self.event_status(f"Состояние Minecraft · {public_status}" if public_status else
                              f"Операция завершена · {len(output)} знаков вывода")
            self.post("tool", output)

    def apply_result(self, result, flag):
        action, argument, content = (result[name] for name in ("action", "argument", "text"))
        if action in {"none", "web_download"}:
            return
        mode = self.mode.currentData()
        decision = permission(mode, action)
        if decision == "deny":
            self.event_status("Действие заблокировано правилами доступа.")
            self.post("tool", "Действие заблокировано правилами доступа.")
            return
        scope = self.scope
        if decision == "confirm":
            self.event_status("Ожидание подтверждения…")
            if not self.confirm_action(action, argument, content):
                self.event_status("Действие отклонено.")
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
        if action == "web_read":
            if self.user_web_url(argument):
                self.start_web_read(argument, flag)
            else:
                self.event_status("Адрес должен быть указан в сообщении пользователя.")
            return
        connection, session, files = scope
        self.event_status(f"Операция Minecraft · {action}")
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
