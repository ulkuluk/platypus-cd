"""Profile v1: every infra-specific value, as strict Pydantic models.

The Profile holds everything that differs between infrastructures (invariant
5). It never holds tokens or credentials, so unknown keys such as
``git.token`` are rejected (Requirement 6.11). The Profile is validated with
the Pydantic model ``Profile`` only; no Profile JSON Schema is committed in
Phase 1 (Requirement 6.16).

Per-field rules from the Profile table in design engine-cli live here:
types without coercion, required fields, patterns, lengths, and at least one
environment. Rules that look at more than one field live in
``spec_validation``: known pattern placeholders (``{service}``, ``{env}``),
unique environment names, environment selection, the substituted
``namespace_pattern`` being a DNS-1123 label, and the fields that are only
required when ``spec.secrets`` is not empty (``secrets.kind``,
``secret_path_pattern``; checked by the Helm adapter, K-22).

Every model uses ``ConfigDict(strict=True, extra="forbid")``. Optional fields
are stored as ``None`` when absent, but their annotation is the non-null type,
so an explicit ``null`` is rejected. Every required string is non-empty
(K-22).

GitOps paths are relative POSIX paths without empty segments, ``.`` or
``..`` (K-31, Bagian 7 poin 5). They are rejected, never normalised, so
``value_file_ref`` can compare segments directly.

Patterns are anchored with ``^...$`` and use only explicit character classes
(no lookaround, ``.``, or shorthand classes), so Python ``re``, the Rust
regex engine used by pydantic-core, and ECMA-262 agree.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from platypus_cd.core.quantity import QUANTITY_PATTERN
from platypus_cd.core.spec import (
    DEPLOY_BRANCH_PATTERN,
    HOST_MAX_LENGTH,
    HOST_PATTERN,
    NAME_PATTERN,
)

__all__ = [
    "CHART_PATH_PATTERN",
    "ENVIRONMENT_NAME_MAX_LENGTH",
    "GITOPS_BRANCH_PATTERN",
    "GITOPS_FILE_PATH_PATTERN",
    "GITOPS_REPO_PATTERN",
    "GIT_HOST_URL_PATTERN",
    "REGISTRY_HOST_PATTERN",
    "Argocd",
    "DefaultResourceValues",
    "DefaultResources",
    "Defaults",
    "Environment",
    "Git",
    "Gitops",
    "Profile",
    "Registry",
    "Secrets",
    "SelectedEnvironment",
]

# --- Patterns and limits -----------------------------------------------------

# Hostname label with upper case allowed (URL hosts are case-insensitive).
# Dotted IPv4 addresses match too. IPv6 literals are not supported.
_HOST_LABEL = r"[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?"
_HOSTNAME = rf"{_HOST_LABEL}(\.{_HOST_LABEL})*"
_PORT = r"(:[0-9]{1,5})?"

#: ``http(s)://`` + host + optional port; no path and no trailing "/" (K-31).
GIT_HOST_URL_PATTERN = rf"^https?://{_HOSTNAME}{_PORT}$"

#: Registry host with optional port, in the form Docker recognises as a
#: registry host: it contains "." or ":" or is ``localhost`` (same rule as
#: the first component of ``image.repository``, Requirement 6.9 and 6.10).
REGISTRY_HOST_PATTERN = (
    rf"^({_HOST_LABEL}(\.{_HOST_LABEL})+{_PORT}"
    rf"|{_HOSTNAME}:[0-9]{{1,5}}"
    r"|localhost)$"
)

# Repository segment from ``[A-Za-z0-9._-]``, any non-empty string except
# "." and "..".
_REPO_CHAR = r"[A-Za-z0-9._-]"
_REPO_SEGMENT = rf"(\.\.{_REPO_CHAR}+|\.?[A-Za-z0-9_-]{_REPO_CHAR}*)"
# Last segment: like ``_REPO_SEGMENT`` but not ending in ".git". Split by the
# last characters: a final non-dot other than "t"; a final "." (string not
# all dots, or at least three dots); or a final "t", "it", "git" whose
# preceding character breaks the ".git" suffix.
_REPO_LAST_SEGMENT = (
    rf"({_REPO_CHAR}*[A-Za-su-z0-9_-]"
    rf"|\.*[A-Za-z0-9_-]{_REPO_CHAR}*\."
    r"|\.\.\.+"
    rf"|{_REPO_CHAR}*[A-Za-hj-z0-9._-]t"
    rf"|{_REPO_CHAR}*[A-Za-fh-z0-9._-]it"
    rf"|{_REPO_CHAR}*[A-Za-z0-9_-]git"
    r"|t|it|git)"
)
#: Two or more segments separated by "/", not ending in ".git" (K-31).
GITOPS_REPO_PATTERN = rf"^{_REPO_SEGMENT}(/{_REPO_SEGMENT})*/{_REPO_LAST_SEGMENT}$"

#: Same rule as ``ci.deployBranch``.
GITOPS_BRANCH_PATTERN = DEPLOY_BRANCH_PATTERN

# Path segment over ``[A-Za-z0-9._-]`` without "." and "..".
_PATH_SEGMENT = rf"(\.\.{_REPO_CHAR}+|\.?[A-Za-z0-9_-]{_REPO_CHAR}*)"
#: Relative POSIX path without "/" at either end and without empty, "." or
#: ".." segments (K-31, Bagian 7 poin 5).
CHART_PATH_PATTERN = rf"^{_PATH_SEGMENT}(/{_PATH_SEGMENT})*$"

# Segments of ``values_path`` and ``app_path`` may also hold "{" and "}" for
# pattern placeholders. Which placeholders are known (``{service}``,
# ``{env}``) is checked in ``spec_validation`` so each field gets one Issue.
_PATTERN_CHAR = r"[A-Za-z0-9._{}-]"
_PATTERN_SEGMENT = rf"(\.\.{_PATTERN_CHAR}+|\.?[A-Za-z0-9_{{}}-]{_PATTERN_CHAR}*)"
#: Relative POSIX path ending in ".yaml", without a leading "/" and without
#: empty, "." or ".." segments (K-31).
GITOPS_FILE_PATH_PATTERN = rf"^({_PATTERN_SEGMENT}/)*{_PATTERN_CHAR}*\.yaml$"

#: ``{service}-{env}`` is at most 40 + 1 + 22 = 63 characters (K-21).
ENVIRONMENT_NAME_MAX_LENGTH = 22

# --- Building blocks ---------------------------------------------------------

_NonEmpty = Annotated[str, Field(min_length=1)]
_Quantity = Annotated[str, Field(pattern=QUANTITY_PATTERN)]


class _StrictModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


# --- Models ------------------------------------------------------------------


class Git(_StrictModel):
    host_url: Annotated[str, Field(pattern=GIT_HOST_URL_PATTERN)]


class Registry(_StrictModel):
    host: Annotated[str, Field(pattern=REGISTRY_HOST_PATTERN)]


class Gitops(_StrictModel):
    repo: Annotated[str, Field(pattern=GITOPS_REPO_PATTERN)]
    branch: Annotated[str, Field(pattern=GITOPS_BRANCH_PATTERN)]
    chart_path: Annotated[str, Field(pattern=CHART_PATH_PATTERN)]
    values_path: Annotated[str, Field(pattern=GITOPS_FILE_PATH_PATTERN)]
    app_path: Annotated[str, Field(pattern=GITOPS_FILE_PATH_PATTERN)]


class Argocd(_StrictModel):
    namespace: _NonEmpty
    project: _NonEmpty


class Secrets(_StrictModel):
    # Required only when ``spec.secrets`` is not empty (Helm adapter, K-22).
    kind: Literal["openbao", "vault"] = None
    # Not used in Phase 1.
    addr: str = None
    mount: str = None


class DefaultResourceValues(_StrictModel):
    cpu: _Quantity
    memory: _Quantity


class DefaultResources(_StrictModel):
    requests: DefaultResourceValues
    limits: DefaultResourceValues


class Defaults(_StrictModel):
    resources: DefaultResources


class Environment(_StrictModel):
    name: Annotated[
        str,
        Field(
            pattern=NAME_PATTERN,
            min_length=1,
            max_length=ENVIRONMENT_NAME_MAX_LENGTH,
        ),
    ]
    argocd_destination: _NonEmpty
    namespace_pattern: _NonEmpty
    domain_suffix: Annotated[
        str, Field(pattern=HOST_PATTERN, max_length=HOST_MAX_LENGTH)
    ]
    ingress_class: _NonEmpty
    # Required only when ``spec.secrets`` is not empty (Helm adapter, K-22).
    secret_path_pattern: _NonEmpty = None


class Profile(_StrictModel):
    git: Git
    registry: Registry
    gitops: Gitops
    argocd: Argocd
    # Every field inside is optional, so the section may be left out.
    secrets: Secrets = Field(default_factory=Secrets)
    defaults: Defaults
    enforce_domain_suffix: bool
    environments: Annotated[list[Environment], Field(min_length=1)]


@dataclass(frozen=True)
class SelectedEnvironment:
    """The environment chosen for a job and its position in the Profile.

    ``index`` is the position in ``Profile.environments``, used for Issue
    paths such as ``profile.environments[0].secret_path_pattern`` (K-23).
    """

    index: int
    env: Environment
