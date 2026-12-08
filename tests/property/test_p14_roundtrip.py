"""Property 14 of design engine-cli: ``ServiceSpec`` survives ``to_data``.

The round-trip here is in memory only: ``to_data`` produces plain data that is
validated again. YAML serialization is not part of Property 14.
"""

from __future__ import annotations

from hypothesis import given

from platypus_cd.core.issues import Issue, Level
from platypus_cd.core.spec import ServiceSpec, to_data
from platypus_cd.core.spec_validation import validate_inputs, validate_spec_structure
from strategies import Inputs, valid_inputs


def _errors(issues: tuple[Issue, ...]) -> list[Issue]:
    return [issue for issue in issues if issue.level is Level.ERROR]


def _structure(data: object) -> ServiceSpec:
    """Validate ``data`` with stage 3 and require that it passes."""
    issues, spec = validate_spec_structure(data)
    assert _errors(issues) == []
    assert spec is not None
    return spec


# Feature: engine-cli, Property 14: Round-trip ServiceSpec
@given(valid_inputs())
def test_service_spec_round_trip(inputs: Inputs) -> None:
    """**Validates: Requirements 2.17**"""
    # The object straight from stage 3, with dynamic defaults still None.
    first = _structure(inputs.spec)
    data = to_data(first)
    second = _structure(data)
    assert second == first
    assert to_data(second) == data

    # The same data also passes all five stages with the same Profile.
    issues, validated, _profile, _env = validate_inputs(
        data, inputs.profile, inputs.environment
    )
    assert _errors(issues) == []
    assert validated is not None

    # The object from all five stages (``replicas.max`` default applied)
    # also comes back unchanged.
    again_issues, again, _profile, _env = validate_inputs(
        to_data(validated), inputs.profile, inputs.environment
    )
    assert _errors(again_issues) == []
    assert again == validated
