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

from .assistant import READ, WRITE, ask, permission, valid_model_id, validate
from .assistant_web import DOWNLOAD_LIMIT, fetch, read_page, search_web, target
from .qt_assistant_activity import AssistantActivity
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
        self.web_requests = set()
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
        self.activity = AssistantActivity()
        self.operation = None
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

    def start_operation(self, name, category):
        self.operation = self.activity.begin(name, category)

    def finish_operation(self, state, detail):
        if self.operation is not None:
            self.activity.finish(self.operation, state, detail)
            self.operation = None

    @staticmethod
    def output_detail(output):
        # Only known server output shapes are copied into activity. Command
        # echoes, arbitrary config/log text, URLs and provider internals can
        # contain secrets in formats no generic scrubber can recognize.
        statuses = {"running", "stopped", "Running", "NotRunning", "Starting"}
        if output == "command sent":
            return "command sent"
        if output in statuses:
            return f"Состояние Minecraft · {output}"
        safe = []
        for line in output.splitlines():
            if re.fullmatch(r"(?:online-mode|pvp|white-list|enable-command-block)=(?:true|false)", line):
                safe.append(line)
            elif re.fullmatch(r"(?:max-players|view-distance|simulation-distance)=[0-9]{1,3}", line):
                safe.append(line)
            if len(safe) == 6:
                break
        return "\n".join(safe + [f"Получено символов · {len(output)}"])

    def user_web_url(self, url):
        for item in reversed(self.history):
            if item["role"] == "user":
                links = re.findall(r"""https://[^\s<>"']+""", item["content"])
                return any(url in (link, link.rstrip(".,;:!?)]}")) for link in links)
        return False

    def start_download(self, url, flag):
        path, _ = QFileDialog.getSaveFileName(self, "Скачать файл (до 8 МиБ)", "download")
        if (not path or flag.is_set() or self.scope != self.current_scope() or not self.isVisible()
                or permission(self.mode.currentData(), "web_download") == "deny"):
            return
        self.download_path = Path(path)
        self.start_operation("Скачивание", "file")
        self.set_job(self.executor.submit(fetch, url, DOWNLOAD_LIMIT, flag), flag, "download")

    def start_web_read(self, url, flag):
        self.start_operation("Чтение публичной страницы", "web")
        self.set_job(self.executor.submit(read_page, url, flag), flag, "web")

    def start_web_search(self, query, flag):
        self.start_operation("Поиск в интернете", "web")
        self.set_job(self.executor.submit(search_web, query, flag), flag, "search")

    def complete_download(self, data):
        path = self.download_path
        self.download_path = None
        if (path is None or not self.isVisible()
                or permission(self.mode.currentData(), "web_download") == "deny"):
            self.finish_operation("cancelled", "Файл не сохранён.")
            return
        output = QSaveFile(str(path))
        if (not output.open(QIODevice.OpenModeFlag.WriteOnly) or output.write(data) != len(data)
                or not output.commit()):
            self.finish_operation("error", "Не удалось сохранить файл.")
            return
        self.finish_operation("done", f"Сохранено байт · {len(data)}")

    def paintEvent(self, event):
        super().paintEvent(event)
        paint_background_dots(self, event.rect())

    def provider_changed(self):
        self.settings.setValue("provider", self.provider.currentData())
        self.reset()

    def model_selection(self, provider):
        key, default = {"codex": ("codexModel", ""), "api": ("model", "gpt-5-mini"),
                        "claude": ("claudeModel", "")}[provider]
        return self.settings.value(key, default)

    def model_field(self, provider, choices=()):
        field = QComboBox()
        field.setEditable(True)
        field.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        field.addItems(choices)
        field.setEditText(self.model_selection(provider))
        field.lineEdit().setPlaceholderText(
            "По умолчанию · gpt-5-mini" if provider == "api" else "По умолчанию")
        field.setAccessibleName("Модель")
        return field

    def connection_buttons(self, dialog, layout, fields):
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                                   QDialogButtonBox.StandardButton.Cancel)

        def accept():
            if not all(valid_model_id(field.currentText().strip()) for field in fields):
                QMessageBox.warning(dialog, "Модель", "Введите корректный идентификатор модели.")
                return
            dialog.accept()

        buttons.accepted.connect(accept)
        buttons.rejected.connect(dialog.reject)
        layout.addRow(buttons)

    def configure_claude(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Подключение Claude Code")
        layout = QFormLayout(dialog)
        model = self.model_field("claude", ("sonnet", "opus", "haiku"))
        layout.addRow("Модель", model)
        layout.addRow(QLabel("Выполните вход в Claude Code в терминале."))
        self.connection_buttons(dialog, layout, (model,))
        if dialog.exec():
            selected = model.currentText().strip()
            if selected != self.model_selection("claude"):
                self.reset()
                self.settings.setValue("claudeModel", selected)

    def configure(self):
        if self.provider.currentData() == "claude":
            self.configure_claude()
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
        cli_model = self.model_field("codex", ("gpt-6.2-sol", "gpt-6.2-astra"))
        cli_layout.addRow("Модель", cli_model)
        cli_note = QLabel("В Windows используется также Codex из установленного приложения.")
        cli_layout.addRow(cli_note)
        layout.addRow(cli_fields)
        api_fields = QWidget(dialog)
        api_layout = QFormLayout(api_fields)
        model = self.model_field("api", ("gpt-5-mini",))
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
        self.connection_buttons(dialog, layout, (cli_model, model))
        if dialog.exec():
            selected = connection.currentData()
            path = executable.text().strip()
            new_model = model.currentText().strip()
            new_cli_model = cli_model.currentText().strip()
            new_key = key.text().strip()
            if (selected != previous or path != self.settings.value("codexExecutable", "")
                    or new_model != self.model_selection("api")
                    or new_cli_model != self.model_selection("codex") or new_key != self.key):
                self.reset()
            self.key = new_key
            self.settings.setValue("codexConnection", selected)
            self.settings.setValue("codexExecutable", path)
            self.settings.setValue("model", new_model)
            self.settings.setValue("codexModel", new_cli_model)

    def current_scope(self):
        window = self.window
        connection = window.connection
        return connection, getattr(connection, "session", None), getattr(window.files, "files", None)

    def reset(self):
        self.cancel_request()
        if self.job:
            self.job[1].set()
        self.history.clear()
        self.web_requests.clear()
        self.snapshots.clear()
        self.transcript.clear()
        self.activity.clear()
        self.operation = None
        self.download_path = None

    def post(self, role, content, *, preview=None):
        if self.key:
            content = content.replace(self.key, "[скрыто]")
        self.history.append({"role": role, "content": content})
        self.history = self.history[-12:]
        title = {"user": "Вы", "assistant": "Ассистент", "tool": "Клиент"}[role]
        self.transcript.appendPlainText(f"{title} · {content if preview is None else preview}")

    def submit(self):
        message = self.message.toPlainText().strip()
        if self.job or not message:
            return
        if self.scope != self.current_scope():
            self.reset()
            self.scope = self.current_scope()
        self.web_requests.clear()
        self.post("user", message)
        self.message.clear()
        self.ask_provider(Event())

    def ask_provider(self, flag):
        if flag.is_set() or self.scope != self.current_scope() or not self.isVisible():
            return
        provider = self.provider.currentData()
        if provider == "codex" and self.settings.value("codexConnection", "cli") == "api":
            provider = "api"
        skills = self.skills.instructions()
        self.start_operation("Запрос к провайдеру", "request")
        history = self.history.copy()
        if len(self.web_requests) >= 5:
            history.append({"role": "tool", "content": "Web budget exhausted. Answer from available sources."})
        future = self.executor.submit(ask, provider, self.key,
                                      self.model_selection(provider),
                                      history, flag,
                                      codex_path=self.settings.value("codexExecutable", ""), skills=skills)
        self.set_job(future, flag, "provider")

    def set_job(self, future, flag, kind):
        self.job = (future, flag, kind)
        self.send.setEnabled(False)
        self.cancel.setEnabled(kind in {"provider", "web", "search", "download"})

    def cancel_request(self):
        if self.job and self.job[2] in {"provider", "web", "search", "download"} and not self.job[1].is_set():
            future, flag, _ = self.job
            flag.set()
            future.cancel()
            self.download_path = None
            self.finish_operation("cancelled", "Отменено пользователем.")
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
            self.finish_operation("error", "Операция завершилась ошибкой.")
            if kind == "download":
                self.download_path = None
            # Provider errors can contain credential material in exception details.
            if kind in {"web", "search", "download"}:
                self.post("tool", "Не удалось получить публичный HTTPS-ответ.")
                if kind != "download":
                    self.ask_provider(flag)
            elif kind == "provider" and type(error) is not ValueError:
                self.post("tool", "Провайдер вернул некорректный ответ.")
            else:
                self.post("tool", str(error))
            return
        except Exception:
            self.finish_operation("error", "Операция завершилась ошибкой.")
            if kind in {"web", "search", "download"}:
                self.download_path = None
                self.post("tool", "Не удалось получить публичный HTTPS-ответ.")
                if kind != "download":
                    self.ask_provider(flag)
                return
            self.post("tool", "Ошибка запроса. Проверьте подключение, вход и настройки провайдера."
                      if kind == "provider" else "Операция сервера не выполнена.")
            return
        if kind == "web":
            host, body = result
            self.finish_operation("done", f"Получено символов · {len(body)}")
            self.post("tool", f"Публичный источник {host}\n{body}", preview=f"Прочитан источник {host}.")
            self.ask_provider(flag)
        elif kind == "search":
            self.finish_operation("done", "Поиск завершён.")
            self.post("tool", result, preview="Результаты поиска получены.")
            self.ask_provider(flag)
        elif kind == "download":
            self.complete_download(result[2])
        elif kind == "provider":
            self.finish_operation("done", f"Ответ получен · {len(result['reply'])} символов")
            self.post("assistant", result["reply"])
            self.apply_result(result, flag)
        else:
            argument, snapshot, output = result
            if snapshot is not None:
                self.snapshots[argument] = snapshot
            self.finish_operation("done", self.output_detail(output))
            self.post("tool", output)

    def apply_result(self, result, flag):
        action, argument, content = (result[name] for name in ("action", "argument", "text"))
        if action == "none":
            return
        mode = self.mode.currentData()
        decision = permission("read-only" if self.web_requests else mode, action)
        if decision == "deny":
            self.activity.summary("Действие заблокировано правилами доступа.")
            self.post("tool", "Действие заблокировано правилами доступа.")
            return
        scope = self.scope
        if decision == "confirm":
            self.activity.summary("Ожидание подтверждения")
            if not self.confirm_action(action, argument, content):
                self.activity.summary("Действие отклонено")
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
        if action in {"web_read", "web_search"}:
            if len(self.web_requests) >= 5 or (action, argument) in self.web_requests:
                self.post("tool", "Поиск завершён. Используйте уже полученные источники.")
                return
            if action == "web_read":
                try:
                    target(argument)
                except ValueError:
                    self.post("tool", "Для чтения нужен публичный HTTPS-адрес.")
                    return
            self.web_requests.add((action, argument))
            if action == "web_search":
                self.start_web_search(argument, flag)
            else:
                self.start_web_read(argument, flag)
            return
        if action == "web_download":
            if self.user_web_url(argument):
                try:
                    target(argument)
                except ValueError:
                    self.post("tool", "Для скачивания нужен публичный HTTPS-адрес.")
                else:
                    self.start_download(argument, flag)
            else:
                self.post("tool", "Укажите точную ссылку для скачивания в сообщении.")
            return
        connection, session, files = scope
        labels = {"status": "Состояние сервера", "logs": "Журнал Minecraft", "read": "Чтение файла",
                  "list": "Список файлов", "save": "Сохранение файла", "command": f"/{argument.split(' ', 1)[0]}" if action == "command" else "Команда Minecraft",
                  "start": "Запуск сервера", "stop": "Остановка сервера", "restart": "Перезапуск сервера"}
        if action == "logs" and (session is not None or files is not None):
            self.start_operation(labels[action], "console")
            output = self.window.output.toPlainText()[-12000:]
            self.finish_operation("done", self.output_detail(output))
            self.post("tool", output)
        elif action in {"read", "list", "save"} and files is not None:
            self.start_operation(labels[action], "file")
            snapshot = self.snapshots.get(argument)
            self.set_job(self.executor.submit(self.file_action, files, action, argument, content,
                                              snapshot), flag, "tool")
        elif session is not None and action in {"status", "command", "start", "stop", "restart"}:
            self.start_operation(labels[action], "console")
            self.set_job(self.executor.submit(self.remote_action, session, action, argument),
                         flag, "tool")
        elif connection is not None and session is None and hasattr(connection, "process") and action in {
            "status", "command", "start", "stop", "restart"
        }:
            if action == "status":
                self.start_operation(labels[action], "console")
                output = connection.process.state().name
                self.finish_operation("done", self.output_detail(output))
                self.post("tool", output)
            else:
                button = self.window.send if action == "command" else self.window.server_buttons.get(action)
                if button and button.isEnabled():
                    self.start_operation(labels[action], "console")
                    connection.run(action, argument)
                    self.finish_operation("done", "Запрос передан локальному серверу.")
                    self.post("tool", "Запрос передан локальному серверу.")
                else:
                    self.activity.summary("Действие недоступно в текущем состоянии сервера.")
                    self.post("tool", "Действие недоступно в текущем состоянии сервера.")
        else:
            self.activity.summary("Профиль Minecraft не подключён.")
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
