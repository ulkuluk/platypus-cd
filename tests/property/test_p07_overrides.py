"""Property 7: ``overrides`` content is free except for the forbidden keys.

Design engine-cli, Correctness Properties: for any random nested object (maps,
lists, strings, numbers, bools, ``null``) in ``overrides.helm`` and
``overrides.argocd``, ``check`` returns no Issue for a path below
``overrides`` when the object has no top-level key ``secrets`` (Helm) or
``project`` and ``destination`` (Argo). When it has forbidden keys, ``check``
returns exactly one ``error`` Issue per forbidden key, at that key's path.

The generated blocks reuse all three forbidden names as nested keys and as
top-level keys of the other section; those are allowed (K-19). The same data
is also checked against Skema_Spec, which accepts any content inside both
sections (Requirement 7.9).
"""

from __future__ import annotations

from typing import Any

from hypothesis import event, given
from hypothesis import strategies as st

from platypus_cd.core.engine import check
from platypus_cd.core.issues import Level, format_path
from platypus_cd.core.schema import spec_validator
from strategies import Inputs, tricky_str, valid_inputs

Data = dict[str, Any]

_FORBIDDEN: dict[str, tuple[str, ...]] = {
    "helm": ("secrets",),
    "argocd": ("project", "destination"),
}
_ALL_FORBIDDEN_NAMES = ("secrets", "project", "destination")

_KEY = st.one_of(
    st.sampled_from(_ALL_FORBIDDEN_NAMES),
    st.text(max_size=8),
    tricky_str(),
)
_SCALAR = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(),
    st.floats(allow_nan=False, allow_infinity=False),
    st.text(max_size=8),
    tricky_str(),
)
_NESTED = st.recursive(
    _SCALAR,
    lambda inner: st.one_of(
        st.lists(inner, max_size=3),
        st.dictionaries(_KEY, inner, max_size=3),
    ),
    max_leaves=8,
)


@st.composite
def _block(draw: st.DrawFn, section: str) -> tuple[Data, set[str]]:
    """A section map and the forbidden top-level keys it contains."""
    forbidden = _FORBIDDEN[section]
    allowed_key = _KEY.filter(lambda k: k not in forbidden)
    block: Data = draw(st.dictionaries(allowed_key, _NESTED, max_size=4))
    present = set(draw(st.lists(st.sampled_from(forbidden), unique=True)))
    for key in present:
        block[key] = draw(_NESTED)
    return block, present


@st.composite
def _cases(draw: st.DrawFn) -> tuple[Inputs, set[str]]:
    """Valid inputs whose ``overrides`` is replaced by random sections.

    Returns the inputs and the expected forbidden-key Issue paths.
    """
    inputs: Inputs = draw(valid_inputs())
    overrides: Data = {}
    expected: set[str] = set()
    for section in _FORBIDDEN:
        if draw(st.booleans()):
            block, present = draw(_block(section))
            overrides[section] = block
            expected |= {
                format_path("spec", ("overrides", section, key)) for key in present
            }
    spec = {**inputs.spec, "overrides": overrides}
    return Inputs(spec, inputs.profile, inputs.environment), expected


def _below_overrides(path: str) -> bool:
    prefix = "spec.overrides"
    return path == prefix or path.startswith((prefix + ".", prefix + "["))


# Feature: engine-cli, Property 7: Isi overrides bebas kecuali key terlarang
@given(case=_cases())
def test_p07_overrides_free_except_forbidden_keys(
    case: tuple[Inputs, set[str]],
) -> None:
    """**Validates: Requirements 2.16, 3.10, 3.11, 3.12, 7.9**"""
    inputs, expected = case
    event("forbidden keys present" if expected else "no forbidden keys")

    result = check(inputs.spec, inputs.profile, inputs.environment, [])
    found = [i for i in result.issues if _below_overrides(i.path)]

    assert all(i.level is Level.ERROR for i in found), found
    paths = [i.path for i in found]
    assert len(paths) == len(set(paths)), f"duplicate Issues: {paths}"
    assert set(paths) == expected

    schema_errors = [
        list(error.absolute_path) for error in spec_validator().iter_errors(inputs.spec)
    ]
    assert schema_errors == [], f"Skema_Spec rejects overrides: {schema_errors}"
