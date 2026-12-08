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
from typing import TYPE_CHECKING

from platypus_cd.core.spec import Resources, ResourceValues

if TYPE_CHECKING:
    from platypus_cd.core.profile import Environment, Profile
    from platypus_cd.core.spec import ServiceSpec

__all__ = [
    "KNOWN_PLACEHOLDERS",
    "app_path",
    "effective_resources",
    "gitops_repo_url",
    "image_address",
    "substitute",
    "unknown_placeholders",
    "value_file_ref",
    "values_path",
]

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


def image_address(repository: str, registry_host: str) -> str:
    """Return the full image address without tag (Requirement 6.9, 6.10).

    The first segment of ``repository`` (before the first ``/``) is a
    registry host when it contains ``.`` or ``:`` or equals ``localhost``;
    then ``repository`` is used as it is. Otherwise, including a repository
    without ``/``, the result is ``registry_host/repository``.
    """
    first, sep, _ = repository.partition("/")
    if sep and ("." in first or ":" in first or first == "localhost"):
        return repository
    return f"{registry_host}/{repository}"


def effective_resources(spec: ServiceSpec, profile: Profile) -> Resources:
    """Return ``spec.resources`` with every unset field taken from the Profile.

    Defaults apply per field: an unset ``cpu`` or ``memory`` in ``requests``
    or ``limits`` gets the same field from ``Profile.defaults.resources``,
    and set fields keep the spec value (Requirement 6.7, 6.8). ``spec`` is
    not changed.
    """
    defaults = profile.defaults.resources

    def merge(section: str) -> ResourceValues:
        own = getattr(spec.resources, section)
        fallback = getattr(defaults, section)
        return ResourceValues(
            cpu=own.cpu if own.cpu is not None else fallback.cpu,
            memory=own.memory if own.memory is not None else fallback.memory,
        )

    return Resources(requests=merge("requests"), limits=merge("limits"))


def values_path(spec: ServiceSpec, profile: Profile, env: Environment) -> str:
    """Return the Helm values artefact path in the GitOps repo.

    Used by both the Helm adapter and the GitLab CI ``update-gitops`` job,
    so both always point to the same file (Requirement 10.2, 12.10).
    """
    return substitute(profile.gitops.values_path, spec.name, env.name)


def app_path(spec: ServiceSpec, profile: Profile, env: Environment) -> str:
    """Return the Argo ``Application`` artefact path (Requirement 11.1)."""
    return substitute(profile.gitops.app_path, spec.name, env.name)


def value_file_ref(values_path: str, chart_path: str) -> str:
    """Return the path from the ``chart_path`` folder to ``values_path``.

    Computed per segment without normalising (Requirement 11.7): split both
    on ``/``, count the shared leading segments ``k``, then emit ``..`` once
    per remaining chart segment followed by the remaining values segments.
    An empty result is ``.``. Inputs are relative paths without empty,
    ``.`` or ``..`` segments; Profile validation guarantees that (K-31).
    """
    chart = chart_path.split("/")
    values = values_path.split("/")
    k = 0
    for a, b in zip(chart, values, strict=False):
        if a != b:
            break
        k += 1
    parts = [".."] * (len(chart) - k) + values[k:]
    return "/".join(parts) if parts else "."


def gitops_repo_url(profile: Profile) -> str:
    """Return ``<git.host_url>/<gitops.repo>.git`` (Requirement 11.5, 12.12)."""
    return f"{profile.git.host_url}/{profile.gitops.repo}.git"
