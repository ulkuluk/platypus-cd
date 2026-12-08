"""Property 6: the ``ServiceSpec`` model and Skema_Spec agree.

Design engine-cli, Correctness Properties: for raw spec data from an "almost
valid" generator (valid input with zero or more mutations), if the model
accepts the data then jsonschema validation against Skema_Spec accepts it as
well. Equivalently, data rejected by Skema_Spec is rejected by the model.

Only this direction is required. The opposite direction is allowed to differ
(design, tahap 3: a pattern ``^...$`` lets jsonschema accept a trailing
``\\n`` that the model's full match rejects; ``version: 1.0`` is accepted by
the schema's ``const`` and rejected by the strict model). Cross-field rules
live in neither the model nor the schema (design decision PT 3).
"""

from __future__ import annotations

import copy
from typing import Any

from hypothesis import event, given
from hypothesis import strategies as st
from pydantic import ValidationError

from platypus_cd.core.schema import spec_validator
from platypus_cd.core.spec import ServiceSpec
from strategies import Inputs, spec_mutations, tricky_str, valid_inputs

Data = dict[str, Any]

_SCALAR = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(-(2**31), 2**31),
    st.floats(allow_nan=False, allow_infinity=False),
    st.text(max_size=10),
    tricky_str(),
)
_JSON = st.recursive(
    _SCALAR,
    lambda children: st.one_of(
        st.lists(children, max_size=3),
        st.dictionaries(st.text(max_size=8), children, max_size=3),
    ),
    max_leaves=6,
)


def _locations(node: object, prefix: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
    """Every key and list index path inside ``node``, depth first."""
    found: list[tuple[Any, ...]] = []
    if isinstance(node, dict):
        children = list(node.items())
    elif isinstance(node, list):
        children = list(enumerate(node))
    else:
        return found
    for key, child in children:
        found.append((*prefix, key))
        found.extend(_locations(child, (*prefix, key)))
    return found


def _parent(spec: Data, loc: tuple[Any, ...]) -> Any:
    node: Any = spec
    for key in loc[:-1]:
        node = node[key]
    return node


@st.composite
def _almost_valid_specs(draw: st.DrawFn) -> Data:
    """A valid spec with zero or more catalog mutations and garbage edits."""
    inputs: Inputs = draw(valid_inputs())
    for mutation in draw(st.lists(st.sampled_from(spec_mutations()), max_size=4)):
        try:
            inputs, _ = mutation.apply(inputs)
        except (AttributeError, KeyError, TypeError, IndexError):
            # An earlier mutation reshaped the section this one edits.
            continue
    spec = copy.deepcopy(inputs.spec)
    for _ in range(draw(st.integers(0, 3))):
        locations = _locations(spec)
        if not locations:
            break
        loc = draw(st.sampled_from(locations))
        parent = _parent(spec, loc)
        if draw(st.booleans()) and isinstance(parent, dict):
            del parent[loc[-1]]
        else:
            parent[loc[-1]] = draw(_JSON)
    return spec


def _model_accepts(spec: Data) -> bool:
    try:
        ServiceSpec.model_validate(spec)
    except ValidationError:
        return False
    return True


# Feature: engine-cli, Property 6: Model dan Skema_Spec konsisten
@given(spec=_almost_valid_specs())
def test_p06_model_accepts_implies_schema_accepts(spec: Data) -> None:
    """**Validates: Requirements 7.4, 7.5**"""
    if not _model_accepts(spec):
        event("model rejects")
        return
    event("model accepts")
    errors = [
        (list(error.absolute_path), error.validator)
        for error in spec_validator().iter_errors(spec)
    ]
    assert errors == [], f"model accepts but Skema_Spec rejects: {errors}"
