"""A small console window for saving and running frequently used commands."""

from PySide6.QtWidgets import QDialog, QInputDialog, QMessageBox, QPushButton, QScrollArea, QVBoxLayout, QWidget

from .settings import load_quick_commands, save_quick_commands


class QuickCommands(QDialog):
    def __init__(self, parent, run_command):
        super().__init__(parent)
        self.run_command = run_command
        self.commands = load_quick_commands()
        self.buttons = []
        self.available = False
        self.setWindowTitle("Быстрые команды")
        self.resize(360, 250)
        layout = QVBoxLayout(self)
        add = QPushButton("Сохранить команду…")
        add.clicked.connect(self.add_command)
        layout.addWidget(add)
        scroll = QScrollArea(widgetResizable=True)
        layout.addWidget(scroll)
        body = QWidget()
        scroll.setWidget(body)
        self.command_list = QVBoxLayout(body)
        self.command_list.addStretch()
        for command in self.commands:
            self.add_button(command)

    def set_available(self, available):
        self.available = available
        for button in self.buttons:
            button.setEnabled(available)

    def add_button(self, command):
        title = "/" + command
        button = QPushButton(title if len(title) <= 42 else title[:39] + "…")
        button.setToolTip(title)
        button.setEnabled(self.available)
        button.clicked.connect(lambda: self.run_command(command))
        self.command_list.insertWidget(len(self.buttons), button)
        self.buttons.append(button)

    def add_command(self):
        value, accepted = QInputDialog.getText(self, "Сохранить команду", "Команда Minecraft")
        command = value.strip().removeprefix("/").strip()
        if not accepted or not command or command in self.commands:
            return
        if len(command) > 1024 or any(ord(char) < 32 or ord(char) == 127 for char in command):
            QMessageBox.warning(self, "Быстрые команды", "Введите одну команду длиной до 1024 символов.")
            return
        try:
            save_quick_commands([*self.commands, command])
        except OSError as error:
            QMessageBox.warning(self, "Быстрые команды", str(error))
            return
        self.commands.append(command)
        self.add_button(command)
