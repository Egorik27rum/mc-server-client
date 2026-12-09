"""Manage the instructions Minecraft Server Client sends with assistant prompts."""

import json
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QFileDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QMessageBox, QPushButton, QVBoxLayout,
)

from .assistant_skills import MAX_IMPORTS, SKILL_LIMIT, from_text, installed_skills, load_skill


class SkillSelection:
    def __init__(self, settings):
        self.settings = settings

    def load(self):
        try:
            config = json.loads(self.settings.value("skills", "{}"))
        except (ValueError, TypeError):
            config = {}
        installed = installed_skills(Path.home())
        imported = []
        for record in config.get("imported", [])[:MAX_IMPORTS]:
            try:
                identifier, text = record
                if identifier.startswith("import:") and len(text.encode("utf-8")) <= SKILL_LIMIT:
                    imported.append(from_text(identifier, text))
            except (TypeError, AttributeError, ValueError):
                continue
        return installed, imported, config.get("enabled", {})

    def instructions(self):
        installed, imported, enabled = self.load()
        active = []
        size = 0
        for skill in imported + installed:
            if enabled.get(skill.identifier, skill.suggested):
                length = len(skill.text.encode("utf-8"))
                if size + length <= 48 * 1024:
                    active.append({"name": skill.name, "instructions": skill.text})
                    size += length
        return active

    def edit(self, parent):
        dialog = QDialog(parent)
        dialog.setWindowTitle("Навыки")
        dialog.resize(460, 340)
        layout = QVBoxLayout(dialog)
        note = QLabel("Выбранные SKILL.md передаются провайдеру как инструкции. "
                      "Суммарный лимит инструкций — 48 КиБ.")
        note.setWordWrap(True)
        layout.addWidget(note)
        listing = QListWidget()
        layout.addWidget(listing)
        installed, imported, enabled = self.load()

        def add_row(skill, origin):
            item = QListWidgetItem(f"{skill.name} · {origin}")
            item.setData(Qt.ItemDataRole.UserRole, skill.identifier)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if enabled.get(
                skill.identifier, skill.suggested) else Qt.CheckState.Unchecked)
            listing.addItem(item)

        for skill in installed:
            add_row(skill, "Codex")
        for skill in imported:
            add_row(skill, "Добавлен")

        def choose():
            if len(imported) >= MAX_IMPORTS:
                QMessageBox.information(dialog, "Навыки", "Можно добавить до 12 навыков.")
                return
            file, _ = QFileDialog.getOpenFileName(dialog, "Добавить навык", filter="SKILL.md (SKILL.md)")
            if not file:
                return
            try:
                skill = load_skill(Path(file), "import:" + uuid4().hex)
            except (OSError, ValueError) as error:
                QMessageBox.warning(dialog, "Навыки", str(error))
                return
            if any(previous.text == skill.text for previous in imported):
                return
            imported.append(skill)
            enabled[skill.identifier] = True
            add_row(skill, "Добавлен")

        def remove():
            row = listing.currentRow()
            if row < 0:
                return
            item = listing.item(row)
            identifier = item.data(Qt.ItemDataRole.UserRole)
            if identifier.startswith("installed:"):
                item.setCheckState(Qt.CheckState.Unchecked)
                return
            imported[:] = [skill for skill in imported if skill.identifier != identifier]
            enabled.pop(identifier, None)
            listing.takeItem(row)

        controls = QHBoxLayout()
        for title, slot in (("Добавить SKILL.md…", choose), ("Убрать", remove),
                            ("Готово", dialog.accept)):
            button = QPushButton(title)
            button.clicked.connect(slot)
            controls.addWidget(button)
        layout.addLayout(controls)
        if dialog.exec():
            for row in range(listing.count()):
                item = listing.item(row)
                enabled[item.data(Qt.ItemDataRole.UserRole)] = (
                    item.checkState() == Qt.CheckState.Checked)
            self.settings.setValue("skills", json.dumps({
                "imported": [[skill.identifier, skill.text] for skill in imported],
                "enabled": enabled,
            }, ensure_ascii=False))
