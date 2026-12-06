"""Desktop interface for managing a Termux Minecraft server."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import time
import tkinter as tk
from tkinter import filedialog, font, messagebox, ttk

from .catalog import load_catalog
from .catalog_window import CatalogWindow
from .completion_ui import CompletionPopup
from .console import Console
from .log_styles import LOG_COLORS, split_log
from .settings import save_host
from .ssh import SshSession


APP_BG = "#15191e"
PANEL_BG = "#222831"
CONSOLE_BG = "#101419"
CONTROL_BG = "#303946"
FIELD_BG = "#191f26"
TEXT = "#eef3f6"
MUTED = "#aebac7"
ACCENT = "#91ded1"
WARNING = "#f3c878"
DANGER = "#ff9d9a"

STATES = {
    "running": ("Сессия запущена", ACCENT),
    "stopped": ("Сервер остановлен", MUTED),
    "unmanaged": ("Сервер запущен вручную", WARNING),
}
SSH_STATES = {
    "connecting": ("Подключение по SSH…", WARNING),
    "connected": ("SSH подключён", ACCENT),
    "unavailable": ("SSH · нет ответа", DANGER),
}
RESULTS = {
    "launch requested": "Запуск запрошен. Ход загрузки виден в журнале.",
    "already running": "Сессия уже запущена.",
    "stopped": "Сервер остановлен.",
    "already stopped": "Сервер уже остановлен.",
    "command sent": "Команда отправлена. Ответ появится в журнале.",
}
ACTIONS = (
    ("start", "Запустить"),
    ("stop", "Остановить"),
    ("restart", "Перезапустить"),
    ("players", "Игроки"),
)


class App:
    def __init__(self, root, host):
        self.root = root
        self.executor = ThreadPoolExecutor(max_workers=2)
        self.session = None
        self.console = None
        self.log_prefix = ""
        self.server_state = ""
        self.status_request = None
        self.operation = None
        self.next_poll = 0
        self.history = []
        self.command_catalog = ()
        self.catalog_request = None
        self.catalog_error = ""
        self.catalog_window = None
        self.next_completion_request = 0
        self.destination = tk.StringVar(value=host)
        self.status = tk.StringVar(value="Проверка сервера…")
        self.ssh_status = tk.StringVar()
        self.feedback = tk.StringVar()
        self.status_notice = ""
        self.autoscroll = tk.BooleanVar(value=True)
        self._layout()
        self.connect(remember=False)
        self.refresh()

    def _configure_style(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        font_family = font.nametofont("TkDefaultFont").actual("family")
        style.configure("TFrame", background=APP_BG)
        style.configure("Panel.TFrame", background=PANEL_BG)
        style.configure("TLabel", background=APP_BG, foreground=TEXT, font="TkDefaultFont")
        style.configure("Panel.TLabel", background=PANEL_BG, foreground=TEXT)
        style.configure("ServerStatus.TLabel", background=PANEL_BG, foreground=MUTED)
        style.configure("Heading.TLabel", font=(font_family, 11, "bold"))
        style.configure("Title.TLabel", font=(font_family, 15, "bold"))
        style.configure("Caption.TLabel", foreground=MUTED)
        style.configure(
            "TButton", background=CONTROL_BG, foreground=TEXT, bordercolor=CONTROL_BG,
            lightcolor=CONTROL_BG, darkcolor=CONTROL_BG, focuscolor=ACCENT, padding=(10, 7),
        )
        style.map(
            "TButton",
            background=[("disabled", PANEL_BG), ("pressed", "#44576a"), ("active", "#3b4a5b")],
            foreground=[("disabled", "#8796a7")],
        )
        style.configure("Primary.TButton", background=ACCENT, foreground="#142820", bordercolor=ACCENT)
        style.map(
            "Primary.TButton",
            background=[("disabled", PANEL_BG), ("pressed", "#69bfae"), ("active", "#b2f3e7")],
            foreground=[("disabled", "#8796a7")],
            bordercolor=[("disabled", CONTROL_BG), ("!disabled", ACCENT)],
        )
        for field in ("TEntry", "TCombobox"):
            style.configure(
                field, background=CONTROL_BG, fieldbackground=FIELD_BG, foreground=TEXT,
                insertcolor=TEXT, arrowcolor=TEXT, bordercolor=CONTROL_BG, padding=6,
                selectbackground="#375569", selectforeground=TEXT,
            )
            style.map(field, bordercolor=[("focus", ACCENT)])
        self.root.option_add("*TCombobox*Listbox.background", FIELD_BG)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.root.option_add("*TCombobox*Listbox.selectBackground", "#375569")
        style.configure("TCheckbutton", background=APP_BG, foreground=TEXT, indicatorbackground=FIELD_BG)
        style.map("TCheckbutton", background=[("active", APP_BG)], indicatorcolor=[("selected", ACCENT)])
        style.configure(
            "TScrollbar", troughcolor=CONSOLE_BG, background=CONTROL_BG, bordercolor=CONSOLE_BG,
            lightcolor=CONTROL_BG, darkcolor=CONTROL_BG, arrowcolor=MUTED, arrowsize=11,
        )

    def _layout(self):
        self.root.title("Minecraft Server Client")
        self.root.geometry("1020x665")
        self.root.minsize(720, 440)
        self.root.configure(background=APP_BG)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self._configure_style()

        panel = ttk.Frame(self.root, padding=(18, 12, 18, 12))
        panel.pack(fill="both", expand=True)
        panel.columnconfigure(1, weight=1)
        panel.rowconfigure(1, weight=1)

        header = ttk.Frame(panel)
        header.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 14))
        ttk.Label(header, text="Minecraft Server Client", style="Title.TLabel").pack(side="left")
        self.ssh_badge = ttk.Label(header, textvariable=self.ssh_status, padding=(11, 6), background=PANEL_BG)
        self.ssh_badge.pack(side="right")
        self.set_ssh_status("connecting")

        sidebar = ttk.Frame(panel, padding=12, style="Panel.TFrame")
        sidebar.grid(row=1, column=0, sticky="ns", padx=(0, 14))
        self._server_controls(sidebar)

        main = ttk.Frame(panel)
        main.grid(row=1, column=1, sticky="nsew")
        main.columnconfigure(0, weight=1)
        main.rowconfigure(1, weight=1)
        self._console_layout(main)
        self.root.bind("<F1>", self.show_catalog)
        self.root.bind("<F6>", self.focus_command)
        self.entry.focus_set()

    def _server_controls(self, sidebar):
        ttk.Label(sidebar, text="Хост OpenSSH", style="Panel.TLabel").pack(anchor="w")
        self.host_field = ttk.Entry(sidebar, textvariable=self.destination, width=19)
        self.host_field.pack(fill="x", pady=(5, 6))
        self.host_field.bind("<Return>", lambda event: self.connect())
        self.connect_button = ttk.Button(sidebar, text="Подключить", command=self.connect)
        self.connect_button.pack(fill="x")

        ttk.Label(sidebar, text="Сервер Minecraft", style="Panel.TLabel").pack(anchor="w", pady=(16, 3))
        self.status_label = ttk.Label(
            sidebar, textvariable=self.status, style="ServerStatus.TLabel", width=22, wraplength=154,
        )
        self.status_label.pack(fill="x", pady=(0, 8))
        self.buttons = {}
        for action, label in ACTIONS:
            button = ttk.Button(sidebar, text=label, command=lambda name=action: self.run(name))
            button.pack(fill="x", pady=(0, 5))
            self.buttons[action] = button

    def _console_layout(self, main):
        toolbar = ttk.Frame(main)
        toolbar.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(toolbar, text="Консоль сервера", style="Heading.TLabel").pack(side="left")
        self.commands_button = ttk.Button(toolbar, text="Команды", command=self.show_catalog)
        self.commands_button.pack(side="right")
        ttk.Button(toolbar, text="Сохранить…", command=self.save_log).pack(side="right", padx=(6, 6))
        ttk.Checkbutton(
            toolbar, text="Автопрокрутка", variable=self.autoscroll, command=self.scroll_to_end,
        ).pack(side="right")

        logs = ttk.Frame(main)
        logs.grid(row=1, column=0, sticky="nsew")
        logs.columnconfigure(0, weight=1)
        logs.rowconfigure(0, weight=1)
        self.output = tk.Text(
            logs, state="disabled", wrap="none", font="TkFixedFont", width=1, height=1,
            background=CONSOLE_BG, foreground=TEXT, selectbackground="#375569",
            selectforeground=TEXT, padx=11, pady=9, borderwidth=0,
            highlightthickness=1, highlightbackground=CONTROL_BG, highlightcolor=ACCENT,
        )
        for level, color in LOG_COLORS.items():
            self.output.tag_configure(level, foreground=color)
        self.output.tag_raise("sel")
        self.output.grid(row=0, column=0, sticky="nsew")
        vertical = ttk.Scrollbar(logs, orient="vertical", command=self.output.yview)
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal = ttk.Scrollbar(logs, orient="horizontal", command=self.output.xview)
        horizontal.grid(row=1, column=0, sticky="ew")
        self.output.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)

        form = ttk.Frame(main)
        form.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        ttk.Label(form, text="Команда", style="Caption.TLabel").pack(side="left", padx=(0, 8))
        self.entry = ttk.Combobox(form)
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Return>", lambda event: self.run("command"))
        self.entry.bind("<KP_Enter>", lambda event: self.run("command"))
        self.completion = CompletionPopup(
            self.entry, lambda: self.command_catalog, self.request_completion_catalog,
        )
        button = ttk.Button(form, text="Отправить", style="Primary.TButton", command=lambda: self.run("command"))
        button.pack(side="right", padx=(6, 0))
        self.buttons["command"] = button

        feedback = ttk.Label(main, textvariable=self.feedback, style="Caption.TLabel", wraplength=360)
        feedback.grid(row=3, column=0, sticky="ew", pady=(5, 0))
        feedback.bind("<Configure>", lambda event: feedback.configure(wraplength=event.width))

    def focus_command(self, event=None):
        self.entry.focus_set()
        return "break"

    def set_ssh_status(self, state):
        self.connection_state = state
        label, color = SSH_STATES[state]
        self.ssh_status.set(f"●  {label}")
        self.ssh_badge.configure(foreground=color)

    def connect(self, remember=True):
        if self.operation is not None:
            return
        host = self.destination.get().strip()
        try:
            session = SshSession(host)
        except ValueError as error:
            if self.session is None:
                self.set_ssh_status("unavailable")
                self.set_status("")
            self.feedback.set(str(error))
            return
        if self.session is not None:
            self.session.close()
        if self.status_request is not None:
            self.status_request.cancel()
            self.status_request = None
        self.session = session
        self.clear_catalog()
        self.history.clear()
        self.entry.configure(values=[])
        self.console = Console(session)
        self.next_poll = 0
        self.set_ssh_status("connecting")
        self.set_status("", "Проверка сервера…")
        self.status_notice = ""
        self.feedback.set("")
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.log_prefix = ""
        self.output.configure(state="disabled")
        if remember:
            try:
                save_host(host)
            except OSError as error:
                self.feedback.set(f"Не удалось сохранить хост: {error}")

    def set_status(self, state, text=None):
        previous = self.server_state
        self.server_state = state
        if state != "running" and previous == "running":
            self.clear_catalog()
        if state == "running" and previous != state:
            if self.catalog_is_open():
                self.request_catalog()
            elif self.completion.armed:
                self.request_completion_catalog()
        self.update_catalog_window()
        label, color = STATES.get(state, (text or "Статус недоступен", MUTED))
        self.status.set(label)
        self.status_label.configure(foreground=color)
        self.update_controls()

    def catalog_is_open(self):
        return self.catalog_window is not None and self.catalog_window.winfo_exists()

    def show_catalog(self, event=None):
        if not self.catalog_is_open():
            self.catalog_window = CatalogWindow(self.root, lambda: self.request_catalog(force=True))
        self.catalog_window.present()
        self.request_catalog()
        self.update_catalog_window()
        return "break"

    def request_catalog(self, force=False):
        if self.server_state != "running" or self.catalog_request is not None:
            return
        if not self.command_catalog or force:
            self.catalog_error = ""
            self.catalog_request = self.executor.submit(load_catalog, self.session)
            self.update_catalog_window()

    def request_completion_catalog(self):
        if self.catalog_request is None and time.monotonic() >= self.next_completion_request:
            self.request_catalog()
            if self.catalog_request is not None:
                # Retry on a subsequent edit after a failed request, not on every keystroke.
                self.next_completion_request = time.monotonic() + 15

    def clear_catalog(self):
        if self.catalog_request is not None:
            self.catalog_request.cancel()
            self.catalog_request = None
        self.command_catalog = ()
        self.catalog_error = ""
        self.next_completion_request = 0
        self.completion.dismiss()

    def update_catalog_window(self):
        if not self.catalog_is_open():
            return
        refresh_enabled = self.server_state == "running" and self.catalog_request is None
        if self.catalog_request is not None:
            status = "Получение ответа от сервера…"
        elif self.connection_state == "unavailable":
            status = "Подключитесь по SSH, чтобы получить каталог."
        elif self.server_state in ("stopped", "unmanaged"):
            status = "Каталог доступен, когда сервер запущен через клиент."
        elif not refresh_enabled:
            status = "Проверка состояния сервера…"
        elif self.catalog_error:
            status = self.catalog_error
        elif self.command_catalog:
            status = f"Получено команд: {len(self.command_catalog)}"
        else:
            status = "Нажмите «Обновить», чтобы запросить команды."
        self.catalog_window.set_catalog(self.command_catalog, status, refresh_enabled)

    def finish_catalog_request(self):
        if self.catalog_request is None or not self.catalog_request.done():
            return
        try:
            self.command_catalog = self.catalog_request.result()
        except (OSError, RuntimeError) as error:
            if str(error) == "Unknown action":
                self.catalog_error = "Контроллер на сервере нужно обновить для получения списка команд."
            else:
                self.catalog_error = str(error)
        self.catalog_request = None
        self.update_catalog_window()
        self.completion.refresh()

    def update_controls(self):
        busy = self.operation is not None
        self.connect_button.state(["disabled"] if busy else ["!disabled"])
        self.host_field.state(["disabled"] if busy else ["!disabled"])
        for action, button in self.buttons.items():
            required = "stopped" if action == "start" else "running"
            enabled = not busy and self.server_state == required
            button.state(["!disabled"] if enabled else ["disabled"])

    def run(self, action):
        if action == "command":
            self.completion.dismiss()
        button = self.buttons[action]
        if button.instate(["disabled"]):
            return
        command = None
        entry = self.entry.get()
        if action in ("players", "command"):
            command = "list" if action == "players" else entry.strip().removeprefix("/")
            if not command.strip():
                return
        if action in ("stop", "restart"):
            prompt = "Остановить сервер?" if action == "stop" else "Перезапустить сервер?"
            if not messagebox.askyesno("Minecraft Server Client", prompt, parent=self.root):
                return
            if button.instate(["disabled"]):
                return
        remote_action = "command" if command is not None else action
        future = self.executor.submit(self.session.send, remote_action, command)
        self.operation = (action, command, entry, future)
        self.feedback.set("Выполняется…")
        self.update_controls()

    def refresh(self):
        if self.operation is not None and self.operation[-1].done():
            self.finish_operation()
        if self.status_request is not None and self.status_request.done():
            try:
                state = self.status_request.result()
            except (OSError, RuntimeError) as error:
                self.set_ssh_status("unavailable")
                self.set_status("")
                self.report_status_notice(str(error))
            else:
                self.set_ssh_status("connected")
                if state in STATES:
                    self.set_status(state)
                    self.report_status_notice("")
                else:
                    self.set_status("")
                    self.report_status_notice(f"Неожиданный статус сервера: {state!r}")
            self.status_request = None
        if self.session and self.status_request is None and time.monotonic() >= self.next_poll:
            self.status_request = self.executor.submit(self.session.send, "status")
            self.next_poll = time.monotonic() + 3
        self.finish_catalog_request()
        if self.console:
            self.append_log(self.console.drain())
        self.root.after(100, self.refresh)

    def report_status_notice(self, message):
        if self.operation is None and (message or self.feedback.get() == self.status_notice):
            self.feedback.set(message)
            self.status_notice = message

    def finish_operation(self):
        action, command, entry, future = self.operation
        try:
            result = future.result()
        except Exception as error:
            self.feedback.set(str(error))
        else:
            self.feedback.set("\n".join(RESULTS.get(line, line) for line in result.splitlines()))
            if action == "command":
                self.history = [command] + [item for item in self.history if item != command][:29]
                self.entry.configure(values=self.history)
                if self.entry.get() == entry:
                    self.entry.set("")
        self.operation = None
        if action in ("start", "stop", "restart"):
            if self.status_request is not None:
                self.status_request.cancel()
                self.status_request = None
            self.set_status("", "Обновление статуса…")
            self.next_poll = 0
        self.update_controls()

    def append_log(self, text):
        if not text:
            return
        follow = self.output.yview()[1] >= 0.999
        self.output.configure(state="normal")
        segments, self.log_prefix, correction = split_log(text, self.log_prefix)
        if correction is not None:
            start = "end-1c linestart"
            for level in LOG_COLORS:
                self.output.tag_remove(level, start, "end-1c")
            self.output.tag_add(correction, start, "end-1c")
        chunks = [item for segment, level in segments for item in (segment, (level,))]
        self.output.insert("end", *chunks)
        excess = int(self.output.index("end-1c").split(".")[0]) - 5000
        if excess > 0:
            self.output.delete("1.0", f"{excess + 1}.0")
        if self.output.compare("end-1c - 1000000 chars", ">", "1.0"):
            self.output.delete("1.0", "end-1c - 1000000 chars")
        self.output.configure(state="disabled")
        if follow:
            self.scroll_to_end()

    def scroll_to_end(self):
        if self.autoscroll.get():
            self.output.see("end")

    def save_log(self):
        path = filedialog.asksaveasfilename(
            parent=self.root, defaultextension=".log",
            filetypes=[("Журнал", "*.log"), ("Текст", "*.txt")],
        )
        if path:
            try:
                Path(path).write_text(self.output.get("1.0", "end-1c"), encoding="utf-8")
            except OSError as error:
                self.feedback.set(f"Не удалось сохранить журнал: {error}")
            else:
                self.feedback.set(f"Журнал сохранён в {path}")

    def close(self):
        self.clear_catalog()
        if self.session is not None:
            self.session.close()
        self.executor.shutdown(wait=False, cancel_futures=True)
        self.root.destroy()
