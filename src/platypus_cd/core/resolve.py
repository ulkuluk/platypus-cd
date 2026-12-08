"""Pure resolution helpers shared by the adapters and the spec validator.

Profile patterns (``gitops.values_path``, ``gitops.app_path``,
``environments[].namespace_pattern``, ``environments[].secret_path_pattern``)
may hold the placeholders ``{service}`` and ``{env}``, replaced by
``ServiceSpec.name`` and ``Environment.name`` (Requirement 6.6). Any other
placeholder is an error found by the spec validator (Requirement 6.14).

Substitution uses one regex pass instead of ``str.format``: it never looks
up attributes or indexes, and a value that itself contains ``{env}`` is not
substituted again.

Brace handling for ``unknown_placeholders``: every ``{...}`` without nested
braces other than ``{service}`` and ``{env}`` is reported, including
``{}``. A lone ``{`` or ``}`` that is not part of such a marker is reported
as ``"{"`` or ``"}"``, so ``{{service}}`` yields ``("{", "}")``. A pattern
without any unknown marker therefore substitutes to a string free of
braces.
"""

from __future__ import annotations

import re

__all__ = ["KNOWN_PLACEHOLDERS", "substitute", "unknown_placeholders"]

#: The only placeholders allowed in profile patterns.
KNOWN_PLACEHOLDERS = ("{service}", "{env}")

_KNOWN_RE = re.compile(r"\{(service|env)\}")
_MARKER_RE = re.compile(r"\{[^{}]*\}|[{}]")


def substitute(pattern: str, service: str, env: str) -> str:
    """Replace every ``{service}`` and ``{env}`` in ``pattern`` in one pass.

    Unknown placeholders are left as they are. Raises ``TypeError`` if any
    argument is not a ``str``.
    """
    for name, value in (("pattern", pattern), ("service", service), ("env", env)):
        if not isinstance(value, str):
            raise TypeError(f"{name} must be str")
    values = {"service": service, "env": env}
    return _KNOWN_RE.sub(lambda m: values[m.group(1)], pattern)


def unknown_placeholders(pattern: str) -> tuple[str, ...]:
    """Return the unknown markers in ``pattern``, unique, in first-seen order.

    An empty tuple means the pattern only uses ``{service}`` and ``{env}``.
    Raises ``TypeError`` if ``pattern`` is not a ``str``.
    """
    if not isinstance(pattern, str):
        raise TypeError("pattern must be str")
    found = (m.group(0) for m in _MARKER_RE.finditer(pattern))
    return tuple(dict.fromkeys(t for t in found if t not in KNOWN_PLACEHOLDERS))
