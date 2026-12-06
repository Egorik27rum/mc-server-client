"""Command and literal argument completion from the server's help text."""

from dataclasses import dataclass
import re


LITERAL = r"[\w?.:/+-]+"
LITERAL_PATTERN = re.compile(LITERAL)
CHOICES_PATTERN = re.compile(rf"{LITERAL}(?:\|{LITERAL})*")


@dataclass(frozen=True)
class Suggestion:
    text: str
    start: int
    end: int

    def apply(self, value):
        result = value[:self.start] + self.text + value[self.end:]
        return result, self.start + len(self.text)


def _literal_slot(slot):
    if slot == "...":
        return (), False
    if LITERAL_PATTERN.fullmatch(slot):
        return (slot,), True
    closers = {"[": "]", "(": ")"}
    if slot and closers.get(slot[0]) == slot[-1] and CHOICES_PATTERN.fullmatch(slot[1:-1]):
        return tuple(slot[1:-1].split("|")), slot[0] == "("
    return (), False


def _arguments(command, previous):
    for syntax in command.syntax:
        parts = syntax.split()
        if not parts or parts[0].removeprefix("/") != command.name:
            continue
        slots = parts[1:]
        if len(slots) <= len(previous):
            continue
        for entered, slot in zip(previous, slots):
            choices, required = _literal_slot(slot)
            if not required or entered not in choices:
                break
        else:
            yield from _literal_slot(slots[len(previous)])[0]


def suggestions(commands, value, cursor):
    """Replace the current word and preserve all text outside it."""
    if not value.strip() or not value[:cursor].strip():
        return ()
    start = end = cursor
    while start and not value[start - 1].isspace():
        start -= 1
    while end < len(value) and not value[end].isspace():
        end += 1
    previous = value[:start].split()
    if previous:
        name, *arguments = previous
        command = next((item for item in commands if item.name == name.removeprefix("/")), None)
        candidates = set(_arguments(command, arguments)) if command else ()
    else:
        prefix = "/" if value[start:end].startswith("/") else ""
        candidates = {prefix + item.name for item in commands}
    typed = value[start:cursor].casefold()
    return tuple(
        Suggestion(candidate, start, end)
        for candidate in sorted(candidates, key=lambda text: (text.casefold(), text))
        if candidate.casefold().startswith(typed) and candidate != value[start:end]
    )
