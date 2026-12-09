import os
import unittest
from concurrent.futures import Future
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from mc_client.qt_window import MainWindow


class AssistantTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = MainWindow(None, demo=True)
        self.window.show()
        self.panel = self.window.assistant
        self.addCleanup(self.window.close)
        while self.window.tabs.count():
            self.window.close_tab(0)
        self.window.toggle_console()
        self.app.processEvents()

    def test_migrates_provider_without_losing_model(self):
        for old_provider, provider, connection in (
            ("app", "codex", "cli"), ("codex", "codex", "cli"),
            ("api", "codex", "api"), ("claude", "claude", "cli"),
        ):
            with self.subTest(old_provider=old_provider), TemporaryDirectory() as directory:
                settings = QSettings(os.path.join(directory, "assistant.ini"), QSettings.Format.IniFormat)
                settings.setValue("provider", old_provider)
                settings.setValue("model", "existing-model")
                with patch("mc_client.qt_assistant.QSettings", return_value=settings):
                    window = MainWindow(None, demo=True)
                try:
                    panel = window.assistant
                    self.assertEqual(panel.provider.count(), 2)
                    self.assertEqual(panel.provider.currentData(), provider)
                    self.assertEqual(settings.value("codexConnection", "cli"), connection)
                    self.assertEqual(settings.value("model"), "existing-model")
                finally:
                    window.close()
                    settings.sync()

    def test_visibility_transitions(self):
        self.assertTrue(self.panel.isVisible())
        self.window.open_file("server.properties", "motd=test")
        self.assertFalse(self.panel.isVisible())
        self.window.toggle_console()
        self.assertFalse(self.panel.isVisible())
        self.window.close_tab(0)
        self.assertFalse(self.panel.isVisible())
        self.window.toggle_console()
        self.assertTrue(self.panel.isVisible())

    def test_access_modes_and_declined_action(self):
        session = Mock()
        self.window.connection = Mock(session=session)
        self.addCleanup(setattr, self.window, "connection", None)
        self.panel.scope = self.panel.current_scope()
        result = dict(action="command", argument="say test", text="")
        with patch.object(self.panel.executor, "submit") as dispatch:
            with patch.object(self.panel, "confirm_action", return_value=False) as confirm:
                self.panel.apply_result(result, Event())
                confirm.assert_called_once()
                self.panel.mode.setCurrentIndex(1)
                self.panel.apply_result(result, Event())
                dispatch.assert_not_called()
                self.panel.mode.setCurrentIndex(2)
                self.panel.apply_result(result, Event())
                dispatch.assert_called_once()
                confirm.assert_called_once()

    def test_cancel_and_profile_change_discard_provider_results(self):
        for change in (False, True):
            with self.subTest(change=change):
                self.panel.scope = self.panel.current_scope()
                future = Future()
                future.set_running_or_notify_cancel()
                flag = Event()
                self.panel.set_job(future, flag, "provider")
                if change:
                    self.window.connection = Mock(session=Mock())
                    self.addCleanup(setattr, self.window, "connection", None)
                else:
                    self.panel.cancel_request()
                future.set_result(dict(reply="stale", action="restart", argument="", text=""))
                with patch.object(self.panel, "apply_result") as apply:
                    self.panel.poll()
                    apply.assert_not_called()
                self.assertTrue(flag.is_set())
                self.assertNotIn("stale", self.panel.transcript.toPlainText())
