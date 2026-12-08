"""Property 15 of design engine-cli: an Environment that does not exist.

For any valid Profile with a random list of Environment names and a requested
name outside that list, ``check`` returns exactly one ``error`` Issue from
Environment selection whose message holds the requested name and every name
in the list.

The expected message is built with the message catalog
(``messages.message(Rule.ENVIRONMENT_NOT_FOUND, ...)``), because design builds
every Issue message from that catalog (K-18). The test also checks, without
the catalog, that each Profile name appears single-quoted in Profile order.
Requested names come from ``tricky_str()``, ``canary()``, arbitrary text, the
empty string, and near-misses of a Profile name (other case, extra or missing
characters, surrounding spaces), since names are compared exactly.
"""

from __future__ import annotations

import copy

from hypothesis import given, note
from hypothesis import strategies as st

from platypus_cd.core.engine import check
from platypus_cd.core.issues import Level
from platypus_cd.core.messages import Rule, message
from platypus_cd.core.profile import ENVIRONMENT_NAME_MAX_LENGTH
from strategies import Inputs, canary, tricky_str, valid_inputs

_PATH = "profile.environments"
_LOWER_ALNUM = "abcdefghijklmnopqrstuvwxyz0123456789"

# DNS-1123 label of 1 to ENVIRONMENT_NAME_MAX_LENGTH characters.
_ENV_NAME = st.from_regex(
    rf"[a-z0-9]([a-z0-9-]{{0,{ENVIRONMENT_NAME_MAX_LENGTH - 2}}}[a-z0-9])?",
    fullmatch=True,
)
_ENV_NAMES = st.lists(_ENV_NAME, min_size=1, max_size=6, unique=True)


def _near_misses(name: str) -> list[str]:
    """Strings close to ``name`` that never equal it."""
    misses = [
        name.upper(),
        name[:1].upper() + name[1:],
        name + "x",
        name + "-",
        "x" + name,
        name[:-1],
        " " + name,
        name + " ",
        name + "\n",
        name + "\u200b",
    ]
    return [m for m in misses if m != name]


@st.composite
def _missing_case(draw: st.DrawFn) -> tuple[Inputs, str]:
    """Valid inputs with a random Environment list and a name outside it."""
    base = draw(valid_inputs())
    names = draw(_ENV_NAMES)
    profile = copy.deepcopy(base.profile)
    template = profile["environments"]
    # Each new entry copies a valid entry, so only the names change.
    profile["environments"] = [
        {**copy.deepcopy(template[i % len(template)]), "name": n}
        for i, n in enumerate(names)
    ]
    near = st.sampled_from(names).flatmap(lambda n: st.sampled_from(_near_misses(n)))
    requested = draw(
        st.one_of(
            near,
            tricky_str(),
            canary(),
            st.just(""),
            st.text(max_size=30),
            _ENV_NAME,
        ).filter(lambda r: r not in names)
    )
    return Inputs(spec=base.spec, profile=profile, environment=requested), requested


# Feature: engine-cli, Property 15: Environment yang tidak ada
@given(case=_missing_case())
def test_p15_missing_environment(case: tuple[Inputs, str]) -> None:
    """**Validates: Requirements 6.3**"""
    inputs, requested = case
    names = tuple(env["name"] for env in inputs.profile["environments"])
    note(f"requested={requested!r} names={names!r}")

    result = check(inputs.spec, inputs.profile, inputs.environment, [])

    errors = [i for i in result.issues if i.level is Level.ERROR]
    assert len(errors) == 1
    (issue,) = errors
    assert issue.path == _PATH
    assert [i for i in result.issues if i.path == _PATH] == [issue]
    assert issue.message == message(
        Rule.ENVIRONMENT_NOT_FOUND, environment=requested, environments=names
    )

    # Catalog-independent check: every Profile name, quoted, in Profile order.
    available = issue.message.rsplit("available: ", 1)[1]
    assert available == ", ".join(f"'{n}'" for n in names)
    if requested == "":
        assert "''" in issue.message.split(" is not defined", 1)[0]

    assert result.spec is None
    assert result.profile is None
    assert result.environment is None
