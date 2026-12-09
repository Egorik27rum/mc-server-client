"""Discover instruction-only Agent Skills for the Minecraft assistant."""

from dataclasses import dataclass
from itertools import islice
from pathlib import Path
import re
import stat

SKILL_LIMIT = 24 * 1024
MAX_IMPORTS = 12
RELEVANT = re.compile(r"\b(?:minecraft|neoforge|paper(?:mc)?|spigot(?:mc)?)\b|майнкрафт",
                      re.IGNORECASE)


@dataclass(frozen=True)
class Skill:
    identifier: str
    name: str
    text: str
    suggested: bool = False


def from_text(identifier, text):
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("В начале SKILL.md нужны метаданные name и description.")
    try:
        end = lines.index("---", 1, 40)
    except ValueError:
        raise ValueError("В SKILL.md не закрыт блок метаданных.") from None
    metadata = "\n".join(lines[1:end])
    name = re.search(r"^name:[ \t]*([^\r\n]+)$", metadata, re.MULTILINE)
    description = re.search(r"^description:[ \t]*", metadata, re.MULTILINE)
    if not name or not description or not text.strip() or "\0" in text:
        raise ValueError("В SKILL.md нужны метаданные name и description.")
    label = name[1].strip().strip("\"'")[:100]
    if not label or not label.isprintable():
        raise ValueError("Некорректное имя навыка.")
    return Skill(identifier, label, text, bool(RELEVANT.search(metadata)))


def load_skill(path, identifier):
    if path.name != "SKILL.md" or not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError("Выберите обычный файл SKILL.md.")
    with path.open("rb") as source:
        data = source.read(SKILL_LIMIT + 1)
    if len(data) > SKILL_LIMIT:
        raise ValueError("Размер SKILL.md превышает 24 КиБ.")
    try:
        return from_text(identifier, data.decode("utf-8-sig"))
    except UnicodeError:
        raise ValueError("SKILL.md должен быть в UTF-8.") from None


def installed_skills(home):
    # The documented user directory only. Do not inspect CODEX_HOME or follow links.
    root = Path(home) / ".agents" / "skills"
    try:
        if root.resolve() != Path(home).resolve() / ".agents" / "skills":
            return []
        skills = []
        for folder in islice(root.iterdir(), 128):
            try:
                if stat.S_ISDIR(folder.lstat().st_mode) and not folder.is_junction():
                    skills.append(load_skill(folder / "SKILL.md", "installed:" + folder.name))
            except (OSError, ValueError):
                continue
        return sorted(skills, key=lambda skill: skill.name.casefold())
    except (OSError, RuntimeError):
        return []
