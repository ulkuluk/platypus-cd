"""Kubernetes resource quantities: pattern check and magnitude parsing.

Quantities in ``resources.{requests,limits}.{cpu,memory}`` are unsigned and
zero is valid (design engine-cli K-16, Requirement 2.9). ``limits`` and
``requests`` are compared by magnitude, not by text, so ``500m`` equals
``0.5`` (Requirement 3.4).

The grammar follows Kubernetes ``resource.Quantity`` without the leading
sign::

    quantity ::= number [ suffix ]
    number   ::= digits | digits "." [ digits ] | "." digits
    suffix   ::= "Ki" | "Mi" | "Gi" | "Ti" | "Pi" | "Ei"
               | "n" | "u" | "m" | "k" | "M" | "G" | "T" | "P" | "E"
               | ( "e" | "E" ) [ "+" | "-" ] digits

``QUANTITY_PATTERN`` is a plain regex string valid in both Python ``re`` and
JSON Schema (ECMA-262), so spec and profile models can pass it to
``Field(pattern=...)``. Parsing uses exact ``Decimal`` arithmetic only, so
Core stays free of I/O.
"""

from __future__ import annotations

import decimal
import re
from decimal import Decimal

__all__ = ["QUANTITY_PATTERN", "parse_quantity"]

QUANTITY_PATTERN = (
    r"^([0-9]+(\.[0-9]*)?|\.[0-9]+)"
    r"(Ki|Mi|Gi|Ti|Pi|Ei|n|u|m|k|M|G|T|P|E|[eE][+-]?[0-9]+)?$"
)

_QUANTITY_RE = re.compile(QUANTITY_PATTERN)

_BINARY = {"Ki": 1, "Mi": 2, "Gi": 3, "Ti": 4, "Pi": 5, "Ei": 6}
_DECIMAL = {
    "n": -9,
    "u": -6,
    "m": -3,
    "": 0,
    "k": 3,
    "M": 6,
    "G": 9,
    "T": 12,
    "P": 15,
    "E": 18,
}

# Multiplication and scaleb are exact when precision and exponent range are
# at their maximum, so comparisons never depend on rounding.
_EXACT = decimal.Context(
    prec=decimal.MAX_PREC,
    Emax=decimal.MAX_EMAX,
    Emin=decimal.MIN_EMIN,
    traps=[decimal.InvalidOperation, decimal.Overflow, decimal.Inexact],
)


def parse_quantity(s: str) -> Decimal:
    """Return the magnitude of quantity ``s`` as an exact ``Decimal``.

    Raises ``TypeError`` if ``s`` is not a ``str`` and ``ValueError`` if it
    does not match ``QUANTITY_PATTERN`` or its exponent is out of range.
    """
    if not isinstance(s, str):
        raise TypeError("quantity must be str")
    match = _QUANTITY_RE.fullmatch(s)
    if match is None:
        raise ValueError("quantity must be an unsigned Kubernetes quantity")
    number, suffix = match.group(1), match.group(3) or ""
    try:
        # "E" is exa and "Ei" is exbi; any other suffix starting with e/E is
        # an exponent.
        if (
            suffix[:1] in ("e", "E")
            and suffix not in _DECIMAL
            and suffix not in _BINARY
        ):
            return _EXACT.create_decimal(number + suffix)
        value = _EXACT.create_decimal(number)
        if suffix in _BINARY:
            return _EXACT.multiply(value, Decimal(1024 ** _BINARY[suffix]))
        return _EXACT.scaleb(value, _DECIMAL[suffix])
    except decimal.DecimalException as exc:
        raise ValueError("quantity exponent is out of range") from exc
