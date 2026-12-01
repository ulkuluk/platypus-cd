"""The single, versioned Kontrak_Adapter (invariant 3, design Core: Kontrak_Adapter).

Every Adapter has a ``name``, a ``contract_version``, and three operations:

- ``validate`` checks the Service_Spec and Profile for the selected
  Environment and returns a list of ``Issue`` (empty when there are no
  findings, Requirement 8.8).
- ``render`` returns a list of ``Artifact``, each with a relative path and
  text content (Requirement 8.9).
- ``apply`` is only for side effects on external systems (Requirement 8.10).
  Core never calls it (Requirement 8.2, K-5). Adapters without side effects
  implement it as a no-op returning ``Result(changed=False)``.

All three operations take the selected Environment as their third parameter,
which extends the 4.2 sketch so Adapters can build Issue paths that include
the Environment index (K-23).

``contract_version`` is a major-version integer string. Core only runs
Adapters whose version is in ``SUPPORTED_CONTRACT_VERSIONS`` (K-25).

An Adapter defined outside ``platypus_cd.core`` only needs to satisfy the
``Adapter`` Protocol structurally; no change in ``core/`` is needed
(Requirement 8.5). ``Adapter`` is ``runtime_checkable``, which verifies member
presence only; the engine checks ``contract_version`` itself.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from platypus_cd.core.artifacts import Artifact
from platypus_cd.core.issues import Issue
from platypus_cd.core.profile import Profile, SelectedEnvironment
from platypus_cd.core.spec import ServiceSpec

__all__ = [
    "CONTRACT_VERSION",
    "SUPPORTED_CONTRACT_VERSIONS",
    "Adapter",
    "ApplyContext",
    "Result",
]

CONTRACT_VERSION = "1"
SUPPORTED_CONTRACT_VERSIONS: frozenset[str] = frozenset({CONTRACT_VERSION})


@dataclass(frozen=True, slots=True)
class ApplyContext:
    """Context passed to ``apply``.

    It has no fields in contract version 1 because no Adapter in this spec
    has side effects. Fields are added when a side-effecting Adapter needs
    them. Secret values must never be stored here in a form that is logged
    or persisted (invariant 1).
    """


@dataclass(frozen=True, slots=True)
class Result:
    """Outcome of ``apply``: whether the external system was changed."""

    changed: bool


@runtime_checkable
class Adapter(Protocol):
    name: str
    contract_version: str

    def validate(
        self, spec: ServiceSpec, profile: Profile, environment: SelectedEnvironment
    ) -> list[Issue]: ...

    def render(
        self, spec: ServiceSpec, profile: Profile, environment: SelectedEnvironment
    ) -> list[Artifact]: ...

    def apply(
        self,
        spec: ServiceSpec,
        profile: Profile,
        environment: SelectedEnvironment,
        ctx: ApplyContext,
    ) -> Result: ...
