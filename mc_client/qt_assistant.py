"""Assistant tab and mediated access to the active Minecraft connection."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QMenu, QMessageBox, QPlainTextEdit,
    QPushButton, QVBoxLayout, QWidget,
)

from .assistant import FILE_LIMIT, ask_codex, codex_command, decision, execute_action, read_attachment


MODES = {
    "full": ("Полный доступ", "Полный доступ"),
    "confirm": ("Спрашивать перед выполнением небезопасных команд", "С подтверждением"),
    "read-only": ("Read-only", "Read-only"),
}
ACTION_NAMES = {"start": "Запустить сервер", "stop": "Остановить сервер",
                "restart": "Перезапустить сервер"}
CASING = {"question": "Вы", "assistant": "Ассистент", "server": "Сервер"}


class AssistantTab(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.mode = "confirm"
        self.history = []
        self.attachments = {}
        self.attachment_pages = {}
        self.job = None
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="assistant")
        self.timer = QTimer(self, interval=100)
        self.timer.timeout.connect(self.finish)
        column = QVBoxLayout(self)
        column.setContentsMargins(16, 8, 16, 12)

        heading = QHBoxLayout()
        self.provider = QPushButton()
        self.provider.setFlat(True)
        self.provider.setToolTip("Проверить наличие Codex CLI")
        self.provider.clicked.connect(self.check_provider)
        heading.addWidget(self.provider)
        heading.addStretch()
        self.toggle = QPushButton("Свернуть ⌃")
        self.toggle.clicked.connect(self.toggle_collapsed)
        heading.addWidget(self.toggle)
        column.addLayout(heading)

        self.body = QWidget()
        body = QVBoxLayout(self.body)
        body.setContentsMargins(0, 0, 0, 0)
        column.addWidget(self.body, 1)
        self.transcript = QPlainTextEdit(readOnly=True)
        self.transcript.setObjectName("assistantTranscript")
        self.transcript.setMaximumWidth(750)
        self.transcript.setMaximumBlockCount(1500)
        body.addWidget(self.transcript, 1, Qt.AlignmentFlag.AlignHCenter)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        self.status.setMaximumWidth(750)
        body.addWidget(self.status, 0, Qt.AlignmentFlag.AlignHCenter)

        self.composer = composer = QWidget()
        composer.setObjectName("assistantComposer")
        composer.setMaximumWidth(750)
        composer.setMinimumWidth(270)
        form = QVBoxLayout(composer)
        self.attachments_row = QWidget()
        self.chips = QHBoxLayout(self.attachments_row)
        self.chips.setContentsMargins(0, 0, 0, 0)
        self.attachments_row.hide()
        form.addWidget(self.attachments_row)
        self.prompt = QPlainTextEdit()
        self.prompt.setObjectName("assistantPrompt")
        self.prompt.setFixedHeight(46)
        self.prompt.setPlaceholderText("Спросите о файлах или сервере…")
        form.addWidget(self.prompt)

        controls = QHBoxLayout()
        attach = QPushButton("+")
        attach.setAccessibleName("Прикрепить файл")
        attach.clicked.connect(lambda: self.attachment_menu(attach))
        controls.addWidget(attach)
        self.mode_button = QPushButton()
        menu = QMenu(self.mode_button)
        for key, (title, _) in MODES.items():
            entry = menu.addAction(title)
            entry.setCheckable(True)
            entry.setData(key)
            entry.triggered.connect(lambda checked=False, value=key: self.set_mode(value))
        self.mode_button.setMenu(menu)
        controls.addWidget(self.mode_button)
        self.set_mode(self.mode)
        controls.addStretch()
        self.send = QPushButton("Отправить")
        self.send.setObjectName("send")
        self.send.clicked.connect(self.send_message)
        controls.addWidget(self.send)
        form.addLayout(controls)
        body.addWidget(composer, 0, Qt.AlignmentFlag.AlignHCenter)
        self.setStyleSheet("""
            QWidget#assistantComposer { background: rgba(24, 36, 55, 209);
                border: 1px solid #2b4057; border-radius: 8px; }
            QPlainTextEdit#assistantTranscript, QPlainTextEdit#assistantPrompt {
                background: transparent; border: 0; color: #e5edf7; }
            QLabel { color: #a4b7cf; }
        """)
        self.check_provider()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        width = min(750, max(270, event.size().width() - 32))
        self.composer.setFixedWidth(width)
        self.transcript.setFixedWidth(width)

    def check_provider(self):
        self.program = codex_command()
        self.provider.setText("Провайдер: Codex" if self.program else "Codex · не установлен")
        if self.job is None:
            self.send.setEnabled(bool(self.program))
            self.status.setText("" if self.program else "Установите Codex CLI и нажмите на строку провайдера.")

    def toggle_collapsed(self):
        hidden = self.body.isHidden()
        self.body.setVisible(hidden)
        self.toggle.setText("Свернуть ⌃" if hidden else "Развернуть ⌄")
        self.window.resize_for_assistant()

    def set_mode(self, mode):
        self.mode = mode
        self.mode_button.setText("Режим: " + MODES[mode][1])
        for entry in self.mode_button.menu().actions():
            entry.setChecked(entry.data() == mode)

    def attachment_menu(self, button):
        menu = QMenu(button)
        menu.addAction("Файл с компьютера…", self.choose_local)
        for page in self.window.file_pages():
            menu.addAction(page.path, lambda tab=page: self.attach_editor(tab))
        menu.exec(button.mapToGlobal(button.rect().bottomLeft()))
        menu.deleteLater()

    def choose_local(self):
        name, _ = QFileDialog.getOpenFileName(self, "Прикрепить текстовый файл")
        if name:
            try:
                path = Path(name)
                self.attach(path.name, read_attachment(path), path.as_posix())
            except (OSError, ValueError) as error:
                self.status.setText(str(error))

    def attach_editor(self, page):
        self.attach(page.path, page.editor.raw_text(), (page.path, page.host))

    def attach(self, name, contents, source):
        if len(contents.encode("utf-8")) > FILE_LIMIT or len(self.attachments.keys() | {name}) > 3:
            self.status.setText("До трёх текстовых файлов по 128 КиБ.")
            return
        self.attachments[name] = contents
        self.attachment_pages[name] = source
        self.status.clear()
        self.render_attachments()

    def render_attachments(self):
        while self.chips.count():
            item = self.chips.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        for name in self.attachments:
            short = name if len(name) <= 24 else "…" + name[-23:]
            chip = QWidget()
            group = QHBoxLayout(chip)
            group.setContentsMargins(0, 0, 0, 0)
            group.setSpacing(2)
            open_file = QPushButton(short)
            open_file.setMaximumWidth(145)
            open_file.setToolTip("Открыть " + name)
            open_file.clicked.connect(lambda checked=False, key=name: self.open_attachment(key))
            group.addWidget(open_file)
            remove = QPushButton("×")
            remove.setFixedWidth(26)
            remove.setAccessibleName("Снять вложение " + name)
            remove.clicked.connect(lambda checked=False, key=name: self.remove_attachment(key))
            group.addWidget(remove)
            self.chips.addWidget(chip)
        self.chips.addStretch()
        self.attachments_row.setVisible(bool(self.attachments))

    def open_attachment(self, key):
        source = self.attachment_pages[key]
        if isinstance(source, tuple):
            index = self.window.find_tab(*source)
            if index >= 0:
                self.window.tabs.setCurrentIndex(index)
                return
            source = "Вложения/" + key
        page = self.window.open_file(source, self.attachments[key])
        page.editor.setReadOnly(True)

    def remove_attachment(self, key):
        self.attachments.pop(key, None)
        self.attachment_pages.pop(key, None)
        self.render_attachments()

    def active_session(self):
        return self.window.connection.session if self.window.connection is not None else None

    def append(self, role, content):
        self.history.append((role, content[:12000]))
        del self.history[:-12]
        cursor = self.transcript.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        heading = QTextCharFormat()
        heading.setForeground(QColor("#55e5ca" if role == "assistant" else "#6ccaff"))
        cursor.insertText(CASING[role] + "\n", heading)
        cursor.insertText(content + "\n\n", QTextCharFormat())
        self.transcript.setTextCursor(cursor)
        self.transcript.ensureCursorVisible()

    def submit(self, state, operation, *args, done):
        self.send.setEnabled(False)
        self.mode_button.setEnabled(False)
        self.status.setText(state)
        self.job = self.executor.submit(operation, *args), done
        self.timer.start()

    def send_message(self):
        message = self.prompt.toPlainText().strip()
        if not message or not self.program or self.job is not None:
            return
        if len(message) > 16000:
            self.status.setText("Сообщение превышает 16 000 символов.")
            return
        session, mode = self.active_session(), self.mode
        history = self.history[:]
        self.append("question", message)
        self.prompt.clear()
        self.submit("Codex готовит ответ…", ask_codex, self.program, history, message,
                    self.attachments.copy(), session is not None, mode,
                    done=lambda result: self.handle_response(session, mode, result))

    def finish(self):
        future, done = self.job
        if not future.done():
            return
        self.timer.stop()
        self.job = None
        self.send.setEnabled(bool(self.program))
        self.mode_button.setEnabled(True)
        self.status.clear()
        try:
            done(future.result())
        except (OSError, RuntimeError, ValueError, KeyError) as error:
            self.status.setText(str(error))

    def handle_response(self, session, mode, result):
        reply, action, command = result
        self.append("assistant", reply)
        if action == "none":
            return
        if session is None or session is not self.active_session():
            self.append("server", "Соединение с исходным сервером отсутствует.")
            return
        access = decision(mode, action)
        if access == "deny":
            self.append("server", "Действие заблокировано режимом доступа.")
            return
        if access == "confirm":
            description = ACTION_NAMES.get(action, command)
            confirm = QMessageBox(QMessageBox.Icon.Question, "Разрешить действие?",
                                  description, QMessageBox.StandardButton.Yes |
                                  QMessageBox.StandardButton.No, self)
            confirm.setTextFormat(Qt.TextFormat.PlainText)
            confirm.setInformativeText("Сервер: " + session.host)
            confirm.setDefaultButton(QMessageBox.StandardButton.No)
            if confirm.exec() != QMessageBox.StandardButton.Yes:
                self.append("server", "Действие отменено.")
                return
        if session is self.active_session():
            self.submit("Выполняется действие сервера…", execute_action, session, action, command,
                        done=lambda output: self.append("server", output or "Действие выполнено."))

    def shutdown(self):
        self.timer.stop()
        self.executor.shutdown(wait=False, cancel_futures=True)
