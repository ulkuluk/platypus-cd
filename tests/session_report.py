"""Session report data shared between tests and the report hook (K-42).

Tests record their results in ``config.stash`` through the functions below.
The ``pytest_terminal_summary`` hook in ``tests/conftest.py`` (task 10.1)
reads the same keys to print the Fase 0 gate report and the duration per
Kasus_Positif. Recording never changes a test outcome.

A key that was never written means the producing test did not run in this
session; readers use ``config.stash.get(KEY, None)``.
"""

from __future__ import annotations

import pytest

__all__ = [
    "CASE_DURATIONS_KEY",
    "HELM_LINT_DEFAULTS_KEY",
    "SCHEMA_MATCHES_KEY",
    "record_case_duration",
    "record_helm_lint_defaults",
    "record_schema_comparison",
]

#: True when ``schemas/service-v1.json`` equals ``spec_json_schema_bytes()``.
SCHEMA_MATCHES_KEY = pytest.StashKey[bool]()

#: True when ``helm lint`` of the chart default values passed.
HELM_LINT_DEFAULTS_KEY = pytest.StashKey[bool]()

#: Seconds from the start of ``evaluate`` to the end of Validator_Output,
#: per Kasus_Positif name.
CASE_DURATIONS_KEY = pytest.StashKey[dict[str, float]]()


def record_schema_comparison(config: pytest.Config, *, matches: bool) -> None:
    """Record the result of comparing the committed Skema_Spec file."""
    config.stash[SCHEMA_MATCHES_KEY] = matches


def record_helm_lint_defaults(config: pytest.Config, *, passed: bool) -> None:
    """Record the result of ``helm lint`` with the chart default values."""
    config.stash[HELM_LINT_DEFAULTS_KEY] = passed


def record_case_duration(config: pytest.Config, case: str, seconds: float) -> None:
    """Record the render-and-validate duration of one Kasus_Positif."""
    config.stash.setdefault(CASE_DURATIONS_KEY, {})[case] = seconds
