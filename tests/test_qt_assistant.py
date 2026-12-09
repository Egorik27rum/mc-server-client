import os
import unittest
from concurrent.futures import Future
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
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

    def test_research_reads_discovered_urls_and_continues_the_request(self):
        self.panel.scope = self.panel.current_scope()
        self.panel.mode.setCurrentIndex(1)
        flag = Event()
        result = dict(action="web_search", text="", argument="NeoForge documentation")
        with patch.object(self.panel, "start_web_search") as search:
            self.panel.apply_result(result, flag)
            search.assert_called_once_with("NeoForge documentation", flag)

        future = Future()
        future.set_result("https://docs.example.org/source")
        self.panel.set_job(future, flag, "search")
        with patch.object(self.panel, "ask_provider") as resume:
            self.panel.poll()
            resume.assert_called_once_with(flag)
        self.assertIn("https://docs.example.org/source", self.panel.history[-1]["content"])

        result.update(action="web_read", argument="https://docs.example.org/source")
        with patch.object(self.panel, "start_web_read") as read:
            self.panel.apply_result(result, flag)
            self.panel.apply_result(result, flag)
            read.assert_called_once_with(result["argument"], flag)

    def test_download_commit_respects_mode(self):
        with TemporaryDirectory() as directory:
            output = os.path.join(directory, "selected.txt")
            self.panel.mode.setCurrentIndex(1)
            self.panel.download_path = output
            self.panel.start_operation("Скачивание", "file")
            self.panel.complete_download(b"sample")
            self.assertFalse(os.path.exists(output))
            self.panel.mode.setCurrentIndex(2)
            self.panel.download_path = output
            self.panel.start_operation("Скачивание", "file")
            self.panel.complete_download(b"sample")
            with open(output, "rb") as source:
                self.assertEqual(source.read(), b"sample")
            self.assertIn("6", self.panel.activity.tree.topLevelItem(0).child(0).data(0, Qt.ItemDataRole.UserRole))

    def test_operation_disclosure_keyboard_and_secret_filter(self):
        view = self.panel.activity
        self.assertFalse(view.isVisible())
        self.panel.start_operation("Запрос к провайдеру", "request")
        self.assertTrue(view.isVisible())
        self.assertEqual(view.row.text(), "Думаю…")
        self.panel.finish_operation("done", "Ответ получен")
        self.assertEqual(view.row.text(), "Получен ответ")
        self.panel.start_operation("Состояние", "console")
        self.panel.finish_operation("done", self.panel.output_detail("running"))
        self.panel.start_operation("Чтение", "file")
        output = "enable-rcon=true\nrcon.password=sensitive-value\npvp=false"
        self.panel.finish_operation("done", self.panel.output_detail(output))
        QTest.keyClick(view.row, Qt.Key.Key_Return)
        self.assertTrue(view.tree.isVisible())
        newest = view.tree.topLevelItem(0)
        older = view.tree.topLevelItem(1)
        self.assertIn("pvp=false", newest.child(0).data(0, Qt.ItemDataRole.UserRole))
        self.assertNotIn("sensitive-value", newest.child(0).data(0, Qt.ItemDataRole.UserRole))
        self.assertIn("running", older.child(0).data(0, Qt.ItemDataRole.UserRole))
        view.tree.setCurrentItem(newest)
        QTest.keyClick(view.tree, Qt.Key.Key_Space)
        self.assertTrue(newest.isExpanded())
        self.assertFalse(older.isExpanded())
        self.panel.reset()
        self.assertEqual(view.tree.topLevelItemCount(), 0)
        self.assertFalse(view.tree.isVisible())
        self.assertFalse(view.isVisible())

    def test_models_use_separate_settings_and_existing_api_value(self):
        with TemporaryDirectory() as directory:
            self.panel.settings = QSettings(os.path.join(directory, "assistant.ini"), QSettings.Format.IniFormat)
            self.panel.settings.setValue("model", "existing-api")
            self.assertEqual(self.panel.model_selection("codex"), "")
            self.assertEqual(self.panel.model_selection("claude"), "")
            self.panel.settings.setValue("codexModel", "custom-codex")
            self.panel.settings.setValue("claudeModel", "sonnet")
            self.assertEqual(self.panel.model_selection("api"), "existing-api")
            self.assertEqual(self.panel.model_selection("codex"), "custom-codex")
            self.assertEqual(self.panel.model_selection("claude"), "sonnet")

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
