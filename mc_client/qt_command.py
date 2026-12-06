"""History navigation and command suggestions for the Qt console."""

from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, Qt, Signal
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QLineEdit, QListWidget

from .catalog import Command
from .completion import suggestions


COMMON_COMMANDS = tuple(
    Command(syntax.split()[0].removeprefix("/"), (syntax,))
    for syntax in (
        "/help", "/list", "/say <message>", "/time (set|add|query)",
        "/weather (clear|rain|thunder)", "/gamemode (survival|creative|adventure|spectator)",
        "/difficulty (peaceful|easy|normal|hard)", "/give <player> <item>", "/tp <target>",
        "/whitelist (on|off|list|add|remove|reload)", "/save-all", "/stop",
    )
)


class CommandLine(QLineEdit):
    editing_command = Signal()

    def __init__(self, overlay_parent):
        super().__init__(placeholderText="Введите команду…")
        self.setToolTip("↑ / ↓ — история, Ctrl+↑ / ↓ — выбор подсказки, Tab — вставить")
        self.commands = COMMON_COMMANDS
        self.history = []
        self.history_index = -1
        self.draft = ""
        self.matches = ()
        self.popup = QListWidget(overlay_parent)
        self.popup.setObjectName("commandSuggestions")
        self.popup.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.popup.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.popup.setStyleSheet("QListWidget#commandSuggestions { background: #101010; color: #fff; "
                                 "border: 1px solid #454545; } "
                                 "QListWidget::item { padding: 3px 7px; } "
                                 "QListWidget::item:selected { color: #ffff55; background: #292929; } "
                                 "QScrollBar:vertical { width: 7px; background: #171717; } "
                                 "QScrollBar::handle:vertical { background: #555; min-height: 12px; } "
                                 "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; } "
                                 "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }")
        font_id = QFontDatabase.addApplicationFont(str(Path(__file__).with_name("assets") /
                                                        "PressStart2P-Regular.ttf"))
        families = QFontDatabase.applicationFontFamilies(font_id)
        self.popup.setFont(QFont(families[0] if families else "Consolas", 9))
        # The window stylesheet sets a universal UI font, so set the font at the list itself.
        self.popup.setStyleSheet(self.popup.styleSheet() + ' QListWidget { font-family: "' +
                                 self.popup.font().family() + '"; font-size: 11px; }')
        self.popup.itemClicked.connect(lambda item: self.accept(self.popup.row(item)))
        self.popup.hide()
        self.textEdited.connect(self.edited)
        self.textChanged.connect(lambda value: self.popup.hide() if not value else None)
        self.cursorPositionChanged.connect(lambda: self.place_popup() if self.popup.isVisible() else None)

    def set_catalog(self, commands):
        merged = {command.name: command for command in COMMON_COMMANDS}
        merged.update((command.name, command) for command in commands)
        self.commands = tuple(merged.values())
        if self.hasFocus() and self.history_index == -1:
            self.refresh_suggestions()

    def edited(self):
        self.history_index = -1
        self.refresh_suggestions()
        if self.text().strip():
            self.editing_command.emit()

    def refresh_suggestions(self):
        # QLineEdit reports a UTF-16 position, while the completion engine uses Python indices.
        prefix = self.text().encode("utf-16-le")[:self.cursorPosition() * 2].decode("utf-16-le", "ignore")
        self.matches = suggestions(self.commands, self.text(), len(prefix))[:12]
        self.popup.clear()
        if not self.matches or not self.hasFocus():
            self.popup.hide()
            return
        self.popup.addItems([item.text for item in self.matches])
        self.popup.setCurrentRow(0)
        self.place_popup()
        self.popup.show()
        self.popup.raise_()

    def place_popup(self):
        parent = self.popup.parentWidget()
        origin = self.mapTo(parent, QPoint())
        row = max(20, self.popup.sizeHintForRow(0))
        height = min(6, len(self.matches), max(1, (origin.y() - 3) // row)) * row + 2
        width = min(self.width(), max(180, self.popup.sizeHintForColumn(0) + 24))
        self.popup.setGeometry(origin.x(), max(0, origin.y() - height - 2), width, height)

    def accept(self, index):
        if 0 <= index < len(self.matches):
            value, cursor = self.matches[index].apply(self.text())
            self.setText(value)
            self.setCursorPosition(len(value[:cursor].encode("utf-16-le")) // 2)
        self.popup.hide()

    def remember(self, command):
        self.history = [command, *(item for item in self.history if item != command)][:30]
        self.history_index = -1

    def reset_session(self):
        self.history.clear()
        self.history_index = -1
        self.draft = ""
        self.set_catalog(())
        self.popup.hide()

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier and self.popup.isVisible():
                step = -1 if key == Qt.Key.Key_Up else 1
                self.popup.setCurrentRow((self.popup.currentRow() + step) % len(self.matches))
            elif self.history:
                if self.history_index == -1:
                    self.draft = self.text()
                step = 1 if key == Qt.Key.Key_Up else -1
                self.history_index = max(-1, min(len(self.history) - 1, self.history_index + step))
                self.setText(self.history[self.history_index] if self.history_index >= 0 else self.draft)
                self.popup.hide()
            return
        if key == Qt.Key.Key_Escape and self.popup.isVisible():
            self.popup.hide()
            return
        if key == Qt.Key.Key_Return or key == Qt.Key.Key_Enter:
            self.popup.hide()
        super().keyPressEvent(event)

    def event(self, event):
        # QWidget's focus traversal normally consumes Tab before keyPressEvent.
        if (event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Tab
                and self.popup.isVisible()):
            self.accept(self.popup.currentRow())
            return True
        return super().event(event)

    def focusOutEvent(self, event):
        self.popup.hide()
        super().focusOutEvent(event)

    def hideEvent(self, event):
        self.popup.hide()
        super().hideEvent(event)
