"""Persist the last selected OpenSSH alias."""

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


def settings_path():
    base = os.getenv("LOCALAPPDATA") or os.getenv("XDG_CONFIG_HOME")
    directory = Path(base) if base else Path.home() / ".config"
    return directory / "MinecraftServerClient" / "host.txt"


def load_host():
    try:
        return settings_path().read_text(encoding="utf-8").strip() or "mc-termux"
    except (OSError, UnicodeError):
        return "mc-termux"


def save_host(host):
    write_setting(settings_path(), host + "\n")


def load_quick_commands():
    path = settings_path().with_name("quick-commands.json")
    try:
        values = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(values, list):
        return []
    return list(dict.fromkeys(command for command in values if isinstance(command, str) and command))


def save_quick_commands(commands):
    write_setting(settings_path().with_name("quick-commands.json"),
                  json.dumps(commands, ensure_ascii=False, indent=2) + "\n")


def write_setting(path, contents):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as pending:
        temporary = Path(pending.name)
    try:
        temporary.write_text(contents, encoding="utf-8")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
