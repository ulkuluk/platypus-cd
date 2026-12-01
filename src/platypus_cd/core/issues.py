"""Issue structure shared by Validator_Spec, Core, Adapters, and Validator_Output.

One ``Issue`` type is used everywhere (Requirement 5.1, 5.7). Paths follow the
notation of Requirement 5.2: map keys are written as ``.key`` and list indices
as ``[i]`` with base 0, for example ``spec.secrets[0]`` or
``spec.env.LOG_LEVEL``.

Issue order is deterministic (Requirement 5.4, design K-27). After duplicates
are removed, issues are sorted by ``(group, natural path, level, message)``.
Groups, in order:

1. ``profile``: paths ``profile`` and ``profile.*``, except the path below.
2. Environment selection: the path ``profile.environments`` exactly. Design
   (Validator_Spec stage 2) reports a missing Environment as one Issue with
   this path. Stage 2 only runs when stage 1 (Profile) has no ``error``, so a
   stage 1 Issue at that same path never appears together with the stage 2
   Issue. The group is therefore identified by path alone.
3. ``spec``: paths ``spec`` and ``spec.*``.
4. Adapter: paths ``adapter`` and ``adapter.*``.
5. Validator_Output: paths below ``app-repo/`` or ``gitops-repo/``.

Any other path sorts after all known groups.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum

__all__ = [
    "Issue",
    "Level",
    "format_path",
    "issue_sort_key",
    "natural_path_key",
    "normalize_issues",
]


class Level(StrEnum):
    ERROR = "error"
    WARNING = "warning"


@dataclass(frozen=True, slots=True)
class Issue:
    level: Level
    path: str
    message: str


def _escape_key(key: str) -> str:
    """Escape non-printable characters so terminal output stays intact."""
    if key.isprintable():
        return key
    out: list[str] = []
    for ch in key:
        if ch.isprintable():
            out.append(ch)
            continue
        code = ord(ch)
        if code <= 0xFF:
            out.append(f"\\x{code:02x}")
        elif code <= 0xFFFF:
            out.append(f"\\u{code:04x}")
        else:
            out.append(f"\\U{code:08x}")
    return "".join(out)


def format_path(prefix: str, parts: Sequence[str | int]) -> str:
    """Build an Issue path from a prefix and a sequence of keys and indices.

    ``str`` parts are map keys (``.key``), ``int`` parts are list indices
    (``[i]``, base 0). Non-printable characters in keys are escaped.
    """
    pieces = [prefix]
    for part in parts:
        if isinstance(part, bool):
            raise TypeError("path part must be str or int, not bool")
        if isinstance(part, int):
            if part < 0:
                raise ValueError("list index in path must be >= 0")
            pieces.append(f"[{part}]")
        elif isinstance(part, str):
            pieces.append("." + _escape_key(part))
        else:
            raise TypeError("path part must be str or int")
    return "".join(pieces)


_INDEX_RE = re.compile(r"\[(\d+)\]")

_GROUP_PROFILE = 0
_GROUP_ENVIRONMENT = 1
_GROUP_SPEC = 2
_GROUP_ADAPTER = 3
_GROUP_OUTPUT = 4
_GROUP_OTHER = 5

_ENVIRONMENT_PATH = "profile.environments"
_OUTPUT_PREFIXES = ("app-repo/", "gitops-repo/")

_LEVEL_ORDER = {Level.ERROR: 0, Level.WARNING: 1}


def _has_root(path: str, root: str) -> bool:
    return path == root or path.startswith((root + ".", root + "["))


def _group(path: str) -> int:
    if path == _ENVIRONMENT_PATH:
        return _GROUP_ENVIRONMENT
    if _has_root(path, "profile"):
        return _GROUP_PROFILE
    if _has_root(path, "spec"):
        return _GROUP_SPEC
    if _has_root(path, "adapter"):
        return _GROUP_ADAPTER
    if path.startswith(_OUTPUT_PREFIXES):
        return _GROUP_OUTPUT
    return _GROUP_OTHER


def natural_path_key(path: str) -> tuple[str | int, ...]:
    """Sort key that compares list indices as numbers (``[2]`` before ``[10]``).

    ``re.split`` with one capture group always yields text at even positions and
    index digits at odd positions, so tuple elements at the same position have
    the same type and compare safely.
    """
    tokens = _INDEX_RE.split(path)
    return tuple(int(tok) if i % 2 else tok for i, tok in enumerate(tokens))


def issue_sort_key(issue: Issue) -> tuple[int, tuple[str | int, ...], int, str]:
    return (
        _group(issue.path),
        natural_path_key(issue.path),
        _LEVEL_ORDER[issue.level],
        issue.message,
    )


def normalize_issues(issues: Iterable[Issue]) -> tuple[Issue, ...]:
    """Remove duplicate issues, then sort them deterministically."""
    unique = dict.fromkeys(issues)
    return tuple(sorted(unique, key=issue_sort_key))
