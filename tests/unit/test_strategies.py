"""Unit tests for the shared Hypothesis generators in ``tests/strategies.py``."""

from __future__ import annotations

import copy
import re

from hypothesis import given, settings

from platypus_cd.core.issues import Level
from platypus_cd.core.profile import Profile
from platypus_cd.core.spec import ServiceSpec
from platypus_cd.core.spec_validation import validate_inputs
from strategies import (
    CANARY_PREFIX,
    Inputs,
    Mutation,
    canary,
    profile_mutations,
    spec_mutations,
    tricky_str,
    valid_inputs,
)

LATEST_WARNING = ("warning", "spec.image.tag")


def _errors(inputs: Inputs) -> list[str]:
    issues, *_ = validate_inputs(inputs.spec, inputs.profile, inputs.environment)
    return [i.path for i in issues if i.level is Level.ERROR]


def test_ci_profile_is_loaded() -> None:
    current = settings.default
    assert current.max_examples >= 100
    assert current.derandomize is True
    assert current.deadline is None


@given(valid_inputs())
def test_valid_inputs_pass_models_and_validator(inputs: Inputs) -> None:
    ServiceSpec.model_validate(inputs.spec)
    profile = Profile.model_validate(inputs.profile)
    assert inputs.environment in [e.name for e in profile.environments]

    issues, spec, _profile, selected = validate_inputs(
        inputs.spec, inputs.profile, inputs.environment
    )
    found = [(i.level.value, i.path) for i in issues]
    tag = inputs.spec["image"].get("tag", "latest")
    if tag == "latest":
        assert found == [LATEST_WARNING]
    else:
        assert found == []
    assert spec is not None and selected is not None


def _check_catalog(catalog: tuple[Mutation, ...], inputs: Inputs, prefix: str) -> None:
    # Every mutation runs on every generated input, so each catalog entry is
    # checked against max_examples inputs without generating them per entry.
    before = copy.deepcopy(inputs)
    wrong = {}
    for mutation in catalog:
        mutated, path = mutation.apply(inputs)
        assert inputs == before, f"{mutation.name} changed its input"
        assert path.startswith(prefix), mutation.name
        errors = _errors(mutated)
        if errors != [path]:
            wrong[mutation.name] = (path, errors)
    assert wrong == {}


@given(valid_inputs())
def test_spec_mutations_give_one_error_at_their_path(inputs: Inputs) -> None:
    _check_catalog(spec_mutations(), inputs, "spec.")


@given(valid_inputs())
def test_profile_mutations_give_one_error_at_their_path(inputs: Inputs) -> None:
    _check_catalog(profile_mutations(), inputs, "profile.")


def test_mutation_names_are_unique() -> None:
    for catalog in (spec_mutations(), profile_mutations()):
        names = [m.name for m in catalog]
        assert len(names) == len(set(names))


@given(tricky_str())
def test_tricky_str_gives_str(value: str) -> None:
    assert isinstance(value, str)


def test_tricky_str_includes_every_listed_piece() -> None:
    from strategies import _TRICKY_PIECES

    for piece in (
        "{{",
        "{%",
        "{#",
        "true",
        "yes",
        "on",
        "null",
        "~",
        "08",
        "0x1F",
        "1e3",
        "2024-01-01",
        ": ",
        " #",
        "- ",
        "'",
        '"',
        "\n",
        "\t",
    ):
        assert any(piece in p for p in _TRICKY_PIECES), piece
    assert any(not p.isascii() for p in _TRICKY_PIECES)


@given(canary(), canary())
def test_canary_shape(first: str, second: str) -> None:
    for value in (first, second):
        assert re.fullmatch(re.escape(CANARY_PREFIX) + r"[0-9a-f]{32}", value)
    if first != second:
        assert first not in second
