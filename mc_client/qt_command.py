"""Minecraft-style command suggestions and history for the Qt console."""

from PySide6.QtCore import QEvent, QPoint, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPainter, QSyntaxHighlighter
from PySide6.QtWidgets import QListWidget, QTextEdit

from .catalog import Command
from .completion import command_colors, suggestions


COMMON_SYNTAX = {
    "help": ("/help",),
    "list": ("/list [uuids]",),
    "say": ("/say <message>",),
    "time": ("/time set (day|noon|night|midnight)", "/time set <time>",
             "/time add <time>", "/time query (daytime|gametime|day)"),
    "weather": ("/weather (clear|rain|thunder) [<duration>]",),
    "gamemode": ("/gamemode (survival|creative|adventure|spectator) [<target>]",),
    "difficulty": ("/difficulty (peaceful|easy|normal|hard)",),
    "give": ("/give <target> <item> [<count>]",),
    "tp": ("/tp <target> <destination>",),
    "whitelist": ("/whitelist (on|off|list|add|remove|reload)",),
    "save-all": ("/save-all [flush]",),
    "stop": ("/stop",),
    "effect": ("/effect (clear|give) <target>",),
    "execute": ("/execute run <command>", "/execute (as|at) <target>",
                "/execute (if|unless) (biome|block|blocks|data|dimension|entity|function|items|loaded|predicate|score)",
                "/execute (if|unless) entity <target>"),
    "fill": ("/fill <from> <to> <block>",),
    "gamerule": ("/gamerule <rule> [<value>]",),
    "kill": ("/kill [<target>]",),
    "locate": ("/locate (biome|poi|structure) <id>",),
    "setblock": ("/setblock <pos> <block>",),
    "summon": ("/summon <entity_type> [<pos>]",),
    "teleport": ("/teleport <target> <destination>",),
}
COMMON_COMMANDS = tuple(Command(name, syntax) for name, syntax in COMMON_SYNTAX.items())


def utf16_length(value):
    return len(value.encode("utf-16-le")) // 2


class CommandHighlight(QSyntaxHighlighter):
    def __init__(self, field):
        super().__init__(field.document())
        self.field = field

    def highlightBlock(self, text):
        for start, end, color in command_colors(self.field.commands, text):
            self.setFormat(utf16_length(text[:start]), utf16_length(text[start:end]), QColor(color))


