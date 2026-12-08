"""Property 9: quantities are compared by magnitude (design engine-cli).

For any ``requests`` and ``limits`` quantities for ``cpu`` and ``memory``,
each taken from the spec or from ``profile.defaults.resources``, ``check``
returns an ``error`` at ``spec.resources.limits.<field>`` exactly when the
limit is smaller than the request. Two spellings of the same magnitude
(``500m`` and ``0.5``, ``1Ki`` and ``1024``) never yield an error. When a
side comes from the Profile, the message says so (K-17).

The magnitude oracle here is independent of ``parse_quantity``: it reads the
digits and the suffix with ``fractions.Fraction``. Spellings of one magnitude
are produced by rendering an exact ``Fraction`` with a randomly chosen
suffix, so every suffix and number form is exercised on both sides.
Exponents stay small, so ``parse_quantity`` never overflows here.
"""

from __future__ import annotations

import copy
import re
from fractions import Fraction
from typing import Any

from hypothesis import given
from hypothesis import strategies as st

from platypus_cd.core.engine import check
from platypus_cd.core.issues import Level
from strategies import Inputs, valid_inputs

# --- Independent magnitude oracle --------------------------------------------

_FACTORS: dict[str, Fraction] = {
    "Ki": Fraction(1024),
    "Mi": Fraction(1024**2),
    "Gi": Fraction(1024**3),
    "Ti": Fraction(1024**4),
    "Pi": Fraction(1024**5),
    "Ei": Fraction(1024**6),
    "n": Fraction(1, 10**9),
    "u": Fraction(1, 10**6),
    "m": Fraction(1, 10**3),
    "": Fraction(1),
    "k": Fraction(10**3),
    "M": Fraction(10**6),
    "G": Fraction(10**9),
    "T": Fraction(10**12),
    "P": Fraction(10**15),
    "E": Fraction(10**18),
}
_ORACLE_RE = re.compile(
    r"(?P<whole>[0-9]*)(?:\.(?P<frac>[0-9]*))?"
    r"(?:(?P<named>Ki|Mi|Gi|Ti|Pi|Ei|n|u|m|k|M|G|T|P|E)|[eE](?P<exp>[+-]?[0-9]+))?"
)


def _magnitude(text: str) -> Fraction:
    """Exact magnitude of a quantity, read digit by digit."""
    match = _ORACLE_RE.fullmatch(text)
    assert match is not None, text
    whole, frac = match["whole"], match["frac"] or ""
    assert whole or frac, text
    value = Fraction(int(whole or "0")) + Fraction(int(frac or "0"), 10 ** len(frac))
    if match["exp"] is not None:
        return value * Fraction(10) ** int(match["exp"])
    return value * _FACTORS[match["named"] or ""]


# --- Spellings of one magnitude ----------------------------------------------


@st.composite
def _decimal_text(draw: st.DrawFn, value: Fraction) -> str:
    """Exact decimal text of ``value`` (denominator of only 2s and 5s)."""
    places = 0
    while (value * 10**places).denominator != 1:
        places += 1
    places += draw(st.integers(0, 2))  # trailing zeros
    digits = str(int(value * 10**places)).rjust(places + 1, "0")
    whole, frac = digits[: len(digits) - places], digits[len(digits) - places :]
    whole = "0" * draw(st.integers(0, 1)) + whole  # leading zero
    if not frac:
        return whole + draw(st.sampled_from(["", "."]))
    if int(whole) == 0 and draw(st.booleans()):
        return "." + frac
    return f"{whole}.{frac}"


@st.composite
def _spelling(draw: st.DrawFn, value: Fraction) -> str:
    """A quantity whose magnitude is exactly ``value``."""
    if draw(st.integers(0, 3)) == 0:
        exponent = draw(st.integers(-12, 12))
        letter = draw(st.sampled_from("eE"))
        sign = "-" if exponent < 0 else draw(st.sampled_from(["", "+"]))
        number = draw(_decimal_text(value / Fraction(10) ** exponent))
        text = f"{number}{letter}{sign}{abs(exponent)}"
    else:
        suffix = draw(st.sampled_from(sorted(_FACTORS)))
        text = draw(_decimal_text(value / _FACTORS[suffix])) + suffix
    assert _magnitude(text) == value, (text, value)
    return text


