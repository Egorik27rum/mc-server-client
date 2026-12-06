"""Bounded log buffer with reconnection."""

from queue import Empty, Full, Queue
from threading import Thread


class Console:
    def __init__(self, session):
        self.session = session
        self.lines = Queue(maxsize=2048)
        Thread(target=self._follow, daemon=True).start()

    def drain(self):
        lines = []
        for _ in range(250):
            try:
                lines.append(self.lines.get_nowait())
            except Empty:
                break
        return "".join(lines)

    def _publish(self, line):
        while not self.session.closed.is_set():
            try:
                self.lines.put(line, timeout=0.25)
                return
            except Full:
                continue

    def _follow(self):
        while not self.session.closed.is_set():
            try:
                for line in self.session.logs():
                    self._publish(line)
            except (OSError, RuntimeError) as error:
                self._publish(f"[Журнал] {error}\n")
            if not self.session.closed.is_set():
                self._publish("[Журнал] Переподключение через 3 с.\n")
                self.session.closed.wait(3)
