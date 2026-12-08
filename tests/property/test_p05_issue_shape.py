"""Property 5: every Issue has a valid shape (design engine-cli).

For any raw spec and Profile data, including random data that is not a spec,
every Issue from ``check`` has ``level`` exactly ``error`` or ``warning``, a
non-empty message, and a path that starts with ``spec``, ``profile`` or
``adapter``. ``evaluate`` does not exist yet (task 5.1); this test covers
``check``.

Beyond the three conditions named in design, the test checks what the
message rules (design, Error Handling, Aturan pesan, K-18) say about every
message: it is printable English text from the ASCII catalog, and it never
holds an input value. A canary placed in the input may only appear where an
exception allows it: as the requested Environment name or as a name in
``profile.environments``. Adapter paths are exactly ``adapter.<name>``.
"""

from __future__ import annotations

import copy
from typing import Any

from hypothesis import given
from hypothesis import strategies as st

from platypus_cd.core.contract import ApplyContext, Result
from platypus_cd.core.engine import check
from platypus_cd.core.issues import Issue, Level, format_path
from strategies import (
    CANARY_PREFIX,
    Inputs,
    canary,
    profile_mutations,
    spec_mutations,
    tricky_str,
    valid_inputs,
)

_ROOTS = ("spec", "profile", "adapter")

# --- Adapters that misbehave, so Core has to build the adapter Issues --------


class _Adapter:
    contract_version = "1"

    def __init__(self, name: str, secret: str) -> None:
        self.name = name
        self.secret = secret

    def render(self, *_args: object) -> list[Any]:
        return []

    def apply(self, *_args: object, ctx: ApplyContext | None = None) -> Result:
        return Result(changed=False)


class _RaisingAdapter(_Adapter):
    def validate(self, *_args: object) -> list[Issue]:
        raise ValueError(f"cannot handle {self.secret}")


class _BadReturnAdapter(_Adapter):
    def validate(self, *_args: object) -> list[Issue]:
        return [Issue(level=Level.ERROR, path=self.secret, message="")]


class _OldContractAdapter(_Adapter):
    contract_version = "0"

    def validate(self, *_args: object) -> list[Issue]:
        return []


def _adapters(secret: str) -> list[_Adapter]:
    return [
        _RaisingAdapter("raising", secret),
        _BadReturnAdapter("bad-return", secret),
        _OldContractAdapter("old-contract", secret),
    ]


# --- Input strategies --------------------------------------------------------

_KEY = st.one_of(
    st.text(max_size=8),
    tricky_str(),
    canary(),
    st.integers(),
    st.booleans(),
    st.none(),
)
_SCALAR = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(),
    st.floats(),
    st.text(max_size=8),
    tricky_str(),
    canary(),
)
_GARBAGE = st.recursive(
    _SCALAR,
    lambda inner: st.one_of(
        st.lists(inner, max_size=3),
        st.dictionaries(_KEY, inner, max_size=3),
    ),
    max_leaves=10,
)
_GARBAGE_ROOT = st.one_of(st.dictionaries(_KEY, _GARBAGE, max_size=5), _GARBAGE)


def _slots(data: object) -> list[tuple[Any, Any]]:
    """Every ``(container, key)`` pair below ``data``."""
    out: list[tuple[Any, Any]] = []
    stack = [data]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            items = list(node.items())
        elif isinstance(node, list):
            items = list(enumerate(node))
        else:
            continue
        for key, value in items:
            out.append((node, key))
            stack.append(value)
    return out


@st.composite
def _with_canary(draw: st.DrawFn, data: object) -> object:
    """``data`` with a canary as a new value, a replaced value, or a new key."""
    data = copy.deepcopy(data)
    marker = draw(canary())
    slots = _slots(data)
    if not slots:
        return data
    node, key = draw(st.sampled_from(slots))
    kind = draw(st.sampled_from(["value", "key"]))
    if kind == "key" and isinstance(node, dict):
        node[marker] = node[key]
    else:
        node[key] = marker
    return data


