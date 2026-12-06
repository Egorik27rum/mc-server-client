"""Read-only local previews."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QSplitter,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from .qt_search import TextSearch


PAGE_SIZE = 64 * 1024


class PreviewDialog(QDialog):
    def __init__(self, parent, name, preview, *, archive):
        super().__init__(parent)
        self.setWindowTitle(name + " · Просмотр")
        self.resize(960, 650)
        self.stream = None
        layout = QVBoxLayout(self)
        splitter = QSplitter()
        layout.addWidget(splitter)
        pane = QWidget()
        column = QVBoxLayout(pane)
        self.search = TextSearch(self)
        self.search.bind(self, lambda: self.search.start(self.text))
        column.addWidget(self.search)
        self.text = QPlainTextEdit(readOnly=True)
        self.text.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        column.addWidget(self.text, 1)
        controls = QHBoxLayout()
        column.addLayout(controls)
        self.previous = QPushButton("Назад")
        self.next = QPushButton("Далее")
        self.status = QLabel()
        self.previous.clicked.connect(lambda: self.show_page(self.page - 1))
        self.next.clicked.connect(lambda: self.show_page(self.page + 1))
        controls.addWidget(self.status, 1)
        controls.addWidget(self.previous)
        controls.addWidget(self.next)
        if archive:
            tree = QTreeWidget()
            tree.setHeaderLabel("Содержимое архива")
            folders = {}
            for parts, local in sorted(preview.entries.items()):
                parent_item = tree
                for index, part in enumerate(parts, 1):
                    prefix = parts[:index]
                    if index < len(parts) or local is None:
                        if prefix not in folders:
                            folders[prefix] = QTreeWidgetItem(parent_item, [part])
                            folders[prefix].setChildIndicatorPolicy(
                                QTreeWidgetItem.ChildIndicatorPolicy.DontShowIndicatorWhenChildless)
                        parent_item = folders[prefix]
                    else:
                        item = QTreeWidgetItem(parent_item, [part])
                        item.setData(0, Qt.ItemDataRole.UserRole, str(local))
            tree.currentItemChanged.connect(
                lambda item, _: self.open_text(item.data(0, Qt.ItemDataRole.UserRole) if item else None))
            splitter.addWidget(tree)
            splitter.addWidget(pane)
            splitter.setSizes([280, 680])
            self.open_text(None)
            self.status.setText("Выберите файл" if preview.entries else "Архив пуст")
        else:
            splitter.addWidget(pane)
            self.open_text(preview.download)

    def open_text(self, path):
        self.close_stream()
        self.search.status.clear()
        self.text.clear()
        self.previous.setEnabled(False)
        self.next.setEnabled(False)
        if path is None:
            self.status.setText("Выберите файл")
            return
        try:
            self.stream = open(path, encoding="utf-8-sig")
        except OSError as error:
            self.status.setText(str(error))
            return
        self.positions = [0]
        self.show_page(0)

    def show_page(self, index):
        self.page = index
        try:
            self.stream.seek(self.positions[index])
            text = self.stream.read(PAGE_SIZE)
            if "\0" in text:
                raise ValueError
            next_position = self.stream.tell()
            has_more = bool(self.stream.read(1))
        except (UnicodeError, ValueError):
            text, has_more = "", False
            status = "Страница содержит двоичные данные или текст в кодировке, отличной от UTF-8"
        except OSError as error:
            text, has_more = "", False
            status = str(error)
        else:
            if has_more and len(self.positions) == index + 1:
                self.positions.append(next_position)
            status = f"Страница {index + 1} · Только чтение"
        self.text.setPlainText(text)
        self.status.setText(status)
        self.search.status.clear()
        self.previous.setEnabled(index > 0)
        self.next.setEnabled(has_more)

    def close_stream(self):
        if self.stream is not None:
            self.stream.close()
            self.stream = None
