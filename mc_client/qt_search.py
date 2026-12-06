"""Keyboard-driven text search shared by the workspace and read-only previews."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut, QTextCursor, QTextDocument
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget


class TextSearch(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.target = None
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.query = QLineEdit(placeholderText="Найти в тексте…")
        self.query.setClearButtonEnabled(True)
        self.status = QLabel()
        row.addWidget(self.query, 1)
        row.addWidget(self.status)
        for title, action in (("↑", lambda: self.find(True)), ("↓", self.find), ("×", self.dismiss)):
            button = QPushButton(title)
            button.setAutoDefault(False)
            button.clicked.connect(lambda checked=False, run=action: run())
            row.addWidget(button)
        self.query.returnPressed.connect(self.find)
        self.query.textEdited.connect(lambda: self.find(restart=True))
        self.replacement = QWidget()
        replace_row = QHBoxLayout(self.replacement)
        replace_row.setContentsMargins(0, 0, 0, 0)
        self.replacement_text = QLineEdit(placeholderText="Заменить на…")
        replace_button = QPushButton("Заменить")
        replace_button.setAutoDefault(False)
        replace_row.addWidget(self.replacement_text, 1)
        replace_row.addWidget(replace_button)
        replace_button.clicked.connect(self.replace_match)
        self.replacement_text.returnPressed.connect(self.replace_match)
        layout.addWidget(self.replacement)
        self.hide()

    def start(self, target, *, replace=False):
        self.target = target
        selected = target.textCursor().selectedText()
        if selected and "\u2029" not in selected and len(selected) <= 500:
            self.query.setText(selected)
        self.status.clear()
        self.replacement.setVisible(replace)
        self.show()
        self.query.setFocus()
        self.query.selectAll()

    def dismiss(self, *, focus=True):
        self.hide()
        if focus and self.target is not None:
            self.target.setFocus()
        self.target = None

    def find(self, backward=False, *, restart=False):
        if self.target is None or not self.query.text():
            self.status.clear()
            return
        flags = QTextDocument.FindFlag.FindBackward if backward else QTextDocument.FindFlag(0)
        origin = self.target.textCursor()
        if restart:
            origin.setPosition(origin.selectionStart())
        document = self.target.document()
        match = document.find(self.query.text(), origin, flags)
        if match.isNull():
            boundary = QTextCursor(document)
            if backward:
                boundary.movePosition(QTextCursor.MoveOperation.End)
            match = document.find(self.query.text(), boundary, flags)
        if not match.isNull():
            self.target.setTextCursor(match)
            self.target.ensureCursorVisible()
        self.status.setText("Нет совпадений" if match.isNull() else "")

    def replace_match(self):
        if self.target is None or self.target.isReadOnly() or not self.query.text():
            return
        cursor = self.target.textCursor()
        if cursor.selectedText().casefold() == self.query.text().casefold():
            cursor.insertText(self.replacement_text.text())
            self.target.setTextCursor(cursor)
        self.find()

    def bind(self, parent, start):
        for sequence, action in (
            (QKeySequence.StandardKey.Find, start),
            (QKeySequence.StandardKey.FindNext, self.find),
            (QKeySequence.StandardKey.FindPrevious, lambda: self.find(True)),
        ):
            QShortcut(QKeySequence(sequence), parent).activated.connect(action)
        escape = QShortcut(QKeySequence("Esc"), self)
        escape.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        escape.activated.connect(self.dismiss)
