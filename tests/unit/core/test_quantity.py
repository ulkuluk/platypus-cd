import re
from decimal import Decimal
from typing import Annotated

import pytest
from pydantic import Field, TypeAdapter, ValidationError

from platypus_cd.core.quantity import QUANTITY_PATTERN, parse_quantity

VALID = ["0", "500m", "0.5", "1Ki", "1.5Gi", "1e3", "1E3", "1e-3", "5.", ".5", "1E"]
INVALID = [
    "-1",
    "+1",
    "-500m",
    "1KB",
    "1ki",
    "1K",
    "1mi",
    "1 Gi",
    " 1",
    "1\n",
    "",
    ".",
    "m",
    "1e",
    "1.2.3",
    "1Kii",
    "1e3m",
    "0x10",
    "\uff11",  # fullwidth digit one
]


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ("500m", "0.5"),
        ("1Ki", "1024"),
        ("1e3", "1k"),
        ("1E3", "1000"),
        ("1.5Gi", "1610612736"),
        ("2Mi", "2097152"),
        ("100u", "0.0001"),
        ("1n", "0.000000001"),
        ("1E", "1e18"),
        ("5.", "5"),
        (".5", "500m"),
        ("1e-3", "1m"),
        ("1e+3", "1k"),
        ("1Ei", str(1024**6)),
        ("0.5Ei", str(1024**6 // 2)),
    ],
)
def test_equal_magnitudes(left, right):
    assert parse_quantity(left) == parse_quantity(right)


@pytest.mark.parametrize("zero", ["0", "0m", "0Ki", "0.0", "0e5"])
def test_zero_is_valid(zero):
    assert re.fullmatch(QUANTITY_PATTERN, zero)
    assert parse_quantity(zero) == 0


def test_exact_values():
    assert parse_quantity("500m") == Decimal("0.5")
    assert parse_quantity("1Ki") == Decimal(1024)
    assert parse_quantity("123Mi") == parse_quantity("128974848")
    assert parse_quantity("123Mi") < parse_quantity("129e6")
    # Text order would put "1Gi" before "900Mi"; magnitude does not.
    assert parse_quantity("900Mi") < parse_quantity("1Gi")


def test_exact_for_long_inputs():
    # More digits than the default 28-digit Decimal context must not round.
    base = "1" * 40
    assert parse_quantity(base + "Ki") < parse_quantity(base[:-1] + "2Ki")


@pytest.mark.parametrize("bad", INVALID)
def test_invalid_rejected_by_pattern(bad):
    assert re.fullmatch(QUANTITY_PATTERN, bad) is None
    with pytest.raises(ValueError):
        parse_quantity(bad)


def test_pattern_is_anchored_plain_regex():
    assert QUANTITY_PATTERN.startswith("^")
    assert QUANTITY_PATTERN.endswith("$")
    assert "(?" not in QUANTITY_PATTERN
    assert "\\Z" not in QUANTITY_PATTERN


def test_pattern_works_in_pydantic_field():
    # Pydantic checks Field(pattern=...) with its own regex engine and
    # search semantics, the same way the spec models will use it.
    adapter = TypeAdapter(Annotated[str, Field(pattern=QUANTITY_PATTERN)])
    for good in VALID:
        assert adapter.validate_python(good) == good
    for bad in INVALID:
        with pytest.raises(ValidationError):
            adapter.validate_python(bad)


def test_exponent_out_of_range():
    with pytest.raises(ValueError):
        parse_quantity("1e99999999999999999999")


def test_non_str_rejected():
    with pytest.raises(TypeError):
        parse_quantity(1)  # type: ignore[arg-type]
