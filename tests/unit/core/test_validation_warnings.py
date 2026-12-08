"""Unit tests for Validator_Spec stage 4 (``latest`` tag warning, K-20)."""

from __future__ import annotations

import copy
from typing import Any

import pytest

from platypus_cd.core.issues import Issue, Level
from platypus_cd.core.messages import Rule, message
from platypus_cd.core.spec_validation import (
    validate_spec_structure,
    validate_spec_warnings,
)

SPEC: dict[str, Any] = {
    "version": 1,
    "name": "payment-api",
    "image": {"repository": "team/payment-api", "tag": "1.4.2"},
    "port": 8080,
}

LATEST_WARNING = Issue(
    level=Level.WARNING,
    path="spec.image.tag",
    message=message(Rule.LATEST_TAG),
)


def _spec(**image: object) -> dict[str, Any]:
    data = copy.deepcopy(SPEC)
    data["image"] = {"repository": "team/payment-api", **image}
    return data


def test_explicit_latest_warns_once() -> None:
    # Requirement 4.1
    assert validate_spec_warnings(_spec(tag="latest")) == (LATEST_WARNING,)


def test_missing_tag_warns_once() -> None:
    # Requirement 4.2: the default tag is ``latest``.
    assert validate_spec_warnings(_spec()) == (LATEST_WARNING,)


def test_message_names_latest() -> None:
    (issue,) = validate_spec_warnings(_spec(tag="latest"))
    assert "'latest'" in issue.message


@pytest.mark.parametrize("tag", ["Latest", "LATEST", "1.4.2", "latest-1", " latest"])
def test_other_tags_do_not_warn(tag: str) -> None:
    # Requirement 4.3: the match is exact and case-sensitive.
    assert validate_spec_warnings(_spec(tag=tag)) == ()


def test_warning_only_spec_is_valid() -> None:
    # Requirement 4.4: stage 3 has no error, so the spec stays valid.
    data = _spec(tag="latest")
    issues, spec = validate_spec_structure(data)
    assert issues == ()
    assert spec is not None
    assert all(i.level is Level.WARNING for i in validate_spec_warnings(data))


def test_warns_even_with_other_errors() -> None:
    # K-20: other errors do not suppress the warning.
    data = _spec()
    data["port"] = 0
    data["name"] = "Bad_Name"
    issues, spec = validate_spec_structure(data)
    assert spec is None
    assert any(i.level is Level.ERROR for i in issues)
    assert validate_spec_warnings(data) == (LATEST_WARNING,)


@pytest.mark.parametrize(
    "data",
    [
        [],
        "spec",
        None,
        {"version": 1},
        {"image": None},
        {"image": "team/payment-api:latest"},
        {"image": ["latest"]},
        {"image": {"repository": "team/payment-api", "tag": None}},
        {"image": {"repository": "team/payment-api", "tag": 1}},
        {"image": {"repository": "team/payment-api", "tag": ["latest"]}},
    ],
)
def test_no_warning_when_shape_does_not_apply(data: object) -> None:
    # Stage 4 runs only for a mapping ``image`` with a string or absent tag.
    assert validate_spec_warnings(data) == ()
