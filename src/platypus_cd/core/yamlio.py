"""YAML scalar style selection and ruamel.yaml configuration.

Template values reach Artefak text as single YAML scalars placed after
``key: `` or ``- `` (design engine-cli, Renderer steps 3 and 4). A string is
written so that consumers read back the same ``str`` under both YAML 1.2 and
YAML 1.1 rules, which keeps values such as ``yes``, ``on``, or ``08`` from
turning into bool or int (Requirement 9.9). ``scalar_style`` picks:

- ``"plain"`` when the string is non-empty, has no leading or trailing space,
  has no control character, and re-composing ``k: <s>`` and ``- <s>`` under
  YAML 1.2 and YAML 1.1 gives a plain ``str`` scalar equal to ``s``;
- ``"single"`` (single-quoted) when not plain but free of line breaks and
  control characters;
- ``"double"`` (double-quoted, escaped) otherwise.

The oracle composes the probe documents with ruamel.yaml's resolver instead
of constructing Python objects, so a scalar counts as a string only when its
resolved tag is ``tag:yaml.org,2002:str``. This also rejects ``=`` and
``<<``, whose tags are ``value`` and ``merge``. Probes are parsed from ``str``
in memory; nothing here opens files, so Core stays free of I/O.

``make_yaml`` builds the round-trip ``YAML`` object used to load Jinja2
output and dump Artefak: ``indent(mapping=2, sequence=4, offset=2)``, a large
``width`` so long lines are never folded, ``allow_unicode=True``, LF line
breaks, and no ``---`` (design engine-cli, Renderer steps 5 and 7).
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError
from ruamel.yaml.nodes import MappingNode, ScalarNode, SequenceNode

__all__ = [
    "ScalarStyle",
    "format_scalar",
    "make_yaml",
    "scalar_style",
]

ScalarStyle = Literal["plain", "single", "double"]

_STR_TAG = "tag:yaml.org,2002:str"
_VERSIONS = ((1, 2), (1, 1))

# Large enough that the emitter never folds a line, small enough to stay a
# plain int for ruamel.yaml's width arithmetic.
_WIDTH = 2**31 - 1

# Characters YAML treats as line breaks in 1.1 or 1.2, plus tab and BOM.
# Strings containing any of them, or any non-printable character, are always
# double-quoted with escapes.
_FORCE_DOUBLE = frozenset("\t\n\r\x85\u2028\u2029\ufeff")

_NAMED_ESCAPES = {
    "\x00": "\\0",
    "\x07": "\\a",
    "\x08": "\\b",
    "\t": "\\t",
    "\n": "\\n",
    "\x0b": "\\v",
    "\x0c": "\\f",
    "\r": "\\r",
    "\x1b": "\\e",
    '"': '\\"',
    "\\": "\\\\",
    "\x85": "\\N",
    "\u2028": "\\L",
    "\u2029": "\\P",
}


def _is_printable(ch: str) -> bool:
    """Return whether ``ch`` is in the YAML printable set, minus breaks."""
    code = ord(ch)
    return (
        0x20 <= code <= 0x7E
        or 0xA0 <= code <= 0xD7FF
        or 0xE000 <= code <= 0xFFFD
        or 0x10000 <= code <= 0x10FFFF
    )


def _has_control(s: str) -> bool:
    return any(ch in _FORCE_DOUBLE or not _is_printable(ch) for ch in s)


def _plain_scalar_value(node: object) -> str | None:
    if isinstance(node, ScalarNode) and node.style is None and node.tag == _STR_TAG:
        return node.value
    return None


def _roundtrips_plain(s: str, version: tuple[int, int]) -> bool:
    """Return whether ``k: <s>`` and ``- <s>`` compose back to plain ``s``."""
    loader = YAML(typ="safe", pure=True)
    loader.version = version
    try:
        mapping = loader.compose(f"k: {s}\n")
        sequence = loader.compose(f"- {s}\n")
    except YAMLError:
        return False
    if not (
        isinstance(mapping, MappingNode)
        and len(mapping.value) == 1
        and _plain_scalar_value(mapping.value[0][0]) == "k"
        and _plain_scalar_value(mapping.value[0][1]) == s
    ):
        return False
    return (
        isinstance(sequence, SequenceNode)
        and len(sequence.value) == 1
        and _plain_scalar_value(sequence.value[0]) == s
    )


@lru_cache(maxsize=4096)
def _style(s: str) -> ScalarStyle:
    if _has_control(s):
        return "double"
    if (
        s
        and s[0] != " "
        and s[-1] != " "
        and all(_roundtrips_plain(s, v) for v in _VERSIONS)
    ):
        return "plain"
    return "single"


def scalar_style(s: str) -> ScalarStyle:
    """Return the YAML scalar style that keeps ``s`` the same ``str``.

    The result is ``"plain"``, ``"single"``, or ``"double"`` following the
    rules in the module docstring. Raises ``TypeError`` if ``s`` is not a
    ``str``.
    """
    if not isinstance(s, str):
        raise TypeError("scalar must be str")
    return _style(s)


def _escape_double(s: str) -> str:
    parts: list[str] = []
    for ch in s:
        named = _NAMED_ESCAPES.get(ch)
        if named is not None:
            parts.append(named)
        elif ch in _FORCE_DOUBLE or not _is_printable(ch):
            code = ord(ch)
            if code <= 0xFF:
                parts.append(f"\\x{code:02X}")
            elif code <= 0xFFFF:
                parts.append(f"\\u{code:04X}")
            else:
                parts.append(f"\\U{code:08X}")
        else:
            parts.append(ch)
    return '"' + "".join(parts) + '"'


def format_scalar(s: str) -> str:
    """Return ``s`` as YAML scalar text in the style from ``scalar_style``.

    The text is meant to follow ``key: `` or ``- `` and end the line.
    Raises ``TypeError`` if ``s`` is not a ``str``.
    """
    style = scalar_style(s)
    if style == "plain":
        return s
    if style == "single":
        return "'" + s.replace("'", "''") + "'"
    return _escape_double(s)


def make_yaml() -> YAML:
    """Return a new round-trip ``YAML`` object configured for Artefak.

    Loading keeps quote styles (``preserve_quotes=True``). Dumping uses
    ``indent(mapping=2, sequence=4, offset=2)``, a width that never folds
    lines, ``allow_unicode=True``, ``\\n`` line breaks, and no document start
    marker or ``%YAML`` directive. A new object is returned on each call
    because ``YAML`` instances keep per-run state.
    """
    yaml = YAML(typ="rt", pure=True)
    yaml.preserve_quotes = True
    yaml.indent(mapping=2, sequence=4, offset=2)
    yaml.width = _WIDTH
    yaml.allow_unicode = True
    yaml.line_break = "\n"
    yaml.explicit_start = False
    yaml.explicit_end = False
    yaml.version = None
    return yaml
