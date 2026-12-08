"""Keyboard reference for the Qt workspace."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTableWidget, QTableWidgetItem, QVBoxLayout


SHORTCUTS = (
    ("F1", "Открыть справку по клавишам"),
    ("Ctrl+F", "Искать текст в редакторе, журнале или предпросмотре"),
    ("Enter / F3 / Shift+F3", "Поиск: следующее совпадение / предыдущее с Shift+F3"),
    ("Ctrl+H / Ctrl+G", "Замена / переход к строке"),
    ("Ctrl+P / Ctrl+O / Ctrl+Shift+F", "Открыть поиск файлов по имени или пути"),
    ("Enter в поиске файлов", "Искать по папкам сервера"),
    ("F5", "Обновить дерево файлов"),
    ("Enter / ПКМ по файлу", "Открыть файл / открыть контекстное меню"),
    ("Клавиша меню / Shift+F10", "Открыть меню выбранного элемента дерева"),
    ("Ctrl+S / Ctrl+W", "Сохранить файл / закрыть вкладку"),
    ("Ctrl+Tab / Ctrl+Shift+Tab", "Следующая / предыдущая вкладка"),
    ("Ctrl+A / Ctrl+C / Ctrl+X / Ctrl+V", "Выделить всё / копировать / вырезать / вставить текст"),
    ("Ctrl+Z / Ctrl+Y", "Отменить / повторить правку"),
    ("Ctrl+← / →; Ctrl+Home / End", "Перейти на слово; в начало или конец документа"),
    ("Shift с клавишами навигации", "Выделять текст при перемещении"),
    ("↑ / ↓ в строке команды", "Выбрать подсказку или листать историю"),
    ("Ctrl+↑ / ↓ в строке команды", "Листать историю при открытых подсказках"),
    ("Tab / Shift+Tab в строке команды", "Дополнить или перебрать варианты"),
    ("Enter в строке команды", "Отправить команду"),
    ("Esc", "Закрыть панель поиска в фокусе, подсказки или диалог"),
)


def show_keyboard_help(window):
    dialog = QDialog(window)
    dialog.setWindowTitle("Горячие клавиши")
    dialog.resize(705, 570)
    layout = QVBoxLayout(dialog)
    table = QTableWidget(len(SHORTCUTS), 2)
    table.setObjectName("shortcutTable")
    table.setHorizontalHeaderLabels(("Клавиши", "Действие"))
    table.verticalHeader().hide()
    table.verticalHeader().setMinimumSectionSize(24)
    table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    table.horizontalHeader().setStretchLastSection(True)
    table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
    table.setWordWrap(True)
    for row, values in enumerate(SHORTCUTS):
        for column, value in enumerate(values):
            item = QTableWidgetItem(value)
            item.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            if column == 0:
                item.setForeground(QColor("#55e5ca"))
            table.setItem(row, column, item)
    table.setColumnWidth(0, 234)
    table.resizeRowsToContents()
    layout.addWidget(table)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    buttons.button(QDialogButtonBox.StandardButton.Close).setText("Закрыть")
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    dialog.exec()
    dialog.deleteLater()
