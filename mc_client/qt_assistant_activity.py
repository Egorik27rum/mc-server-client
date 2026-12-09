"""Expandable, profile-local view of operations performed by the client."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QKeySequence
from PySide6.QtWidgets import QApplication, QLabel, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget


STATUS = {
    "running": ("Выполняется", "#6ccaff"),
    "done": ("Готово", "#55e5ca"),
    "error": ("Ошибка", "#f48771"),
    "cancelled": ("Отменено", "#a4b7cf"),
}
TYPES = {
    "request": ("Провайдер", "#829ab7"),
    "web": ("HTTPS", "#6ccaff"),
    "file": ("Файл", "#55e5ca"),
    "console": ("Minecraft", "#e9c98e"),
}


class ActivityRow(QToolButton):
    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
        else:
            super().keyPressEvent(event)


class OperationTree(QTreeWidget):
    def keyPressEvent(self, event):
        current = self.currentItem()
        if current and event.matches(QKeySequence.StandardKey.Copy):
            QApplication.clipboard().setText(current.data(0, Qt.ItemDataRole.UserRole) or current.text(0))
        elif current and current.childCount() and event.key() in (
                Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            current.setExpanded(not current.isExpanded())
        else:
            super().keyPressEvent(event)


class AssistantActivity(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("assistantActivity")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        self.row = ActivityRow(self)
        self.row.setFixedHeight(30)
        self.row.setObjectName("assistantActivityRow")
        self.row.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.row.setCheckable(True)
        self.row.setAutoRaise(True)
        self.row.setArrowType(Qt.ArrowType.RightArrow)
        self.row.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        layout.addWidget(self.row)
        self.tree = OperationTree(self)
        self.tree.setObjectName("assistantActivityTree")
        self.tree.setAccessibleName("Операции ассистента")
        self.tree.setColumnCount(3)
        self.tree.setHeaderHidden(True)
        self.tree.setMaximumHeight(132)
        self.tree.setIndentation(14)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, self.tree.header().ResizeMode.Stretch)
        self.tree.setColumnWidth(1, 84)
        self.tree.setColumnWidth(2, 100)
        self.tree.itemClicked.connect(self.toggle_item)
        self.tree.setExpandsOnDoubleClick(False)
        self.tree.hide()
        self.row.toggled.connect(self.toggle)
        layout.addWidget(self.tree)
        self.hide()

    def toggle(self, expanded):
        self.row.setArrowType(Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow)
        self.tree.setVisible(expanded)

    @staticmethod
    def toggle_item(item, _column):
        if item.childCount():
            item.setExpanded(not item.isExpanded())

    def summary(self, detail):
        self.row.setText(detail)

    def begin(self, name, category):
        kind, color = TYPES[category]
        item = QTreeWidgetItem([name, kind, ""])
        item.setData(0, Qt.ItemDataRole.UserRole + 1, category)
        item.setToolTip(0, name)
        item.setForeground(1, QColor(color))
        self.tree.insertTopLevelItem(0, item)
        if self.tree.topLevelItemCount() > 24:
            self.tree.takeTopLevelItem(24)
        detail = QTreeWidgetItem()
        item.addChild(detail)
        detail.setFirstColumnSpanned(True)
        output = QLabel()
        output.setTextFormat(Qt.TextFormat.PlainText)
        output.setWordWrap(True)
        output.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        output.setContentsMargins(2, 4, 4, 4)
        self.tree.setItemWidget(detail, 0, output)
        self.show()
        self.finish(item, "running", "Операция запущена.")
        return item

    def finish(self, item, state, detail):
        status, color = STATUS[state]
        item.setText(2, status)
        item.setForeground(2, QColor(color))
        child = item.child(0)
        child.setData(0, Qt.ItemDataRole.UserRole, detail)
        output = self.tree.itemWidget(child, 0)
        output.setText(detail)
        output_color = color if state != "done" else item.foreground(1).color().name()
        output.setStyleSheet(f"QLabel {{ color: {output_color}; }}")
        child.setSizeHint(0, output.sizeHint())
        name = item.text(0)
        category = item.data(0, Qt.ItemDataRole.UserRole + 1)
        if state == "running":
            headline = "Думаю…" if category == "request" else f"{name} · выполняется"
        elif state == "done":
            headline = {
                "request": "Получен ответ",
                "web": "Прочитана страница",
                "file": "Выполнена операция с файлом",
                "console": "Выполнена операция Minecraft",
            }[category]
            if name.startswith("/"):
                headline = f"Отправлена команда {name}"
        else:
            headline = f"{name} · {status.lower()}"
        self.summary(headline)

    def clear(self):
        self.tree.clear()
        self.row.setChecked(False)
        self.row.setText("")
        self.hide()
