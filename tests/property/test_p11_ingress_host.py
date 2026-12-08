"""Property 11 of design engine-cli: ingress host and domain suffix."""

from __future__ import annotations

import copy

from hypothesis import given
from hypothesis import strategies as st

from platypus_cd.core.engine import check
from platypus_cd.core.issues import Level
from strategies import Inputs, valid_inputs

HOST_PATH = "spec.ingress.host"
_LOWER = "abcdefghijklmnopqrstuvwxyz"
_LOWER_ALNUM = _LOWER + "0123456789"

# Short DNS-1123 labels keep every derived host far below 253 characters and
# every label below 63, so the host always passes the stage-3 pattern.
_LABEL = st.text(_LOWER_ALNUM, min_size=1, max_size=8)
_LAST_LABEL = st.tuples(st.sampled_from(_LOWER), st.text(_LOWER_ALNUM, max_size=7)).map(
    "".join
)
_HOSTNAME = st.tuples(st.lists(_LABEL, max_size=3), _LAST_LABEL).map(
    lambda parts: ".".join([*parts[0], parts[1]])
)
_HOST_KIND = st.sampled_from(
    ["absent", "random", "equal", "subdomain", "glued", "parent", "tail"]
)


@st.composite
def _host_for(draw: st.DrawFn, suffix: str) -> str | None:
    """A host that is absent, unrelated, or built around ``suffix``.

    ``glued`` (``bad`` + suffix) and ``tail`` (the suffix without its first
    character) end with the suffix text but not on a label boundary.
    """
    kind = draw(_HOST_KIND)
    if kind == "absent":
        return None
    if kind == "equal":
        return suffix
    if kind == "subdomain":
        return f"{draw(_HOSTNAME)}.{suffix}"
    if kind == "glued":
        return draw(_LABEL) + suffix
    if kind == "parent" and "." in suffix:
        return suffix.split(".", 1)[1]
    # The tail must still be a valid host: it starts with an alphanumeric and,
    # for a one-label suffix, the remaining last label starts with a letter.
    first = _LOWER if "." not in suffix else _LOWER_ALNUM
    if kind == "tail" and len(suffix) > 1 and suffix[1] in first:
        return suffix[1:]
    return draw(_HOSTNAME)


@st.composite
def _ingress_cases(
    draw: st.DrawFn,
) -> tuple[Inputs, bool | None, str | None, bool, str]:
    """Valid inputs with ``enabled``, ``host``, suffix and enforcement redrawn."""
    base = draw(valid_inputs())
    spec = copy.deepcopy(base.spec)
    profile = copy.deepcopy(base.profile)
    suffix = draw(_HOSTNAME)
    for entry in profile["environments"]:
        if entry["name"] == base.environment:
            entry["domain_suffix"] = suffix
    enforce = draw(st.booleans())
    profile["enforce_domain_suffix"] = enforce
    enabled = draw(st.sampled_from([None, False, True]))
    host = draw(_host_for(suffix))
    ingress = spec.get("ingress", {})
    ingress.pop("enabled", None)
    ingress.pop("host", None)
    if enabled is not None:
        ingress["enabled"] = enabled
    if host is not None:
        ingress["host"] = host
    if ingress or draw(st.booleans()):
        spec["ingress"] = ingress
    else:
        spec.pop("ingress", None)
    inputs = Inputs(spec, profile, base.environment)
    return inputs, enabled, host, enforce, suffix


def _expects_error(
    enabled: bool | None, host: str | None, enforce: bool, suffix: str
) -> bool:
    """Independent oracle; ``enabled`` defaults to false."""
    if host is None:
        return enabled is True
    if not enforce:
        return False
    return not (host == suffix or host.endswith("." + suffix))


# Feature: engine-cli, Property 11: Host ingress dan akhiran domain
@given(_ingress_cases())
def test_ingress_host_and_domain_suffix(
    case: tuple[Inputs, bool | None, str | None, bool, str],
) -> None:
    """**Validates: Requirements 3.7, 3.8, 3.9**"""
    inputs, enabled, host, enforce, suffix = case
    result = check(inputs.spec, inputs.profile, inputs.environment, [])
    errors = [issue for issue in result.issues if issue.level is Level.ERROR]
    at_host = [issue for issue in errors if issue.path == HOST_PATH]
    expected = _expects_error(enabled, host, enforce, suffix)
    assert len(at_host) == (1 if expected else 0)
    # Every other rule still holds, so no error appears anywhere else.
    assert [issue for issue in errors if issue.path != HOST_PATH] == []
