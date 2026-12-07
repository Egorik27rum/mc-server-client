import io
import os
import stat
import tarfile
import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock, patch
from zipfile import ZipFile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtTest import QTest
    from PySide6.QtGui import QContextMenuEvent
    from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QTableWidget, QTreeWidget

    from mc_client.qt_preview import PreviewDialog
    from mc_client.qt_window import MainWindow
    from mc_client.sftp_files import MAX_FILE_SIZE, ServerFiles
except ModuleNotFoundError as error:
    if error.name not in ("PySide6", "paramiko"):
        raise
    QApplication = None


@unittest.skipIf(QApplication is None, "requires Qt dependencies")
class FilePreviewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_workspace_shortcuts(self):
        window = MainWindow(None, demo=True)
        self.addCleanup(window.close)
        window.show()
        while window.file_pages():
            window.close_tab(0)
        page = window.open_file("test.txt", "alpha beta alpha")
        self.app.processEvents()
        QApplication.setActiveWindow(window)
        page.editor.setFocus()
        QTest.keyClick(page.editor, Qt.Key.Key_F, Qt.KeyboardModifier.ControlModifier)
        self.assertTrue(window.text_search.isVisible())
        QTest.keyClicks(window.text_search.query, "alpha")
        self.assertEqual(page.editor.textCursor().selectionStart(), 0)
        QTest.keyClick(window.text_search.query, Qt.Key.Key_F3)
        self.assertEqual(page.editor.textCursor().selectionStart(), 11)
        QTest.keyClick(window.text_search.query, Qt.Key.Key_Escape)
        self.assertFalse(window.text_search.isVisible())
        QTest.keyClick(page.editor, Qt.Key.Key_H, Qt.KeyboardModifier.ControlModifier)
        window.text_search.replacement_text.setText("gamma")
        window.text_search.replace_match()
        self.assertEqual(page.editor.raw_text(), "alpha beta gamma")
        second = window.open_file("other.txt", "delta")
        self.app.processEvents()
        second.editor.setFocus()
        ctrl, shift = Qt.KeyboardModifier.ControlModifier, Qt.KeyboardModifier.ShiftModifier
        QTest.keyClick(second.editor, Qt.Key.Key_Tab, ctrl)
        self.assertIs(window.tabs.currentWidget(), window.assistant)
        QTest.keyClick(window.assistant.prompt, Qt.Key.Key_Backtab, ctrl | shift)
        self.assertIs(window.tabs.currentWidget(), second)
        QTest.keyClick(second.editor, Qt.Key.Key_P, ctrl)
        self.assertTrue(window.filter.hasFocus())
        window.output.setFocus()
        QTest.keyClick(window.output, Qt.Key.Key_F, ctrl)
        self.assertIs(window.text_search.target, window.output)
        window.tabs.setCurrentWidget(page)
        page.editor.setFocus()
        page.editor.document().setModified(False)
        QTest.keyClick(page.editor, Qt.Key.Key_W, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(window.find_tab("test.txt", None), -1)

    def test_keyboard_reference_and_file_context_menu(self):
        window = MainWindow(None, demo=True)
        self.addCleanup(window.close)
        window.resize(720, 540)
        window.show()
        self.app.processEvents()
        self.assertTrue(window.keyboard_help.isVisible())
        self.assertLess(window.keyboard_help.geometry().right(), window.collapse_button.geometry().left())
        seen = []

        def inspect_help():
            dialog = QApplication.activeModalWidget()
            seen.append(dialog.findChild(QTableWidget).item(1, 0).text())
            dialog.reject()

        QTimer.singleShot(0, inspect_help)
        window.keyboard_help.click()
        self.assertEqual(seen, ["Ctrl+F"])

        tree = window.tree
        root = tree.topLevelItem(0)
        file_item = next(root.child(i) for i in range(root.childCount())
                         if root.child(i).data(0, Qt.ItemDataRole.UserRole))
        center = tree.visualItemRect(file_item).center()
        count = window.tabs.count()

        def inspect_menu():
            menu = QApplication.activePopupWidget()
            if isinstance(menu, QMenu):
                seen.extend(action.text() for action in menu.actions())
                menu.close()

        QTest.mouseClick(tree.viewport(), Qt.MouseButton.RightButton, pos=center)
        QTimer.singleShot(0, inspect_menu)
        QApplication.sendEvent(tree.viewport(), QContextMenuEvent(
            QContextMenuEvent.Reason.Mouse, center, tree.viewport().mapToGlobal(center)))
        self.assertIn("Копировать путь", seen)
        self.assertIn("Дублировать…", seen)
        self.assertEqual(window.tabs.count(), count)

    def test_file_context_duplicate_updates_tree(self):
        with patch("mc_client.qt_connection.Connection"):
            window = MainWindow("test")
        self.addCleanup(window.close)
        window.show()
        self.app.processEvents()
        workspace = window.files
        remote = Mock(session=SimpleNamespace(host="test"))
        remote.list.return_value = [("sample.txt", False), ("copy.txt", False)]
        workspace.files = remote
        workspace.replace_root([("sample.txt", False)])
        workspace.update_controls()
        tree = window.tree
        root = tree.topLevelItem(0)
        center = tree.visualItemRect(root.child(0)).center()
        invoked = []

        def choose_duplicate():
            menu = QApplication.activePopupWidget()
            entry = next(action for action in menu.actions() if action.text() == "Дублировать…")
            invoked.append(entry.isEnabled())
            entry.trigger()
            menu.close()

        with patch("mc_client.qt_file_menu.QInputDialog.getText", return_value=("copy.txt", True)):
            QTimer.singleShot(0, choose_duplicate)
            QApplication.sendEvent(tree.viewport(), QContextMenuEvent(
                QContextMenuEvent.Reason.Mouse, center, tree.viewport().mapToGlobal(center)))
        self.assertEqual(invoked, [True])
        self.assertIsNotNone(workspace.job)
        workspace.job[0].result(timeout=5)
        workspace.finish_job()
        remote.duplicate.assert_called_once_with("sample.txt", "copy.txt")
        workspace.job[0].result(timeout=5)
        workspace.finish_job()
        self.assertEqual(root.childCount(), 2)

    def test_assistant_tabs_attachments_and_permissions(self):
        window = MainWindow(None, demo=True)
        self.addCleanup(window.close)
        window.resize(720, 540)
        window.show()
        assistant = window.assistant
        file_page = window.open_file("assistant-test.txt", "max-players=37")
        window.tabs.setCurrentWidget(assistant)
        assistant.attach_editor(file_page)
        assistant.prompt.setPlainText("Черновик")
        assistant.toggle.click()
        self.assertTrue(assistant.body.isHidden())
        assistant.toggle.click()
        self.assertEqual(assistant.prompt.toPlainText(), "Черновик")
        self.assertEqual(assistant.attachments[file_page.path], "max-players=37")
        assistant.open_attachment(file_page.path)
        self.assertIs(window.tabs.currentWidget(), file_page)
        assistant.remove_attachment(file_page.path)
        self.assertEqual(assistant.attachments, {})

        session = Mock(host="test")
        window.connection = Mock(session=session)
        action = ("Сервер будет перезапущен", "restart", "")
        assistant.handle_response(session, "read-only", action)
        session.send.assert_not_called()
        self.assertIn("заблокировано", assistant.transcript.toPlainText())
        QTimer.singleShot(0, lambda: QApplication.activeModalWidget().button(
            QMessageBox.StandardButton.No).click())
        assistant.handle_response(session, "confirm", action)
        session.send.assert_not_called()
        self.assertIn("отменено", assistant.transcript.toPlainText())

        session.send.return_value = ""
        assistant.handle_response(session, "full", action)
        assistant.job[0].result(timeout=5)
        assistant.finish()
        session.send.assert_called_once_with("restart")

    def remote(self, data):
        class Sftp:
            def normalize(self, path):
                return "/home"

            def lstat(self, path):
                mode = stat.S_IFDIR if path == "/home/mc-server" else stat.S_IFREG
                return SimpleNamespace(st_mode=mode, st_size=len(data))

            def open(self, path, mode):
                return io.BytesIO(data)

        @contextmanager
        def connect(session, **options):
            yield Sftp()

        return patch("mc_client.sftp_files.open_sftp", connect)

    def test_large_utf8_file_pages_forward_and_back(self):
        data = ("я\n" * MAX_FILE_SIZE).encode()
        with self.remote(data):
            preview = ServerFiles(None).read_previewable("large.log")
        self.addCleanup(preview.close)
        dialog = PreviewDialog(None, "large.log", preview, archive=False)
        self.addCleanup(dialog.close_stream)
        self.assertTrue(dialog.text.isReadOnly())
        self.assertTrue(dialog.next.isEnabled())
        dialog.next.click()
        self.assertEqual(dialog.page, 1)
        self.assertTrue(dialog.text.toPlainText().startswith("я\n"))
        dialog.previous.click()
        self.assertEqual(dialog.page, 0)

    def test_archive_confirmation_and_cleanup(self):
        data = io.BytesIO()
        with ZipFile(data, "w") as archive:
            archive.writestr("folder/hello.txt", "Hello")
            archive.writestr("../outside.txt", "Skip")
        with patch("mc_client.qt_connection.Connection"):
            window = MainWindow("test")
        self.addCleanup(window.close)
        workspace = window.files
        workspace.files = ServerFiles(SimpleNamespace(host="test"))

        def answer(button):
            prompt = QApplication.activeModalWidget()
            prompt.button(button).click()

        QTimer.singleShot(0, lambda: answer(QMessageBox.StandardButton.No))
        workspace.open_path("sample.zip")
        self.assertIsNone(workspace.job)

        QTimer.singleShot(0, lambda: answer(QMessageBox.StandardButton.Yes))
        with self.remote(data.getvalue()):
            workspace.open_path("sample.zip")
            preview = workspace.job[0].result(timeout=5)
        seen = []

        def inspect():
            dialog = QApplication.activeModalWidget()
            tree = dialog.findChild(QTreeWidget)
            tree.setCurrentItem(tree.topLevelItem(0).child(0))
            seen.extend((tree.topLevelItemCount(), dialog.text.toPlainText()))
            dialog.accept()

        QTimer.singleShot(0, inspect)
        workspace.finish_job()
        self.assertEqual(seen, [1, "Hello"])
        self.assertFalse(preview.directory.exists())

    def test_tar_gzip_nested_entry(self):
        data = io.BytesIO()
        with tarfile.open(fileobj=data, mode="w:gz") as archive:
            entry = tarfile.TarInfo("folder/test.txt")
            entry.size = 4
            archive.addfile(entry, io.BytesIO(b"test"))
        with self.remote(data.getvalue()):
            preview = ServerFiles(None).read_previewable("sample.tar.gz", archive=True)
        self.addCleanup(preview.close)
        self.assertEqual(preview.entries[("folder", "test.txt")].read_bytes(), b"test")
