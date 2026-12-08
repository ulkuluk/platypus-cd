"""Property 10 of design engine-cli: duplicate secret names and names in env.

The test starts from valid inputs whose ``secrets`` is not empty, so the
Profile already has ``secrets.kind`` and a ``secret_path_pattern`` (K-22).
It then rebuilds ``secrets`` from a pool of the original secret names and the
``env`` keys, drawn with repeats at random indices. Every drawn name matches
the key pattern, so stage 3 passes and only the stage 5 rules can fire:

- any repeated name gives exactly one ``error`` at ``spec.secrets`` (K-14);
- every index whose name is an ``env`` key gives one ``error`` at
  ``spec.secrets[i]``, also when that name is repeated.

Messages are the fixed rule texts and contain no names (K-18).
"""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from platypus_cd.core.engine import check
from platypus_cd.core.issues import Level, format_path
from platypus_cd.core.messages import Rule, message
from strategies import Inputs, valid_inputs

_MAX_SECRETS = 12

_INPUTS_WITH_SECRETS = valid_inputs().filter(lambda i: bool(i.spec.get("secrets")))


@st.composite
def _secret_name_inputs(draw: st.DrawFn) -> tuple[Inputs, list[str]]:
    """Valid inputs with ``secrets`` redrawn from secret names and env keys."""
    inputs = draw(_INPUTS_WITH_SECRETS)
    env = inputs.spec.get("env", {})
    pool = sorted(set(inputs.spec["secrets"]) | set(env))
    names = draw(st.lists(st.sampled_from(pool), min_size=1, max_size=_MAX_SECRETS))
    inputs.spec["secrets"] = names
    return inputs, names


# Feature: engine-cli, Property 10: Nama secret ganda dan bentrok dengan env
@given(_secret_name_inputs())
def test_duplicate_and_env_colliding_secret_names(
    case: tuple[Inputs, list[str]],
) -> None:
    """**Validates: Requirements 3.5, 3.6**"""
    inputs, names = case
    env = inputs.spec.get("env", {})

    expected: list[str] = []
    if len(set(names)) < len(names):
        expected.append(format_path("spec", ["secrets"]))
    expected.extend(
        format_path("spec", ["secrets", index])
        for index, name in enumerate(names)
        if name in env
    )

    result = check(inputs.spec, inputs.profile, inputs.environment, [])
    errors = [issue for issue in result.issues if issue.level is Level.ERROR]

    assert sorted(issue.path for issue in errors) == sorted(expected)

    duplicate_text = message(Rule.DUPLICATE_SECRET)
    collide_text = message(Rule.SECRET_COLLIDES_ENV)
    for issue in errors:
        if issue.path == "spec.secrets":
            assert issue.message == duplicate_text
        else:
            assert issue.message == collide_text
        for name in set(names):
            assert name not in issue.message
