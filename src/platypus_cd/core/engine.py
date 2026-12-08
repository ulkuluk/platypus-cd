"""Core entry points: ``check`` (and ``evaluate``, added in task 5.1).

``check`` runs Validator_Spec (``spec_validation.validate_inputs``, five
stages), then the ``validate`` operation of every Adapter when Validator_Spec
reported no ``error`` (design, Alur ``platypus validate``). It never calls
``render`` or ``apply`` (Requirement 8.2, K-5) and does no I/O: inputs and
results are in-memory objects (Requirement 8.1).

Adapters are run in list order, each independently:

- An Adapter whose ``contract_version`` is not in
  ``SUPPORTED_CONTRACT_VERSIONS`` is not called and yields one ``error`` at
  ``adapter.<name>`` (K-25).
- An exception raised by ``validate`` is not propagated. It yields one
  ``error`` at ``adapter.<name>`` that names the Adapter, the operation
  ``validate`` and the exception class; the exception text is never used,
  because it can hold input values (Requirement 8.7, K-18, invariant 1).
- ``validate`` must return a list or tuple of ``Issue`` whose path starts with
  ``spec``, ``profile`` or ``adapter`` and whose message is a non-empty
  string. Any other return value is treated as a failure of ``validate``
  with ``TypeError``, so malformed Adapter output never reaches the caller.

Adapters receive the ``ServiceSpec`` with the dynamic ``replicas.max``
default applied (Requirement 2.18) and the ``SelectedEnvironment`` (K-23).
All Issues are de-duplicated and sorted with ``issues.issue_sort_key``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from platypus_cd.core.contract import SUPPORTED_CONTRACT_VERSIONS, Adapter
from platypus_cd.core.issues import Issue, Level, format_path, normalize_issues
from platypus_cd.core.messages import Rule, message
from platypus_cd.core.profile import Profile, SelectedEnvironment
from platypus_cd.core.spec import ServiceSpec
from platypus_cd.core.spec_validation import validate_inputs

__all__ = ["CheckResult", "check"]

_ADAPTER_PREFIX = "adapter"
_ISSUE_ROOTS = ("spec", "profile", "adapter")


@dataclass(frozen=True)
class CheckResult:
    """Outcome of ``check``.

    ``spec``, ``profile`` and ``environment`` are the validated inputs. They
    are all ``None`` whenever ``issues`` holds an ``error``, so a caller that
    renders can only do so from inputs that passed every check.
    """

    issues: tuple[Issue, ...]
    spec: ServiceSpec | None
    profile: Profile | None
    environment: SelectedEnvironment | None

    @property
    def has_errors(self) -> bool:
        return any(issue.level is Level.ERROR for issue in self.issues)


def _has_error(issues: Sequence[Issue]) -> bool:
    return any(issue.level is Level.ERROR for issue in issues)


def _adapter_path(name: str) -> str:
    return format_path(_ADAPTER_PREFIX, (name,))


def _adapter_error(name: str, text: str) -> Issue:
    return Issue(level=Level.ERROR, path=_adapter_path(name), message=text)


def _valid_issue(item: object) -> bool:
    if not isinstance(item, Issue):
        return False
    if not isinstance(item.level, Level):
        return False
    if not isinstance(item.message, str) or not item.message:
        return False
    path = item.path
    return isinstance(path, str) and any(
        path == root or path.startswith((root + ".", root + "["))
        for root in _ISSUE_ROOTS
    )


def _checked_issues(result: object) -> tuple[Issue, ...]:
    if not isinstance(result, (list, tuple)) or not all(map(_valid_issue, result)):
        raise TypeError("adapter validate returned an invalid value")
    return tuple(result)


def _run_validate(
    adapter: Adapter,
    spec: ServiceSpec,
    profile: Profile,
    environment: SelectedEnvironment,
) -> tuple[Issue, ...]:
    name = adapter.name
    if getattr(adapter, "contract_version", None) not in SUPPORTED_CONTRACT_VERSIONS:
        text = message(Rule.UNSUPPORTED_CONTRACT_VERSION, adapter=name)
        return (_adapter_error(name, text),)
    try:
        return _checked_issues(adapter.validate(spec, profile, environment))
    except Exception as exc:  # noqa: BLE001 - isolate Adapter failures (Req 8.7)
        text = message(
            Rule.ADAPTER_FAILED,
            adapter=name,
            operation="validate",
            exception_class=type(exc).__name__,
        )
        return (_adapter_error(name, text),)


def check(
    spec_data: Mapping[str, object],
    profile_data: Mapping[str, object],
    environment: str,
    adapters: Sequence[Adapter],
) -> CheckResult:
    """Validate the inputs with Validator_Spec, then with every Adapter.

    Adapter ``validate`` runs only when Validator_Spec has no ``error``.
    """
    issues, spec, profile, selected = validate_inputs(
        spec_data, profile_data, environment
    )
    if spec is None or profile is None or selected is None:
        return CheckResult(issues=issues, spec=None, profile=None, environment=None)
    collected = list(issues)
    for adapter in adapters:
        collected.extend(_run_validate(adapter, spec, profile, selected))
    issues = normalize_issues(collected)
    if _has_error(issues):
        return CheckResult(issues=issues, spec=None, profile=None, environment=None)
    return CheckResult(issues=issues, spec=spec, profile=profile, environment=selected)
