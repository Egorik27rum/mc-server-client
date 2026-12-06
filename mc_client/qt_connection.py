"""Run the existing OpenSSH transport without blocking the Qt event loop."""

from concurrent.futures import ThreadPoolExecutor
from time import monotonic

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QInputDialog, QMenu, QMessageBox, QPushButton

from .catalog import load_catalog
from .console import Console
from .settings import save_host
from .ssh import SshSession


STATES = {
    "running": "Сессия запущена",
    "stopped": "Сервер остановлен",
    "unmanaged": "Сервер запущен вручную",
}


class Connection(QObject):
    def __init__(self, window, host):
        super().__init__(window)
        self.window = window
        self.host = host
        self.executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="ssh")
        self.session = None
        self.console = None
        self.status_request = None
        self.operation = None
        self.next_poll = 0
        self.server_state = ""
        self.last_error = ""
        self.log_prefix = ""
        self.ssh_available = False
        self.catalog_request = None
        self.next_catalog = 0
        window.command.editing_command.connect(self.request_catalog)
        window.connection_button.clicked.connect(self.toggle)
        window.send.clicked.connect(self.send_command)
        window.command.returnPressed.connect(self.send_command)

        tools = QPushButton("⋯")
        tools.setFlat(True)
        tools.setAccessibleName("Управление сервером")
        window.collapse_button.parentWidget().layout().insertWidget(1, tools)
        menu = QMenu(tools)
        self.actions = {}
        for action, title in (("start", "Запустить"), ("stop", "Остановить"),
                              ("restart", "Перезапустить"), ("players", "Игроки")):
            item = menu.addAction(title)
            item.triggered.connect(lambda checked=False, name=action: self.run(name))
            self.actions[action] = item
        tools.setMenu(menu)
        self.timer = QTimer(self, interval=100)
        self.timer.timeout.connect(self.refresh)
        self.timer.start()
        self.connect_host(host, remember=False)

    def toggle(self):
        if self.session is not None:
            self.disconnect()
            self.set_status("Отключено", "#829ab7")
            self.update_controls()
            return
        host, accepted = QInputDialog.getText(self.window, "Подключение OpenSSH",
                                              "Алиас OpenSSH или пользователь@хост", text=self.host)
        if accepted:
            self.connect_host(host, remember=True)

    def connect_host(self, host, *, remember):
        host = host.strip()
        try:
            session = SshSession(host)
        except ValueError as error:
            self.notice(str(error), "#f48771")
            self.update_controls()
            return
        self.disconnect()
        self.session = session
        self.host = host
        self.console = Console(session)
        self.window.files.attach(session)
        self.window.output.clear()
        self.set_status("Подключение…", "#f3bc61")
        self.update_controls()
        if remember:
            try:
                save_host(host)
            except OSError as error:
                self.notice(f"Не удалось сохранить хост: {error}", "#f48771")

    def disconnect(self):
        if self.session is not None:
            self.session.close()
        if self.status_request is not None:
            self.status_request.cancel()
        if self.operation is not None:
            self.operation[0].cancel()
        self.session = None
        self.window.files.attach(None)
        self.console = None
        self.status_request = None
        self.operation = None
        self.server_state = ""
        self.last_error = ""
        self.log_prefix = ""
        self.next_poll = 0
        self.ssh_available = False
        if self.catalog_request is not None:
            self.catalog_request.cancel()
            self.catalog_request = None
        self.next_catalog = 0
        self.window.command.reset_session()

    def close(self):
        self.timer.stop()
        self.disconnect()
        self.executor.shutdown(wait=False, cancel_futures=True)

    def set_status(self, state, color):
        badge = self.window.ssh_status
        badge.setText(f"●  SSH · {state}")
        badge.setStyleSheet(f"color: {color}")
        badge.setToolTip(self.host)

    def update_controls(self):
        window = self.window
        window.connection_button.setEnabled(True)
        window.connection_button.setText("Отключить" if self.session else "Подключить")
        running = self.server_state == "running" and self.operation is None
        window.send.setEnabled(running)
        window.set_quick_available(running)
        window.command.setEnabled(self.session is not None)
        for action, item in self.actions.items():
            item.setEnabled(self.operation is None and
                            (self.server_state == "stopped" if action == "start" else running))

    def notice(self, message, color="#a4b7cf"):
        if message:
            if self.log_prefix:
                self.append_log("\n")
            self.window.write_log_parts(((f"[Клиент] {message}\n", color),))

    def send_command(self):
        self.run("command")

    def request_catalog(self):
        if (self.session and self.server_state == "running" and self.catalog_request is None
                and monotonic() >= self.next_catalog):
            self.catalog_request = self.executor.submit(load_catalog, self.session)
            self.next_catalog = monotonic() + 15

    def run(self, action, saved_command=None):
        if self.session is None or self.operation is not None:
            return
        required = "stopped" if action == "start" else "running"
        if self.server_state != required:
            return
        session = self.session
        entry = self.window.command.text() if saved_command is None else None
        command = "list" if action == "players" else saved_command
        if action == "command" and command is None:
            command = entry.strip().removeprefix("/")
        if action == "command" and not command.strip():
            return
        if action in ("stop", "restart"):
            prompt = "Остановить сервер?" if action == "stop" else "Перезапустить сервер?"
            answer = QMessageBox.question(self.window, "Minecraft Server Client", prompt,
                                          defaultButton=QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes or session is not self.session:
                return
            if self.server_state != "running" or self.operation is not None:
                return
        remote_action = "command" if action == "players" else action
        payload = command if remote_action == "command" else None
        self.operation = (self.executor.submit(session.send, remote_action, payload),
                          action, command, entry)
        if payload:
            self.notice(f"> {payload}", "#6ccaff")
        self.update_controls()

    def refresh(self):
        if self.console is None:
            return
        self.append_log(self.console.drain())
        if self.catalog_request is not None and self.catalog_request.done():
            try:
                self.window.command.set_catalog(self.catalog_request.result())
            except (OSError, RuntimeError):
                pass  # Older controllers still have the built-in suggestions.
            else:
                self.next_catalog = float("inf")
            self.catalog_request = None
        if self.status_request is not None and self.status_request.done():
            try:
                state = self.status_request.result()
            except (OSError, RuntimeError) as error:
                self.set_status("Нет ответа", "#f48771")
                self.report_error(str(error))
                self.server_state = ""
                self.ssh_available = False
            else:
                self.set_status("Подключено", "#55e5ca")
                if not self.ssh_available:
                    self.window.files.retry_tree()
                self.ssh_available = True
                if state in STATES:
                    if state != self.server_state:
                        self.notice(STATES[state])
                    self.server_state = state
                    self.last_error = ""
                else:
                    self.server_state = ""
                    self.report_error(f"Неожиданный статус сервера: {state!r}")
            self.status_request = None
            self.update_controls()
        if self.operation is not None and self.operation[0].done():
            self.finish_operation()
        if self.status_request is None and monotonic() >= self.next_poll:
            self.status_request = self.executor.submit(self.session.send, "status")
            self.next_poll = monotonic() + 3

    def report_error(self, message):
        if message != self.last_error:
            self.notice(message, "#f48771")
        self.last_error = message

    def finish_operation(self):
        future, action, command, entry = self.operation
        self.operation = None
        try:
            result = future.result()
        except (OSError, RuntimeError, ValueError) as error:
            self.notice(str(error), "#f48771")
        else:
            if action == "command":
                self.window.command.remember(command)
                if self.window.command.text() == entry:
                    self.window.command.clear()
            elif action != "players":
                self.notice(result)
        if action in ("start", "stop", "restart"):
            if self.status_request is not None:
                self.status_request.cancel()
                self.status_request = None
            self.server_state = ""
            self.next_poll = 0
        self.update_controls()

    def append_log(self, text):
        if text:
            self.log_prefix = self.window.append_server_log(text, self.log_prefix)
