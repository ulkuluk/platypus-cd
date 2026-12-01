"""Artifact structure returned by Adapter ``render`` and by Core ``evaluate``.

Every Artifact carries exactly one target repo (Requirement 8.6). ``Repo``
values equal the subfolder names in the output location and in golden
``expected/``, so callers use ``f"{artifact.repo}/{artifact.path}"`` without
any extra mapping.

The constructor enforces the shape described in design (Core: Issue dan
Artifact, Requirement 8.9, 9.6):

- ``path`` is a relative POSIX path: not empty, no leading ``/``, no
  backslash, no Windows drive prefix, and every segment is non-empty and not
  ``.`` or ``..``.
- ``content`` uses LF line endings only (no ``\\r``) and ends with exactly one
  ``\\n``.

Validation uses plain string operations only, so Core stays free of I/O.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

__all__ = ["Artifact", "Repo"]


class Repo(StrEnum):
    APP = "app-repo"
    GITOPS = "gitops-repo"


_DRIVE_RE = re.compile(r"[A-Za-z]:")


def _check_path(path: str) -> None:
    if not isinstance(path, str):
        raise TypeError("artifact path must be str")
    if not path:
        raise ValueError("artifact path must not be empty")
    if path.startswith("/"):
        raise ValueError("artifact path must be relative")
    if "\\" in path or "\x00" in path:
        raise ValueError("artifact path must not contain backslash or NUL")
    if _DRIVE_RE.match(path):
        raise ValueError("artifact path must not start with a drive prefix")
    for segment in path.split("/"):
        if segment == "..":
            raise ValueError("artifact path must not contain '..' segments")
        if segment in ("", "."):
            raise ValueError("artifact path must not contain empty or '.' segments")


def _check_content(content: str) -> None:
    if not isinstance(content, str):
        raise TypeError("artifact content must be str")
    if "\r" in content:
        raise ValueError("artifact content must use LF line endings only")
    if not content.endswith("\n") or content.endswith("\n\n"):
        raise ValueError("artifact content must end with exactly one newline")


@dataclass(frozen=True, slots=True)
class Artifact:
    repo: Repo
    path: str
    content: str
    adapter: str

    def __post_init__(self) -> None:
        # Repo(...) raises ValueError for unknown values; it also turns a plain
        # "app-repo" string into the enum member so equality and hashing agree.
        object.__setattr__(self, "repo", Repo(self.repo))
        _check_path(self.path)
        _check_content(self.content)