_BASE_MAGNITUDE = st.builds(
    lambda mantissa, scale: Fraction(mantissa) * scale,
    st.one_of(st.integers(0, 10), st.integers(0, 10**6)),
    st.sampled_from(sorted(set(_FACTORS.values()))),
)
_STEP = st.sampled_from([Fraction(1, 10**9), Fraction(1, 10**3), Fraction(1)])

# Equal magnitudes in hand-picked different spellings.
_KNOWN_EQUAL = st.sampled_from(
    [
        ("500m", "0.5"),
        ("1Ki", "1024"),
        ("1e3", "1k"),
        ("1Ei", "1152921504606846976"),
        ("1E", "1e18"),
        ("0", "0n"),
        ("1Gi", "1073741824"),
        ("0.5Gi", "512Mi"),
        ("2", "2000m"),
        ("1.5", "1500000u"),
    ]
)


@st.composite
def _quantity_pair(draw: st.DrawFn) -> tuple[str, str]:
    """``(request, limit)``: equal, adjacent, or independent magnitudes."""
    kind = draw(st.sampled_from(["known", "equal", "below", "above", "independent"]))
    if kind == "known":
        pair = draw(_KNOWN_EQUAL)
        return pair if draw(st.booleans()) else (pair[1], pair[0])
    request = draw(_BASE_MAGNITUDE)
    limit = request
    if kind == "below":  # limit one small step under the request
        request += draw(_STEP)
    elif kind == "above":  # limit one small step over the request
        limit += draw(_STEP)
    elif kind == "independent":
        limit = draw(_BASE_MAGNITUDE)
    return draw(_spelling(request)), draw(_spelling(limit))


# --- Placement in spec or Profile --------------------------------------------

_FIELDS = ("cpu", "memory")


def _place(
    inputs: Inputs, field: str, request: str, limit: str, sources: dict[str, bool]
) -> None:
    """Put each side in the spec, or leave it to the Profile default."""
    defaults = inputs.profile["defaults"]["resources"]
    resources = inputs.spec.setdefault("resources", {})
    for section, value in (("requests", request), ("limits", limit)):
        if sources[section]:  # from the Profile
            defaults[section][field] = value
            spec_section = resources.get(section)
            if spec_section is not None:
                spec_section.pop(field, None)
        else:
            resources.setdefault(section, {})[field] = value


@st.composite
def _cases(draw: st.DrawFn) -> tuple[Inputs, dict[str, Any]]:
    base = draw(valid_inputs())
    inputs = Inputs(
        spec=copy.deepcopy(base.spec),
        profile=copy.deepcopy(base.profile),
        environment=base.environment,
    )
    expected: dict[str, Any] = {}
    for field in _FIELDS:
        request, limit = draw(_quantity_pair())
        sources = {"requests": draw(st.booleans()), "limits": draw(st.booleans())}
        _place(inputs, field, request, limit, sources)
        expected[field] = {
            "below": _magnitude(limit) < _magnitude(request),
            "request_from_profile": sources["requests"],
            "limit_from_profile": sources["limits"],
            "pair": (request, limit),
        }
    return inputs, expected


# Feature: engine-cli, Property 9: Perbandingan quantity berdasarkan besaran
@given(_cases())
def test_limits_compared_with_requests_by_magnitude(
    case: tuple[Inputs, dict[str, Any]],
) -> None:
    """**Validates: Requirements 3.2, 3.3, 3.4**"""
    inputs, expected = case
    result = check(inputs.spec, inputs.profile, inputs.environment, [])
    errors = [issue for issue in result.issues if issue.level is Level.ERROR]

    # Everything else in the input is valid, so the only errors are the
    # limit-below-request ones.
    expected_paths = sorted(
        f"spec.resources.limits.{field}"
        for field, want in expected.items()
        if want["below"]
    )
    assert sorted(issue.path for issue in errors) == expected_paths, expected

    for issue in errors:
        want = expected[issue.path.rsplit(".", 1)[1]]
        from_profile = want["limit_from_profile"] or want["request_from_profile"]
        assert ("profile.defaults.resources" in issue.message) is from_profile
        assert ("the limit" in issue.message) is want["limit_from_profile"]
        assert ("the request" in issue.message) is want["request_from_profile"]
        # No input value appears in the message.
        for value in want["pair"]:
            assert value not in issue.message.split()
