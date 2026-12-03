"""Tkinter client for a Minecraft server managed over OpenSSH."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from queue import Empty, Full, Queue
import shlex
import subprocess
from threading import Event, Thread


ACTIONS = {"status", "logs", "start", "stop", "restart", "command"}
OPERATION_TIMEOUT = 150


def ssh_args(host, action):
    if not host or host.startswith("-") or any(char.isspace() for char in host):
        raise ValueError("Укажите имя хоста из настроек OpenSSH.")
    if action not in ACTIONS:
        raise ValueError("Неизвестное действие.")
    remote = 'bash "$HOME/mc-server/serverctl.sh" ' + shlex.quote(action)
    return [
        "ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
        "-o", "ConnectTimeout=8", "-o", "ServerAliveInterval=10",
        "-o", "ServerAliveCountMax=2", host, remote,
    ]


def send_action(host, action, command=None):
    if action == "command":
        if not command or not command.strip() or any(
            ord(char) < 32 or ord(char) == 127 for char in command
        ):
            raise ValueError("Введите одну непустую команду Minecraft.")
        command += "\n"
    result = subprocess.run(
        ssh_args(host, action), input=command,
        stdin=subprocess.DEVNULL if command is None else None,
        capture_output=True, encoding="utf-8", errors="replace",
        timeout=OPERATION_TIMEOUT, check=False,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or f"Код выхода SSH {result.returncode}")
    return result.stdout.strip()


class Console:
    def __init__(self, host):
        self.host = host
        self.lines = Queue(maxsize=2048)
        self.closed = Event()
        self.process = None
        Thread(target=self.follow, daemon=True).start()

    def publish(self, line):
        while not self.closed.is_set():
            try:
                self.lines.put(line, timeout=0.25)
                return
            except Full:
                continue

    def follow(self):
        while not self.closed.is_set():
            try:
                with subprocess.Popen(
                    ssh_args(self.host, "logs"), stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    encoding="utf-8", errors="replace",
                ) as process:
                    self.process = process
                    if self.closed.is_set():
                        self.close()
                    for line in process.stdout:
                        if self.closed.is_set():
                            break
                        self.publish(line)
            except OSError as error:
                self.publish(f"[Консоль] {error}\n")
            finally:
                self.process = None
            if not self.closed.is_set():
                self.publish("[Консоль] Переподключение через 3 с.\n")
                self.closed.wait(3)

    def close(self):
        self.closed.set()
        if self.process is not None:
            try:
                self.process.terminate()
            except ProcessLookupError:
                pass


class App:
    def __init__(self, root, host):
        import tkinter as tk
        from tkinter import ttk
        from tkinter.scrolledtext import ScrolledText

        self.root = root
        self.host = host
        self.executor = ThreadPoolExecutor(max_workers=2)
        self.console = Console(host)
        self.operation = None
        self.status_request = None
        self.status = tk.StringVar(value="Подключение…")
        self.feedback = tk.StringVar()
        root.title(f"Minecraft · {host}")
        root.geometry("900x550")
        root.minsize(520, 320)
        root.protocol("WM_DELETE_WINDOW", self.close)

        panel = ttk.Frame(root, padding=12)
        panel.pack(fill="both", expand=True)
        toolbar = ttk.Frame(panel)
        toolbar.pack(fill="x")
        ttk.Label(toolbar, textvariable=self.status).pack(side="left")
        self.buttons = []
        for action, label in (("start", "Запустить"), ("stop", "Остановить"),
                              ("restart", "Перезапустить")):
            button = ttk.Button(toolbar, text=label, command=lambda name=action: self.run(name))
            button.pack(side="right", padx=(6, 0))
            self.buttons.append(button)

        self.output = ScrolledText(panel, state="disabled", wrap="none")
        self.output.pack(fill="both", expand=True, pady=8)
        form = ttk.Frame(panel)
        form.pack(fill="x")
        self.entry = ttk.Entry(form)
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Return>", lambda event: self.run("command"))
        button = ttk.Button(form, text="Отправить", command=lambda: self.run("command"))
        button.pack(side="right", padx=(6, 0))
        self.buttons.append(button)
        ttk.Label(panel, textvariable=self.feedback, wraplength=480).pack(anchor="w")

        self.poll()
        self.refresh()

    def run(self, action):
        if self.operation is not None:
            return
        command = None
        if action == "command":
            command = self.entry.get().strip().removeprefix("/")
            if not command.strip():
                return
        self.operation = (action, self.executor.submit(send_action, self.host, action, command))
        self.feedback.set("Выполняется…")
        for button in self.buttons:
            button.state(["disabled"])

    def poll(self):
        if self.status_request is None:
            self.status_request = self.executor.submit(send_action, self.host, "status")
        self.root.after(3000, self.poll)

    def refresh(self):
        if self.status_request is not None and self.status_request.done():
            try:
                status = self.status_request.result()
                self.status.set({
                    "running": "Сессия запущена",
                    "stopped": "Сервер остановлен",
                    "unmanaged": "Запущен вне tmux",
                }[status])
            except Exception as error:
                self.status.set("Статус недоступен")
                if self.operation is None:
                    self.feedback.set(str(error))
            self.status_request = None

        if self.operation is not None and self.operation[1].done():
            action, future = self.operation
            try:
                result = future.result()
                self.feedback.set(result)
                if action == "command":
                    self.entry.delete(0, "end")
            except Exception as error:
                self.feedback.set(str(error))
            self.operation = None
            for button in self.buttons:
                button.state(["!disabled"])

        lines = []
        for _ in range(250):
            try:
                lines.append(self.console.lines.get_nowait())
            except Empty:
                break
        if lines:
            at_bottom = self.output.yview()[1] >= 0.999
            self.output.configure(state="normal")
            self.output.insert("end", "".join(lines))
            excess = int(self.output.index("end-1c").split(".")[0]) - 5000
            if excess > 0:
                self.output.delete("1.0", f"{excess + 1}.0")
            self.output.configure(state="disabled")
            if at_bottom:
                self.output.see("end")
        self.root.after(100, self.refresh)

    def close(self):
        self.console.close()
        self.executor.shutdown(wait=False, cancel_futures=True)
        self.root.destroy()


def main():
    import tkinter as tk

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", help="SSH host alias or user@host")
    args = parser.parse_args()
    try:
        ssh_args(args.host, "status")
    except ValueError as error:
        parser.error(str(error))
    root = tk.Tk()
    App(root, args.host)
    root.mainloop()


if __name__ == "__main__":
    main()