@st.composite
def _mutated(draw: st.DrawFn) -> Inputs:
    """Valid inputs with at most one catalog mutation and maybe canaries.

    Mutations assume data from ``valid_inputs()``, so they are not stacked.
    """
    inputs = draw(valid_inputs())
    catalog = spec_mutations() + profile_mutations()
    if draw(st.booleans()):
        inputs, _ = draw(st.sampled_from(catalog)).apply(inputs)
    spec, profile = inputs.spec, inputs.profile
    if draw(st.booleans()):
        spec = draw(_with_canary(spec))
    if draw(st.booleans()):
        profile = draw(_with_canary(profile))
    return Inputs(spec=spec, profile=profile, environment=inputs.environment)


@st.composite
def _section_replaced(draw: st.DrawFn) -> Inputs:
    """Valid inputs with one top-level section of spec or Profile as garbage."""
    inputs = draw(valid_inputs())
    spec, profile = copy.deepcopy(inputs.spec), copy.deepcopy(inputs.profile)
    target = draw(st.sampled_from([spec, profile]))
    key = draw(st.sampled_from(sorted(target)))
    target[key] = draw(_GARBAGE)
    return Inputs(spec=spec, profile=profile, environment=inputs.environment)


@st.composite
def _garbage(draw: st.DrawFn) -> Inputs:
    environment = draw(st.one_of(st.text(max_size=10), tricky_str()))
    return Inputs(
        spec=draw(_GARBAGE_ROOT),
        profile=draw(_GARBAGE_ROOT),
        environment=environment,
    )


_INPUTS = st.one_of(_mutated(), _section_replaced(), _garbage())


# --- Checks ------------------------------------------------------------------


def _quoted(text: str) -> str:
    """Name as the message catalog quotes it (design, Aturan pesan)."""
    out: list[str] = []
    for ch in text:
        if ch in "'\\":
            out.append("\\" + ch)
        elif ch.isprintable():
            out.append(ch)
        else:
            code = ord(ch)
            if code <= 0xFF:
                out.append(f"\\x{code:02x}")
            elif code <= 0xFFFF:
                out.append(f"\\u{code:04x}")
            else:
                out.append(f"\\U{code:08x}")
    return "'" + "".join(out) + "'"


def _allowed_names(inputs: Inputs) -> list[str]:
    """Names a message may quote: the requested and the defined Environments."""
    names = [inputs.environment]
    profile = inputs.profile
    entries = profile.get("environments") if isinstance(profile, dict) else None
    if isinstance(entries, list):
        for entry in entries:
            if isinstance(entry, dict) and isinstance(entry.get("name"), str):
                names.append(entry["name"])
    # Longest first, so a name that contains another is removed whole.
    return sorted(set(names), key=len, reverse=True)


def _has_root(path: str, root: str) -> bool:
    return path == root or path.startswith((root + ".", root + "["))


# Feature: engine-cli, Property 5: Setiap Issue berbentuk sah
@given(inputs=_INPUTS, secret=canary())
def test_every_issue_has_valid_shape(inputs: Inputs, secret: str) -> None:
    """**Validates: Requirements 5.1, 5.5**"""
    adapters = _adapters(secret)
    adapter_paths = {format_path("adapter", (a.name,)) for a in adapters}
    allowed = _allowed_names(inputs)

    result = check(inputs.spec, inputs.profile, inputs.environment, adapters)

    for issue in result.issues:
        assert isinstance(issue, Issue)
        assert isinstance(issue.level, Level)
        assert issue.level in (Level.ERROR, Level.WARNING)

        path = issue.path
        assert isinstance(path, str)
        assert any(_has_root(path, root) for root in _ROOTS), path
        assert path.isprintable(), path
        if _has_root(path, "adapter"):
            assert path in adapter_paths, path

        text = issue.message
        assert isinstance(text, str)
        assert text.strip(), issue
        assert text == text.strip(), issue
        assert text.isprintable(), issue
        for name in allowed:
            text = text.replace(_quoted(name), "")
        assert text.isascii(), issue
        assert CANARY_PREFIX not in text, issue
        assert secret not in issue.message, issue
