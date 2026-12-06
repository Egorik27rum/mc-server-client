"""Text editor widgets for the server workspace."""

from random import Random

from PySide6.QtCore import QPointF, QRect, Qt
from PySide6.QtGui import QColor, QPainter, QSyntaxHighlighter, QTextBlockFormat, QTextCursor, QTextFormat
from PySide6.QtWidgets import QTabWidget, QTextEdit, QWidget


def paint_background_dots(widget, dirty, top=0):
    area = dirty.intersected(widget.rect().adjusted(0, top, 0, 0))
    if area.isEmpty():
        return

    painter = QPainter(widget)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setClipRect(area)
    painter.setPen(Qt.PenStyle.NoPen)
    # Anchor the pattern to the viewport so it stays still during scrolling.
    for y in range(area.top() // 40 * 40, area.bottom() + 1, 40):
        row = Random(y)
        for x in range(0, area.right() + 1, 52):
            center = QPointF(x + row.randint(6, 45), y + row.randint(6, 33))
            radius = row.choice((.7, .9, 1.15))
            painter.setBrush(QColor(144, 182, 218, row.randint(24, 47)))
            painter.drawEllipse(center, radius, radius)


class EditorTabs(QTabWidget):
    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.count():
            paint_background_dots(self, event.rect(), top=40)


class Syntax(QSyntaxHighlighter):
    def highlightBlock(self, text):
        muted = QColor("#829ab7")
        key = QColor("#6ccaff")
        value = QColor("#55e5ca")
        stripped = text.lstrip()
        if stripped.startswith(("#", "!")):
            self.setFormat(0, len(text), muted)
        else:
            separator = text.find("=")
            if separator < 0:
                separator = text.find(":")
            if separator >= 0:
                self.setFormat(0, separator, key)
                self.setFormat(separator, len(text) - separator, value)


class Gutter(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def paintEvent(self, event):
        editor = self.editor
        painter = QPainter(self)
        block = editor.cursorForPosition(event.rect().topLeft()).block()
        cursor = QTextCursor(block)
        viewport_offset = editor.viewport().y() - self.y()
        while block.isValid():
            cursor.setPosition(block.position())
            top = editor.cursorRect(cursor).y() + viewport_offset - 3
            if top > event.rect().bottom():
                break
            if block.isVisible():
                if block == editor.textCursor().block():
                    painter.fillRect(0, top, self.width(), Editor.LINE_HEIGHT, QColor("#182437"))
                painter.setPen(QColor("#829ab7"))
                painter.drawText(QRect(0, top, self.width() - 13, Editor.LINE_HEIGHT),
                                 Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                                 str(block.blockNumber() + 1))
            block = block.next()


class Editor(QTextEdit):
    LINE_HEIGHT = 23

    def __init__(self, contents):
        super().__init__()
        self.setObjectName("editor")
        self.setAcceptRichText(False)
        self.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        self.document().setDocumentMargin(8)
        self.gutter = Gutter(self)
        self.setViewportMargins(46, 0, 0, 0)
        self.syntax = Syntax(self.document())
        self.load_text(contents)
        self.verticalScrollBar().valueChanged.connect(self.gutter.update)
        self.textChanged.connect(self.gutter.update)
        self.textChanged.connect(self.viewport().update)
        self.cursorPositionChanged.connect(self.highlight_line)
        self.highlight_line()

    def load_text(self, contents):
        self.setPlainText(contents)
        cursor = QTextCursor(self.document())
        cursor.select(QTextCursor.SelectionType.Document)
        line_format = QTextBlockFormat()
        line_format.setLineHeight(self.LINE_HEIGHT, QTextBlockFormat.LineHeightTypes.FixedHeight.value)
        cursor.mergeBlockFormat(line_format)
        self.document().clearUndoRedoStacks()
        self.document().setModified(False)

    def raw_text(self):
        return self.document().toRawText().replace("\u2028", "\n").replace("\u2029", "\n")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        rect = self.contentsRect()
        self.gutter.setGeometry(rect.x(), rect.y(), 46, rect.height())

    def paintEvent(self, event):
        super().paintEvent(event)
        end = QTextCursor(self.document())
        end.movePosition(QTextCursor.MoveOperation.End)
        top = max(0, self.cursorRect(end).bottom() + self.LINE_HEIGHT)
        paint_background_dots(self.viewport(), event.rect(), top)

    def scrollContentsBy(self, dx, dy):
        super().scrollContentsBy(dx, dy)
        self.viewport().update()

    def highlight_line(self):
        line = QTextEdit.ExtraSelection()
        line.cursor = self.textCursor()
        line.cursor.clearSelection()
        line.format.setBackground(QColor("#182437"))
        line.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
        self.setExtraSelections([line])
        self.gutter.update()


class Minimap(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedWidth(106)
        self.editor = None

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#121d30"))
        if self.editor is None:
            return
        block = self.editor.document().firstBlock()
        y = 9
        while block.isValid() and y < self.height():
            text = block.text()
            if text:
                width = min(len(text) * 2, 88)
                color = "#53677f" if text.lstrip().startswith("#") else "#30616c"
                painter.fillRect(8, y, width, 2, QColor(color))
            block = block.next()
            y += 5
