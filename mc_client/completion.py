"""Command and argument completion from help signatures."""

from dataclasses import dataclass
import re


LITERAL = r"[\w?.:/+-]+"
LITERAL_PATTERN = re.compile(LITERAL)
CHOICES_PATTERN = re.compile(rf"{LITERAL}(?:\|{LITERAL})*")
ARGUMENT_COLORS = ("#55ffff", "#ffff55", "#55ff55", "#ff55ff", "#ffaa00")
LITERAL_COLOR = "#aaaaaa"
ERROR_COLOR = "#ff5555"
GREEDY_ARGUMENTS = {"<message>", "<command>", "<reason>"}
SELECTORS = ("@a", "@e", "@n", "@p", "@r", "@s")
ARGUMENT_VALUES = {
    "gamemode": ("adventure", "creative", "spectator", "survival"),
    "target": SELECTORS,
    "targets": SELECTORS,
    "player": ("@a", "@p", "@r", "@s"),
    "players": ("@a", "@p", "@r", "@s"),
    "entities": SELECTORS,
}
PLACEHOLDER = re.compile(r"<(\w+)>")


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
        return ()
    if LITERAL_PATTERN.fullmatch(slot):
        return (slot,)
    closers = {"[": "]", "(": ")"}
    if slot and closers.get(slot[0]) == slot[-1] and CHOICES_PATTERN.fullmatch(slot[1:-1]):
        return tuple(slot[1:-1].split("|"))
    return ()


def _arguments(commands, command, previous):
    for syntax in command.syntax:
        parts = syntax.split()
        if not parts or parts[0].removeprefix("/") != command.name:
            continue
        slots = parts[1:]
        for index, (entered, slot) in enumerate(zip(previous, slots)):
            argument = slot.strip("[]")
            if argument == "<command>":
                nested = next((item for item in commands if item.name == entered), None)
                if nested:
                    yield from _arguments(commands, nested, previous[index + 1:])
                break
            choices = _literal_slot(slot)
            if (choices and entered not in choices) or argument in GREEDY_ARGUMENTS:
                break
        else:
            if len(slots) <= len(previous):
                continue
            slot = slots[len(previous)]
            yield from _literal_slot(slot)
            placeholder = PLACEHOLDER.fullmatch(slot.strip("[]"))
            if placeholder and placeholder[1] == "command":
                yield from (item.name for item in commands)
            elif placeholder:
                yield from ARGUMENT_VALUES.get(placeholder[1], ())


def suggestions(commands, value, cursor):
    """Replace the current word and preserve all text outside it."""
    if not value.strip() or not value[:cursor].strip():
        return ()
    start = end = cursor
    previous = []
    for token_start, token_end, token in command_tokens(value):
        if token_start <= cursor <= token_end:
            start, end = token_start, token_end
            break
        if token_end < cursor:
            previous.append(token)
    if previous:
        name, *arguments = previous
        command = next((item for item in commands if item.name == name.removeprefix("/")), None)
        candidates = set(_arguments(commands, command, arguments)) if command else ()
    else:
        prefix = "/" if value[start:end].startswith("/") else ""
        candidates = {prefix + item.name for item in commands}
    typed = value[start:cursor].casefold()
    return tuple(
        Suggestion(candidate, start, end)
        for candidate in sorted(candidates, key=lambda text: (text.casefold(), text))
        if candidate.casefold().startswith(typed) and candidate != value[start:end]
    )


def command_tokens(value):
    """Keep quoted strings and bracketed arguments together for highlighting."""
    start = None
    brackets = []
    quote = None
    escaped = False
    for index, character in enumerate(value):
        if character.isspace() and not brackets and not quote:
            if start is not None:
                yield start, index, value[start:index]
                start = None
            continue
        if start is None:
            start = index
        if quote:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == quote:
                quote = None
        elif character in ('"', "'"):
            quote = character
        elif character in "[{(":
            brackets.append({"[": "]", "{": "}", "(": ")"}[character])
        elif brackets and character == brackets[-1]:
            brackets.pop()
    if start is not None:
        yield start, len(value), value[start:]


def command_colors(commands, value):
    """Infer Java chat colors from known literals and help signatures."""
    tokens = iter(command_tokens(value))
    first = next(tokens, None)
    if first is None:
        return
    start, end, token = first
    name = token.removeprefix("/")
    command = next((item for item in commands if item.name == name), None)
    partial = not value[end:] and any(item.name.startswith(name.casefold()) for item in commands)
    yield start, end, LITERAL_COLOR if command or partial or not name else ERROR_COLOR
    if command is None:
        return
    syntaxes = [syntax.split()[1:] for syntax in command.syntax if syntax.startswith("/" + name)]
    argument = 0
    for index, (start, end, token) in enumerate(tokens):
        slots = [syntax[index] for syntax in syntaxes if len(syntax) > index]
        if syntaxes and not slots:
            yield start, len(value), ERROR_COLOR
            return
        if slots and all(slot in GREEDY_ARGUMENTS for slot in slots):
            yield start, len(value), ARGUMENT_COLORS[argument % len(ARGUMENT_COLORS)]
            return
        literal = False
        if slots:
            options = [_literal_slot(slot) for slot in slots]
            literal = any(token in choices for choices in options)
            if not literal and all(options):
                last_token_prefix = end == len(value) and any(
                    choice.startswith(token) for choices in options for choice in choices)
                if not last_token_prefix:
                    yield start, len(value), ERROR_COLOR
                    return
            syntaxes = [syntax for syntax in syntaxes if len(syntax) > index and
                        (not _literal_slot(syntax[index]) or token in _literal_slot(syntax[index]))]
        yield start, end, LITERAL_COLOR if literal else ARGUMENT_COLORS[argument % len(ARGUMENT_COLORS)]
        if not literal:
            argument += 1
