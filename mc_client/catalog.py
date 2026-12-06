"""Command metadata obtained from the server console's help response."""

from dataclasses import dataclass
import re


LOG_HELP = re.compile(
    r"^\[[^\]\r\n]+\]\s+\[Server thread/INFO\](?:\s+\[[^\]\r\n]+\])?:\s+"
    r"(?P<help>/[^\r\n]+)$",
)
DESCRIPTION_SEPARATOR = re.compile(r"\s+[—–-]\s+")
USAGE = re.compile(r"^/(?P<name>[\w?.-]+(?::[\w?.-]+)?)(?:\s+.*)?$")


@dataclass(frozen=True)
class Command:
    name: str
    syntax: tuple[str, ...]
    description: str = ""

    @property
    def group(self):
        namespace, separator, _ = self.name.partition(":")
        return namespace if separator else ""


def parse_catalog(log):
    """Return unique commands, with all reported syntax variants, by namespace/name."""
    usages = {}
    descriptions = {}
    for line in log.splitlines():
        message = LOG_HELP.fullmatch(line)
        if message is None:
            continue
        usage, *description = DESCRIPTION_SEPARATOR.split(message["help"].strip(), maxsplit=1)
        match = USAGE.fullmatch(usage)
        if match is None:
            continue
        name = match["name"]
        usages.setdefault(name, {})[usage] = None
        if description and description[0]:
            descriptions.setdefault(name, description[0])
    commands = (Command(name, tuple(variants), descriptions.get(name, ""))
                for name, variants in usages.items())
    return tuple(sorted(commands, key=lambda command: (command.group.casefold(), command.name.casefold())))


def load_catalog(session):
    """Read fresh help for a managed server through its SSH session."""
    commands = parse_catalog(session.send("catalog"))
    if not commands:
        raise RuntimeError("В журнале не найден ответ на help. Проверьте, завершилась ли загрузка сервера.")
    return commands
