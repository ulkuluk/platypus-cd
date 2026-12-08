"""Property 1 of design engine-cli: valid input yields no ``error``."""

from __future__ import annotations

from hypothesis import given

from platypus_cd.core.engine import check
from platypus_cd.core.issues import Level
from strategies import Inputs, valid_inputs


# Feature: engine-cli, Property 1: Input valid tidak menghasilkan error
@given(valid_inputs())
def test_valid_inputs_yield_no_error(inputs: Inputs) -> None:
    """**Validates: Requirements 2.1, 4.4, 5.6, 6.1, 6.2**"""
    result = check(inputs.spec, inputs.profile, inputs.environment, [])

    errors = [issue for issue in result.issues if issue.level is Level.ERROR]
    assert errors == []
    # With no error the inputs count as valid (Req 4.4), even with warnings.
    assert result.spec is not None
    assert result.profile is not None
    assert result.environment is not None

    tag = inputs.spec["image"].get("tag")
    if tag is not None and tag != "latest":
        assert result.issues == ()