class CommandLine(QTextEdit):
    editing_command = Signal()
    requesting_suggestions = Signal(str, int)
    returnPressed = Signal()

    def __init__(self, overlay_parent):
        super().__init__()
        self.setObjectName("commandLine")
        self.setPlaceholderText("Введите команду…")
        self.setToolTip("↑ / ↓ — подсказки или история, Ctrl+↑ / ↓ — история, Tab / Shift+Tab — перебор")
        self.setAcceptRichText(False)
        self.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(0)
        self.commands = COMMON_COMMANDS
        self.history = []
        self.history_index = -1
        self.draft = ""
        self.matches = ()
        self.suggestion_revision = 0
        self.completion_base = None
        self.applied_row = None

        families = QFontDatabase.families()
        family = "Consolas" if "Consolas" in families else QFontDatabase.systemFont(
            QFontDatabase.SystemFont.FixedFont).family()
        font = QFont(family)
        font.setPixelSize(14)
        font.setKerning(False)
        self.setFont(font)
        self.setFixedHeight(self.fontMetrics().lineSpacing() + 14)
        self.popup = QListWidget(overlay_parent)
        self.popup.setFont(font)
        self.popup.setObjectName("commandSuggestions")
        self.popup.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.popup.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.popup.setStyleSheet(
            'QListWidget#commandSuggestions { background: #101010; color: #fff; border: 1px solid #454545; } '
            'QListWidget::item { padding: 3px 7px; } '
            'QListWidget::item:selected { color: #ffff55; background: #292929; } '
            'QScrollBar:vertical { width: 7px; background: #171717; } '
            'QScrollBar::handle:vertical { background: #555; min-height: 12px; } '
            'QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; } '
            'QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }')
        self.popup.itemClicked.connect(lambda item: self.accept(self.popup.row(item)))
        self.popup.currentRowChanged.connect(lambda: self.viewport().update())
        self.popup.hide()
        self.highlight = CommandHighlight(self)
        self.textChanged.connect(self.edited)

    def text(self):
        return self.document().toRawText()

    def setText(self, value):
        self.dismiss()
        self.replace_text(value)

    def clear(self):
        self.setText("")

    def replace_text(self, value, cursor=None):
        with QSignalBlocker(self):
            self.setPlainText(value)
            position = self.textCursor()
            position.setPosition(utf16_length(value if cursor is None else value[:cursor]))
            self.setTextCursor(position)
            self.highlight.rehighlight()
        self.ensureCursorVisible()

    def set_catalog(self, commands):
        merged = {command.name: command for command in COMMON_COMMANDS}
        for command in commands:
            base = merged.get(command.name)
            syntax = (*base.syntax, *command.syntax) if base else command.syntax
            merged[command.name] = Command(command.name, tuple(dict.fromkeys(syntax)), command.description)
        self.commands = tuple(merged.values())
        with QSignalBlocker(self):
            self.highlight.rehighlight()
        if self.hasFocus() and self.history_index == -1 and self.completion_base is None:
            self.refresh_suggestions()

    def edited(self):
        self.history_index = -1
        self.dismiss()
        self.refresh_suggestions()
        if self.text().strip():
            self.editing_command.emit()

    def refresh_suggestions(self):
        value = self.text()
        offset = self.textCursor().position() * 2
        prefix = value.encode("utf-16-le")[:offset].decode("utf-16-le", "ignore")
        self.show_suggestions(suggestions(self.commands, value, len(prefix)))
        if self.hasFocus() and prefix.strip():
            self.requesting_suggestions.emit(value, self.textCursor().position())

    def show_suggestions(self, matches):
        self.matches = matches
        self.popup.clear()
        if not self.matches or not self.hasFocus():
            self.popup.hide()
            return
        self.popup.addItems([item.text for item in self.matches])
        self.popup.setCurrentRow(0)
        self.place_popup()
        self.popup.show()
        self.popup.raise_()
        self.viewport().update()

    def place_popup(self):
        parent = self.popup.parentWidget()
        origin = self.mapTo(parent, QPoint())
        row = max(20, self.popup.sizeHintForRow(0))
        height = min(6, len(self.matches), max(1, (origin.y() - 3) // row)) * row + 2
        cursor = self.textCursor()
        cursor.setPosition(utf16_length(self.text()[:self.matches[0].start]))
        token = self.viewport().mapTo(parent, self.cursorRect(cursor).topLeft())
        width = min(self.width(), max(180, self.popup.sizeHintForColumn(0) + 24))
        x = max(origin.x(), min(token.x(), origin.x() + self.width() - width))
        self.popup.setGeometry(x, max(0, origin.y() - height - 2), width, height)

    def accept(self, index):
        if self.completion_base is None:
            self.completion_base = self.text()
        value, cursor = self.matches[index].apply(self.completion_base)
        self.replace_text(value, cursor)
        self.applied_row = index
        self.popup.setCurrentRow(index)
        self.popup.scrollToItem(self.popup.currentItem())

    def dismiss(self):
        self.suggestion_revision += 1
        self.completion_base = None
        self.applied_row = None
        self.popup.hide()
        self.viewport().update()

    def paintEvent(self, event):
        super().paintEvent(event)
        row = self.popup.currentRow()
        cursor = self.textCursor()
        if (not self.popup.isVisible() or self.completion_base is not None
                or not cursor.atEnd() or cursor.hasSelection() or not 0 <= row < len(self.matches)):
            return
        value = self.text()
        suggestion = self.matches[row]
        typed = value[suggestion.start:]
        if not suggestion.text.startswith(typed):
            return
        painter = QPainter(self.viewport())
        painter.setFont(self.font())
        painter.setPen(QColor("#808080"))
        start = self.cursorRect(cursor).topLeft()
        painter.drawText(start + QPoint(0, self.fontMetrics().ascent()), suggestion.text[len(typed):])

    def remember(self, command):
        self.history = [command, *(item for item in self.history if item != command)][:30]
        self.history_index = -1

    def reset_session(self):
        self.history.clear()
        self.history_index = -1
        self.draft = ""
        self.dismiss()
        self.set_catalog(())
        self.dismiss()

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            if self.popup.isVisible() and not event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                step = -1 if key == Qt.Key.Key_Up else 1
                self.popup.setCurrentRow((self.popup.currentRow() + step) % len(self.matches))
                self.popup.scrollToItem(self.popup.currentItem())
            elif self.history:
                if self.history_index == -1:
                    self.draft = self.text()
                step = 1 if key == Qt.Key.Key_Up else -1
                self.history_index = max(-1, min(len(self.history) - 1, self.history_index + step))
                self.setText(self.history[self.history_index] if self.history_index >= 0 else self.draft)
            return
        if key == Qt.Key.Key_Escape and self.popup.isVisible():
            self.dismiss()
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.dismiss()
            self.returnPressed.emit()
            return
        super().keyPressEvent(event)
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Home, Qt.Key.Key_End):
            self.dismiss()
            self.refresh_suggestions()

    def insertFromMimeData(self, source):
        self.insertPlainText(" ".join(source.text().splitlines()))

    def event(self, event):
        if event.type() == QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            if not self.popup.isVisible():
                self.refresh_suggestions()
            if self.popup.isVisible():
                row = self.popup.currentRow()
                backwards = (event.key() == Qt.Key.Key_Backtab or
                             event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                if self.applied_row == row:
                    row = (row + (-1 if backwards else 1)) % len(self.matches)
                elif backwards and self.applied_row is None and row == 0:
                    row = len(self.matches) - 1
                self.accept(row)
                return True
            return self.focusNextPrevChild(not (event.key() == Qt.Key.Key_Backtab or
                                               event.modifiers() & Qt.KeyboardModifier.ShiftModifier))
        return super().event(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        self.dismiss()
        self.refresh_suggestions()

    def focusOutEvent(self, event):
        self.dismiss()
        super().focusOutEvent(event)

    def hideEvent(self, event):
        self.dismiss()
        super().hideEvent(event)
