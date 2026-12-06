"""Classify physical log lines using their structured level prefixes."""

import re


LOG_COLORS = {
    "error": "#f48771",
    "warning": "#e6ce79",
    "info": "#89d185",
    "neutral": "#eef3f6",
}

LEVELS = {
    "ERROR": "error",
    "FATAL": "error",
    "SEVERE": "error",
    "WARN": "warning",
    "WARNING": "warning",
    "INFO": "info",
    "NOTICE": "info",
}
LEVEL_PREFIX = re.compile(
    r"^(?:\[(?:\d{2}[A-Za-z]{3}\d{4} )?\d{2}:\d{2}:\d{2}(?:[.,]\d+)?\]"
    r"[ \t]+\[[^\[\]\r\n]+/(?P<minecraft>[A-Z]+)\]"
    r"|\[(?P<standalone>[A-Z]+)\])(?=[: \t]|$)"
)
PREFIX_LIMIT = 256


def log_level(line):
    match = LEVEL_PREFIX.match(line)
    if match is None:
        return "neutral"
    return LEVELS.get(match["minecraft"] or match["standalone"], "neutral")


def split_log(text, pending_prefix):
    """Return tagged text, the unfinished prefix and any correction to its old tag."""
    segments = []
    correction = None
    lines = text.split("\n")
    for index, line in enumerate(lines):
        prefix = (pending_prefix + line[:PREFIX_LIMIT])[:PREFIX_LIMIT]
        level = log_level(prefix)
        if index == 0 and pending_prefix and level != log_level(pending_prefix):
            correction = level

        terminated = index < len(lines) - 1
        segment = line + "\n" if terminated else line
        if segment:
            segments.append((segment, level))
        pending_prefix = "" if terminated else prefix

    return segments, pending_prefix, correction
