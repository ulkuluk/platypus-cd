"""Shared Hypothesis generators for the property tests (design engine-cli,
Testing Strategy, "Generator utama").

- ``valid_inputs()``: a spec, a Profile and an Environment name that meet
  every rule, as an ``Inputs`` triple of plain data.
- ``spec_mutations()`` and ``profile_mutations()``: catalogs of ``Mutation``
  objects. ``mutation.apply(inputs)`` returns ``(new_inputs, path)``: a deep
  copy of ``inputs`` that breaks exactly one rule, and the Issue path that
  rule is reported at. ``inputs`` itself is never changed. Mutations take the
  whole triple so rules that depend on the Profile or on the selected
  Environment (``domain_suffix``, the substituted ``namespace_pattern``) can
  be broken too.
- ``tricky_str()``: strings with Jinja2 syntax, YAML 1.1 and 1.2 special
  values, ``: ``, `` #``, ``- ``, quotes, newlines, tabs and Unicode.
- ``canary()``: a random unique marker ``CANARY-<hex>``.

``secrets`` only ever holds key names. No generator or mutation needs a secret
value; where a mutation puts a mapping into ``secrets`` its values are a fixed
non-secret placeholder.

Mutations assume data from ``valid_inputs()``: sections they touch are
mappings when present, ``env`` and ``secrets`` are disjoint, and names are
short enough that derived hosts and labels stay within their limits.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, NamedTuple

from hypothesis import strategies as st

from platypus_cd.core.issues import format_path
from platypus_cd.core.profile import ENVIRONMENT_NAME_MAX_LENGTH
from platypus_cd.core.quantity import parse_quantity
from platypus_cd.core.spec import (
    CPU_TARGET_MAX,
    CPU_TARGET_MIN,
    DEPLOY_BRANCH_PATTERN,
    DESCRIPTION_MAX_LENGTH,
    ENV_KEY_PATTERN,
    IMAGE_TAG_PATTERN,
    MAX_ENV_ENTRIES,
    NAME_MAX_LENGTH,
    PORT_MAX,
    PORT_MIN,
    REPLICAS_MAX,
)

__all__ = [
    "CANARY_PREFIX",
    "Inputs",
    "Mutation",
    "canary",
    "profile_mutations",
    "spec_mutations",
    "tricky_str",
    "valid_inputs",
]

Data = dict[str, Any]


class Inputs(NamedTuple):
    """Raw spec data, raw Profile data, and the requested Environment name."""

    spec: Data
    profile: Data
    environment: str


# --- Small building blocks ---------------------------------------------------

_LOWER_ALNUM = "abcdefghijklmnopqrstuvwxyz0123456789"
_LOWER = "abcdefghijklmnopqrstuvwxyz"


# Strategies are built once at module level: building them inside a
# composite on every draw makes generation several times slower.


def _label(max_size: int, first: str = _LOWER_ALNUM) -> st.SearchStrategy[str]:
    """DNS-1123 label of 1 to ``max_size`` characters (``max_size >= 2``)."""
    rest = st.tuples(
        st.text(alphabet=_LOWER_ALNUM + "-", max_size=max_size - 2),
        st.sampled_from(_LOWER_ALNUM),
    ).map("".join)
    return st.tuples(st.sampled_from(first), st.one_of(st.just(""), rest)).map("".join)


_LABEL = _label(10)
_HOSTNAME = st.tuples(st.lists(_LABEL, max_size=2), _label(10, first=_LOWER)).map(
    lambda t: ".".join([*t[0], t[1]])
)
"""Lower-case DNS-1123 subdomain whose last label starts with a letter."""
_SERVICE_NAME = _label(NAME_MAX_LENGTH)
_ENV_NAMES = st.lists(
    _label(ENVIRONMENT_NAME_MAX_LENGTH), min_size=1, max_size=3, unique=True
)
_PORT_NUMBER = st.integers(1, 65535)


_ENV_KEY = st.from_regex(ENV_KEY_PATTERN, fullmatch=True).filter(lambda k: len(k) <= 24)
_NON_EMPTY = st.one_of(
    st.sampled_from(["default", "argocd", "nginx", "https://kubernetes.default.svc"]),
    st.text(min_size=1, max_size=20),
)


def _optional(
    required: dict[str, st.SearchStrategy[Any]],
    optional: dict[str, st.SearchStrategy[Any]],
) -> st.SearchStrategy[Data]:
    return st.fixed_dictionaries(required, optional=optional)


# --- tricky_str and canary ---------------------------------------------------

_TRICKY_PIECES = (
    "{{ 7 * 7 }}",
    "{% if true %}x{% endif %}",
    "{# comment #}",
    "{{",
    "}}",
    "true",
    "yes",
    "on",
    "no",
    "off",
    "null",
    "~",
    "08",
    "0x1F",
    "1e3",
    "2024-01-01",
    "1_000",
    ": ",
    " #",
    "- ",
    "'",
    '"',
    "\n",
    "\t",
    "é",
    "中文",
    "🚀",
    "\u00a0",
)


def tricky_str() -> st.SearchStrategy[str]:
    """Strings that are easy to misquote in YAML or evaluate in Jinja2."""
    piece = st.one_of(st.sampled_from(_TRICKY_PIECES), st.text(max_size=4))
    return st.one_of(
        st.sampled_from(_TRICKY_PIECES),
        st.lists(piece, min_size=1, max_size=4).map("".join),
    )


CANARY_PREFIX = "CANARY-"


def canary() -> st.SearchStrategy[str]:
    """Random marker ``CANARY-<32 hex>``; distinct draws practically never clash."""
    return st.binary(min_size=16, max_size=16).map(lambda b: CANARY_PREFIX + b.hex())


# --- Spec field strategies ---------------------------------------------------

_PATH_COMPONENT = st.from_regex(
    r"[a-z0-9]{1,6}((\.|_|__|-{1,2})[a-z0-9]{1,6}){0,2}", fullmatch=True
)


_REGISTRY_KIND = st.sampled_from(["dotted", "port", "localhost"])


@st.composite
def _registry_host(draw: st.DrawFn) -> str:
    """Host in the form Docker treats as a registry: ``.``, port, or localhost."""
    kind = draw(_REGISTRY_KIND)
    if kind == "localhost":
        host = "localhost"
    elif kind == "port":
        host = draw(_LABEL)
    else:
        host = draw(_LABEL) + "." + draw(_HOSTNAME)
    if kind == "port" or draw(st.booleans()):
        host += f":{draw(_PORT_NUMBER)}"
    return host


_REGISTRY_HOST = _registry_host()
_REPOSITORY_PATH = st.lists(_PATH_COMPONENT, min_size=1, max_size=3)


@st.composite
def _image_repository(draw: st.DrawFn) -> str:
    parts = draw(_REPOSITORY_PATH)
    if draw(st.booleans()):
        parts.insert(0, draw(_REGISTRY_HOST))
    return "/".join(parts)


_TAG = st.from_regex(IMAGE_TAG_PATTERN, fullmatch=True)
_NON_LATEST_TAG = st.one_of(
    st.sampled_from(["1.4.2", "v2", "sha-1a2b3c", "Latest"]), _TAG
).filter(lambda t: t != "latest")

_QUANTITY_SUFFIXES = (
    "",
    "Ki",
    "Mi",
    "Gi",
    "Ti",
    "Pi",
    "Ei",
    "n",
    "u",
    "m",
    "k",
    "M",
    "G",
    "T",
    "P",
    "E",
    "e3",
    "E-2",
    "e+1",
)


def _join_quantity(parts: tuple[int, str, str, str]) -> str:
    whole, frac, form, suffix = parts
    number = {
        "int": str(whole),
        "dec": f"{whole}.{frac or '5'}",
        "lead-dot": f".{frac or '5'}",
        "trail-dot": f"{whole}.",
    }[form]
    return number + suffix


_QUANTITY = st.tuples(
    st.integers(0, 4096),
    st.text(alphabet="0123456789", max_size=3),
    st.sampled_from(["int", "dec", "lead-dot", "trail-dot"]),
    st.sampled_from(_QUANTITY_SUFFIXES),
).map(_join_quantity)
_FOUR_QUANTITIES = st.lists(_QUANTITY, min_size=4, max_size=4)


@st.composite
def _resource_field(draw: st.DrawFn) -> tuple[str, str, str | None, str | None]:
    """``(profile request, profile limit, spec request, spec limit)``.

    Every request is at most every limit by magnitude, so ``limits >=
    requests`` holds whichever side the spec leaves to the Profile.
    """
    values = sorted(draw(_FOUR_QUANTITIES), key=parse_quantity)
    profile_request, spec_request, profile_limit, spec_limit = values
    if draw(st.booleans()):
        profile_request, spec_request = spec_request, profile_request
    if draw(st.booleans()):
        profile_limit, spec_limit = spec_limit, profile_limit
    return (
        profile_request,
        profile_limit,
        spec_request if draw(st.booleans()) else None,
        spec_limit if draw(st.booleans()) else None,
    )


_RESOURCE_FIELD = _resource_field()
_REPLICA_COUNT = st.one_of(st.integers(1, 10), st.integers(1, REPLICAS_MAX))


@st.composite
def _replicas(draw: st.DrawFn) -> Data:
    minimum = draw(_REPLICA_COUNT)
    maximum = draw(
        st.one_of(
            st.integers(minimum, min(minimum + 10, REPLICAS_MAX)),
            st.integers(minimum, REPLICAS_MAX),
        )
    )
    out: Data = {}
    if draw(st.booleans()) or minimum != 1:
        out["min"] = minimum
    if draw(st.booleans()):
        out["max"] = maximum
    if draw(st.booleans()):
        out["cpuTarget"] = draw(st.integers(CPU_TARGET_MIN, CPU_TARGET_MAX))
    return out


_HTTP_PATH = st.text(
    alphabet="abcdefghijklmnopqrstuvwxyzABC0123456789._~-/%é", max_size=20
).map(lambda s: "/" + s)
_RELATIVE_PATH = st.lists(
    st.from_regex(r"[A-Za-z0-9_-][A-Za-z0-9._-]{0,8}", fullmatch=True),
    min_size=1,
    max_size=3,
).map("/".join)
_BRANCH = st.one_of(
    st.sampled_from(["main", "release/1.x", "develop"]),
    st.from_regex(DEPLOY_BRANCH_PATTERN, fullmatch=True).filter(lambda b: len(b) <= 40),
)
_TEST_COMMAND = st.one_of(
    st.sampled_from(["", "make test", "pytest -q", "npm test -- --ci"]),
    st.text(
        alphabet="abcdefghijklmnopqrstuvwxyz0123456789 -_=./:'\"#é中🚀", max_size=30
    ).map(str.strip),
)

_JSON_SCALAR = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(),
    st.floats(allow_nan=False, allow_infinity=False),
    st.text(max_size=10),
)
_JSON = st.recursive(
    _JSON_SCALAR,
    lambda inner: st.one_of(
        st.lists(inner, max_size=3),
        st.dictionaries(st.text(max_size=10), inner, max_size=3),
    ),
    max_leaves=8,
)


def _override_block(forbidden: tuple[str, ...]) -> st.SearchStrategy[Data]:
    key = st.text(max_size=10).filter(lambda k: k not in forbidden)
    return st.dictionaries(key, _JSON, max_size=3)


# --- Profile field strategies ------------------------------------------------


@st.composite
def _git_host_url(draw: st.DrawFn) -> str:
    scheme = draw(st.sampled_from(["http", "https"]))
    host = draw(_HOSTNAME)
    if draw(st.booleans()):
        host = host.upper()
    port = f":{draw(_PORT_NUMBER)}" if draw(st.booleans()) else ""
    return f"{scheme}://{host}{port}"


# The last segment has no ".", so it never ends in ".git".
_GITOPS_REPO = st.tuples(
    st.lists(
        st.from_regex(r"[a-z0-9][a-z0-9._-]{0,8}", fullmatch=True),
        min_size=1,
        max_size=2,
    ),
    st.from_regex(r"[a-z0-9][a-z0-9_-]{0,8}", fullmatch=True),
).map(lambda t: "/".join([*t[0], t[1]]))


_PATTERN_TOKEN = st.one_of(
    st.sampled_from(["{service}", "{env}", "-", "_"]),
    st.text(alphabet=_LOWER_ALNUM, min_size=1, max_size=6),
)
_PATTERN_SEGMENT = st.lists(_PATTERN_TOKEN, min_size=1, max_size=3).map("".join)


# Relative path ending in ".yaml" that only uses known placeholders.
_YAML_PATTERN_PATH = st.tuples(
    st.lists(_PATTERN_SEGMENT, max_size=2),
    st.one_of(st.just(""), _PATTERN_SEGMENT),
).map(lambda t: "/".join([*t[0], t[1] + ".yaml"]))


# With a service name of at most 40 and an Environment name of at most 22
# characters, every pattern here substitutes to a DNS-1123 label of at most
# 63 characters (K-21).
_NAMESPACE_PATTERN = st.sampled_from(
    ["{service}-{env}", "{env}-{service}", "{service}", "{env}", "apps"]
)
_SECRET_PATH_PATTERN = st.one_of(
    st.sampled_from(["apps/{service}/{env}", "{env}/{service}", "kv/shared"]),
    st.lists(_PATTERN_SEGMENT, min_size=1, max_size=3).map("/".join),
)


# --- valid_inputs ------------------------------------------------------------

_GIT_HOST_URL = _git_host_url()
_IMAGE_REPOSITORY = _image_repository()
_TAG_KIND = st.sampled_from(["absent", "latest", "other"])
_SPEC_PORT = st.integers(PORT_MIN, PORT_MAX)
_DESCRIPTION = st.text(max_size=DESCRIPTION_MAX_LENGTH)
_REPLICAS = _replicas()
_ENV = st.dictionaries(
    _ENV_KEY, st.one_of(st.text(max_size=20), tricky_str()), max_size=MAX_ENV_ENTRIES
)
_SECRET_NAMES = st.lists(_ENV_KEY, max_size=5, unique=True)
_INGRESS_ENABLED = st.sampled_from([None, False, True])
_PROBES = _optional({}, {"path": _HTTP_PATH})
_CI = _optional(
    {},
    {
        "dockerfile": _RELATIVE_PATH,
        "test": _optional({}, {"command": _TEST_COMMAND}),
        "deployBranch": _BRANCH,
    },
)
_OVERRIDES = _optional(
    {},
    {
        "helm": _override_block(("secrets",)),
        "argocd": _override_block(("project", "destination")),
    },
)
_SECRETS_KIND = st.sampled_from(["openbao", "vault"])
_SECRETS_EXTRA = {"addr": st.text(max_size=20), "mount": st.text(max_size=20)}
_PROFILE_SECRETS_REQUIRED = _optional({"kind": _SECRETS_KIND}, _SECRETS_EXTRA)
_PROFILE_SECRETS_OPTIONAL = _optional({}, {"kind": _SECRETS_KIND, **_SECRETS_EXTRA})


@st.composite
def valid_inputs(draw: st.DrawFn) -> Inputs:
    """Spec, Profile and Environment name that meet every rule.

    ``image.tag`` is absent, ``latest``, or another valid tag, so the only
    Issue the triple can yield is the ``latest`` warning at
    ``spec.image.tag`` (Property 1). ``spec.secrets`` is not empty only
    together with ``profile.secrets.kind`` and a ``secret_path_pattern`` in
    every Environment (K-22). When ``enforce_domain_suffix`` is true,
    ``ingress.host`` equals the selected ``domain_suffix`` or ends with
    ``"." + domain_suffix``.
    """
    env_names = draw(_ENV_NAMES)
    environment = draw(st.sampled_from(env_names))
    name = draw(_SERVICE_NAME)
    enforce = draw(st.booleans())
    suffixes = {env: draw(_HOSTNAME) for env in env_names}

    # --- spec ---
    image: Data = {"repository": draw(_IMAGE_REPOSITORY)}
    tag_kind = draw(_TAG_KIND)
    if tag_kind == "latest":
        image["tag"] = "latest"
    elif tag_kind == "other":
        image["tag"] = draw(_NON_LATEST_TAG)

    spec: Data = {"version": 1, "name": name, "image": image}
    spec["port"] = draw(_SPEC_PORT)
    if draw(st.booleans()):
        spec["description"] = draw(_DESCRIPTION)
    if draw(st.booleans()):
        spec["replicas"] = draw(_REPLICAS)

    defaults: Data = {"requests": {}, "limits": {}}
    spec_resources: Data = {}
    for field in ("cpu", "memory"):
        p_req, p_lim, s_req, s_lim = draw(_RESOURCE_FIELD)
        defaults["requests"][field] = p_req
        defaults["limits"][field] = p_lim
        for section, value in (("requests", s_req), ("limits", s_lim)):
            if value is not None:
                spec_resources.setdefault(section, {})[field] = value
    if spec_resources or draw(st.booleans()):
        spec["resources"] = spec_resources

    env = draw(_ENV)
    if env or draw(st.booleans()):
        spec["env"] = env
    secrets = [s for s in draw(_SECRET_NAMES) if s not in env]
    if secrets or draw(st.booleans()):
        spec["secrets"] = secrets

    ingress: Data = {}
    enabled = draw(_INGRESS_ENABLED)
    if enabled is not None:
        ingress["enabled"] = enabled
    if enabled is True or draw(st.booleans()):
        suffix = suffixes[environment]
        if not enforce:
            ingress["host"] = draw(_HOSTNAME)
        elif draw(st.booleans()):
            ingress["host"] = suffix
        else:
            ingress["host"] = f"{draw(_HOSTNAME)}.{suffix}"
    if draw(st.booleans()):
        ingress["tls"] = draw(st.booleans())
    if draw(st.booleans()):
        ingress["path"] = draw(_HTTP_PATH)
    if ingress or draw(st.booleans()):
        spec["ingress"] = ingress

    if draw(st.booleans()):
        spec["probes"] = draw(_PROBES)
    if draw(st.booleans()):
        spec["ci"] = draw(_CI)
    if draw(st.booleans()):
        spec["overrides"] = draw(_OVERRIDES)

    # --- profile ---
    environments = []
    for env_name in env_names:
        entry: Data = {
            "name": env_name,
            "argocd_destination": draw(_NON_EMPTY),
            "namespace_pattern": draw(_NAMESPACE_PATTERN),
            "domain_suffix": suffixes[env_name],
            "ingress_class": draw(_NON_EMPTY),
        }
        if secrets or draw(st.booleans()):
            entry["secret_path_pattern"] = draw(_SECRET_PATH_PATTERN)
        environments.append(entry)

    profile: Data = {
        "git": {"host_url": draw(_GIT_HOST_URL)},
        "registry": {"host": draw(_REGISTRY_HOST)},
        "gitops": {
            "repo": draw(_GITOPS_REPO),
            "branch": draw(_BRANCH),
            "chart_path": draw(_RELATIVE_PATH),
            "values_path": draw(_YAML_PATTERN_PATH),
            "app_path": draw(_YAML_PATTERN_PATH),
        },
        "argocd": {"namespace": draw(_NON_EMPTY), "project": draw(_NON_EMPTY)},
        "defaults": {"resources": defaults},
        "enforce_domain_suffix": enforce,
        "environments": environments,
    }
    if secrets:
        profile["secrets"] = draw(_PROFILE_SECRETS_REQUIRED)
    elif draw(st.booleans()):
        profile["secrets"] = draw(_PROFILE_SECRETS_OPTIONAL)

    return Inputs(spec=spec, profile=profile, environment=environment)


# --- Mutations ---------------------------------------------------------------


@dataclass(frozen=True)
class Mutation:
    """One way to break exactly one rule of valid input data.

    ``apply(inputs)`` returns ``(new_inputs, expected_path)`` and leaves
    ``inputs`` unchanged.
    """

    name: str
    change: Callable[[Inputs], str]

    def apply(self, inputs: Inputs) -> tuple[Inputs, str]:
        copied = Inputs(
            spec=copy.deepcopy(inputs.spec),
            profile=copy.deepcopy(inputs.profile),
            environment=inputs.environment,
        )
        path = self.change(copied)
        return copied, path

    def __repr__(self) -> str:  # Short name in Hypothesis failure reports.
        return f"Mutation({self.name!r})"


_PLACEHOLDER_VALUE = "not-a-secret-value"


def _section(data: Data, *keys: str) -> Data:
    """Return the mapping at ``keys``, creating empty mappings on the way."""
    for key in keys:
        data = data.setdefault(key, {})
    return data


def _spec_path(*loc: str | int) -> str:
    return format_path("spec", loc)


def _profile_path(*loc: str | int) -> str:
    return format_path("profile", loc)


def _env_index(inputs: Inputs) -> int:
    names = [e["name"] for e in inputs.profile["environments"]]
    return names.index(inputs.environment)


def _fresh_key(spec: Data, base: str) -> str:
    """An ``env``/``secrets`` name used by neither ``env`` nor ``secrets``."""
    taken = set(spec.get("env", {})) | set(spec.get("secrets", []))
    candidate, n = base, 0
    while candidate in taken:
        n += 1
        candidate = f"{base}_{n}"
    return candidate


def _set_spec(loc: tuple[str, ...], value: object) -> Callable[[Inputs], str]:
    def change(inputs: Inputs) -> str:
        _section(inputs.spec, *loc[:-1])[loc[-1]] = value
        return _spec_path(*loc)

    return change


def _del_spec(
    loc: tuple[str, ...], report: tuple[str, ...] | None = None
) -> Callable[[Inputs], str]:
    def change(inputs: Inputs) -> str:
        _section(inputs.spec, *loc[:-1]).pop(loc[-1], None)
        return _spec_path(*(report or loc))

    return change


def _replicas_max_below_min(inputs: Inputs) -> str:
    replicas = _section(inputs.spec, "replicas")
    minimum = max(replicas.get("min", 1), 2)
    replicas["min"] = minimum
    replicas["max"] = minimum - 1
    return _spec_path("replicas", "max")


def _limit_below_request(inputs: Inputs) -> str:
    _section(inputs.spec, "resources", "requests")["cpu"] = "2"
    _section(inputs.spec, "resources", "limits")["cpu"] = "1999m"
    return _spec_path("resources", "limits", "cpu")


def _make_room_in_env(spec: Data) -> Data:
    env = _section(spec, "env")
    while len(env) >= MAX_ENV_ENTRIES:
        env.pop(next(iter(env)))
    return env


def _env_key_pattern(inputs: Inputs) -> str:
    _make_room_in_env(inputs.spec)["log_level"] = "info"
    return _spec_path("env", "log_level")


def _env_value_type(inputs: Inputs) -> str:
    env = _section(inputs.spec, "env")
    key = next(iter(env)) if env else _fresh_key(inputs.spec, "PORT_NUMBER")
    env[key] = 8080
    return _spec_path("env", key)


def _env_too_many(inputs: Inputs) -> str:
    env = _section(inputs.spec, "env")
    n = 0
    while len(env) <= MAX_ENV_ENTRIES:
        env[_fresh_key(inputs.spec, f"EXTRA_{n}")] = "x"
        n += 1
    return _spec_path("env")


def _append_secret(value: object) -> Callable[[Inputs], str]:
    def change(inputs: Inputs) -> str:
        secrets = inputs.spec.setdefault("secrets", [])
        secrets.append(value)
        return _spec_path("secrets", len(secrets) - 1)

    return change


def _secrets_duplicate(inputs: Inputs) -> str:
    secrets = inputs.spec.setdefault("secrets", [])
    if not secrets:
        secrets.append(_fresh_key(inputs.spec, "DB_URL"))
    secrets.append(secrets[0])
    return _spec_path("secrets")


def _secrets_collide_env(inputs: Inputs) -> str:
    env = _section(inputs.spec, "env")
    if not env:
        env[_fresh_key(inputs.spec, "DB_URL")] = "x"
    secrets = inputs.spec.setdefault("secrets", [])
    secrets.append(next(iter(env)))
    return _spec_path("secrets", len(secrets) - 1)


def _ingress_host_required(inputs: Inputs) -> str:
    ingress = _section(inputs.spec, "ingress")
    ingress["enabled"] = True
    ingress.pop("host", None)
    return _spec_path("ingress", "host")


def _ingress_domain_suffix(inputs: Inputs) -> str:
    inputs.profile["enforce_domain_suffix"] = True
    suffix = inputs.profile["environments"][_env_index(inputs)]["domain_suffix"]
    # One label, so it can be neither the suffix nor end with "." + suffix.
    host = ("zz" + suffix.replace(".", "-"))[:63].rstrip("-")
    _section(inputs.spec, "ingress")["host"] = host
    return _spec_path("ingress", "host")


def _spec_extra(inputs: Inputs) -> str:
    inputs.spec["extra"] = True
    return _spec_path("extra")


_SPEC_MUTATIONS: tuple[Mutation, ...] = (
    Mutation("version-const", _set_spec(("version",), 2)),
    Mutation("version-type", _set_spec(("version",), "1")),
    Mutation("version-missing", _del_spec(("version",))),
    Mutation("name-pattern", _set_spec(("name",), "Payment_API")),
    Mutation("name-length", _set_spec(("name",), "a" * (NAME_MAX_LENGTH + 1))),
    Mutation("name-type", _set_spec(("name",), 123)),
    Mutation("name-missing", _del_spec(("name",))),
    Mutation(
        "description-length",
        _set_spec(("description",), "x" * (DESCRIPTION_MAX_LENGTH + 1)),
    ),
    Mutation("description-null", _set_spec(("description",), None)),
    Mutation("image-missing", _del_spec(("image",), ("image", "repository"))),
    Mutation("image-type", _set_spec(("image",), "team/app:1.0")),
    Mutation("image-repository-missing", _del_spec(("image", "repository"))),
    Mutation(
        "image-repository-pattern", _set_spec(("image", "repository"), "Team/App")
    ),
    Mutation("image-tag-pattern", _set_spec(("image", "tag"), "-bad")),
    Mutation("image-tag-type", _set_spec(("image", "tag"), 1.0)),
    Mutation("image-unknown-field", _set_spec(("image", "digest"), "sha256:00")),
    Mutation("port-below", _set_spec(("port",), PORT_MIN - 1)),
    Mutation("port-above", _set_spec(("port",), PORT_MAX + 1)),
    Mutation("port-type", _set_spec(("port",), "8080")),
    Mutation("port-bool", _set_spec(("port",), True)),
    Mutation("port-missing", _del_spec(("port",))),
    Mutation("replicas-min-range", _set_spec(("replicas", "min"), 0)),
    Mutation("replicas-max-range", _set_spec(("replicas", "max"), REPLICAS_MAX + 1)),
    Mutation("replicas-max-below-min", _replicas_max_below_min),
    Mutation(
        "replicas-cpu-target-range",
        _set_spec(("replicas", "cpuTarget"), CPU_TARGET_MAX + 1),
    ),
    Mutation("replicas-unknown-field", _set_spec(("replicas", "maximum"), 3)),
    Mutation(
        "resources-quantity-pattern",
        _set_spec(("resources", "requests", "cpu"), "-1"),
    ),
    Mutation(
        "resources-quantity-type",
        _set_spec(("resources", "limits", "memory"), 512),
    ),
    Mutation("resources-limit-below-request", _limit_below_request),
    Mutation(
        "resources-unknown-field",
        _set_spec(("resources", "requests", "gpu"), "1"),
    ),
    Mutation("env-key-pattern", _env_key_pattern),
    Mutation("env-value-type", _env_value_type),
    Mutation("env-too-many", _env_too_many),
    Mutation("env-type", _set_spec(("env",), ["LOG_LEVEL=info"])),
    Mutation("secrets-map", _set_spec(("secrets",), {"DB_URL": _PLACEHOLDER_VALUE})),
    Mutation("secrets-string", _set_spec(("secrets",), "DB_URL")),
    Mutation("secrets-element-map", _append_secret({"DB_URL": _PLACEHOLDER_VALUE})),
    Mutation("secrets-element-pattern", _append_secret("db_url")),
    Mutation("secrets-duplicate", _secrets_duplicate),
    Mutation("secrets-collide-env", _secrets_collide_env),
    Mutation("ingress-host-required", _ingress_host_required),
    Mutation(
        "ingress-host-pattern", _set_spec(("ingress", "host"), "Pay_API.example.com")
    ),
    Mutation("ingress-host-ipv4", _set_spec(("ingress", "host"), "10.0.0.1")),
    Mutation("ingress-domain-suffix", _ingress_domain_suffix),
    Mutation("ingress-enabled-type", _set_spec(("ingress", "enabled"), "yes")),
    Mutation("ingress-tls-type", _set_spec(("ingress", "tls"), "true")),
    Mutation("ingress-path-pattern", _set_spec(("ingress", "path"), "api")),
    Mutation("ingress-null", _set_spec(("ingress",), None)),
    Mutation("probes-path-pattern", _set_spec(("probes", "path"), "/health check")),
    Mutation("ci-dockerfile-absolute", _set_spec(("ci", "dockerfile"), "/Dockerfile")),
    Mutation("ci-dockerfile-parent", _set_spec(("ci", "dockerfile"), "../Dockerfile")),
    Mutation(
        "ci-test-command-multiline",
        _set_spec(("ci", "test", "command"), "make\ntest"),
    ),
    Mutation(
        "ci-test-command-edge-space",
        _set_spec(("ci", "test", "command"), " make test"),
    ),
    Mutation("ci-deploy-branch-pattern", _set_spec(("ci", "deployBranch"), "-main")),
    Mutation("ci-unknown-field", _set_spec(("ci", "deploy_branch"), "main")),
    Mutation(
        "overrides-helm-secrets",
        _set_spec(("overrides", "helm", "secrets"), {"DB_URL": _PLACEHOLDER_VALUE}),
    ),
    Mutation(
        "overrides-argocd-project", _set_spec(("overrides", "argocd", "project"), "x")
    ),
    Mutation(
        "overrides-argocd-destination",
        _set_spec(("overrides", "argocd", "destination"), {}),
    ),
    Mutation("overrides-helm-type", _set_spec(("overrides", "helm"), ["a"])),
    Mutation(
        "overrides-helm-non-string-key", _set_spec(("overrides", "helm"), {1: "x"})
    ),
    Mutation("overrides-unknown-field", _set_spec(("overrides", "kustomize"), {})),
    Mutation("unknown-top-level-field", _spec_extra),
)


def spec_mutations() -> tuple[Mutation, ...]:
    """Catalog of spec mutations; each breaks exactly one spec rule."""
    return _SPEC_MUTATIONS


def _set_profile(loc: tuple[str, ...], value: object) -> Callable[[Inputs], str]:
    def change(inputs: Inputs) -> str:
        _section(inputs.profile, *loc[:-1])[loc[-1]] = value
        return _profile_path(*loc)

    return change


def _del_profile(loc: tuple[str, ...]) -> Callable[[Inputs], str]:
    def change(inputs: Inputs) -> str:
        _section(inputs.profile, *loc[:-1]).pop(loc[-1])
        return _profile_path(*loc)

    return change


def _set_env(key: str, value: object) -> Callable[[Inputs], str]:
    """Set ``key`` in the selected Environment entry."""

    def change(inputs: Inputs) -> str:
        index = _env_index(inputs)
        inputs.profile["environments"][index][key] = value
        return _profile_path("environments", index, key)

    return change


def _del_env(key: str) -> Callable[[Inputs], str]:
    def change(inputs: Inputs) -> str:
        index = _env_index(inputs)
        inputs.profile["environments"][index].pop(key)
        return _profile_path("environments", index, key)

    return change


def _env_entry_type(inputs: Inputs) -> str:
    index = _env_index(inputs)
    inputs.profile["environments"][index] = inputs.environment
    return _profile_path("environments", index)


def _env_duplicate(inputs: Inputs) -> str:
    environments = inputs.profile["environments"]
    environments.append(copy.deepcopy(environments[_env_index(inputs)]))
    return _profile_path("environments")


_PROFILE_MUTATIONS: tuple[Mutation, ...] = (
    Mutation("git-missing", _del_profile(("git",))),
    Mutation("git-host-url-missing", _del_profile(("git", "host_url"))),
    Mutation(
        "git-host-url-scheme",
        _set_profile(("git", "host_url"), "ftp://git.example.com"),
    ),
    Mutation(
        "git-host-url-trailing-slash",
        _set_profile(("git", "host_url"), "https://git.example.com/"),
    ),
    Mutation("git-token-unknown", _set_profile(("git", "token"), _PLACEHOLDER_VALUE)),
    Mutation("registry-host-missing", _del_profile(("registry", "host"))),
    Mutation("registry-host-type", _set_profile(("registry", "host"), 5000)),
    Mutation("registry-host-pattern", _set_profile(("registry", "host"), "registry")),
    Mutation("gitops-repo-missing", _del_profile(("gitops", "repo"))),
    Mutation("gitops-repo-one-segment", _set_profile(("gitops", "repo"), "infra")),
    Mutation(
        "gitops-repo-dot-git", _set_profile(("gitops", "repo"), "group/infra.git")
    ),
    Mutation("gitops-branch-missing", _del_profile(("gitops", "branch"))),
    Mutation("gitops-branch-pattern", _set_profile(("gitops", "branch"), "-main")),
    Mutation("gitops-chart-path-missing", _del_profile(("gitops", "chart_path"))),
    Mutation(
        "gitops-chart-path-absolute", _set_profile(("gitops", "chart_path"), "/charts")
    ),
    Mutation(
        "gitops-chart-path-parent",
        _set_profile(("gitops", "chart_path"), "charts/../x"),
    ),
    Mutation("gitops-values-path-missing", _del_profile(("gitops", "values_path"))),
    Mutation(
        "gitops-values-path-extension",
        _set_profile(("gitops", "values_path"), "values/{service}.yml"),
    ),
    Mutation(
        "gitops-values-path-placeholder",
        _set_profile(("gitops", "values_path"), "helm-values/{name}.yaml"),
    ),
    Mutation("gitops-app-path-missing", _del_profile(("gitops", "app_path"))),
    Mutation(
        "gitops-app-path-absolute",
        _set_profile(("gitops", "app_path"), "/argocd/{service}.yaml"),
    ),
    Mutation(
        "gitops-app-path-placeholder",
        _set_profile(("gitops", "app_path"), "argocd/{service}-{environment}.yaml"),
    ),
    Mutation("argocd-namespace-missing", _del_profile(("argocd", "namespace"))),
    Mutation("argocd-namespace-type", _set_profile(("argocd", "namespace"), 1)),
    Mutation("argocd-project-empty", _set_profile(("argocd", "project"), "")),
    Mutation("secrets-kind-enum", _set_profile(("secrets", "kind"), "aws")),
    Mutation("secrets-addr-type", _set_profile(("secrets", "addr"), 8200)),
    Mutation(
        "secrets-unknown-field", _set_profile(("secrets", "token"), _PLACEHOLDER_VALUE)
    ),
    Mutation(
        "defaults-quantity-pattern",
        _set_profile(("defaults", "resources", "requests", "cpu"), "100 m"),
    ),
    Mutation(
        "defaults-quantity-missing",
        _del_profile(("defaults", "resources", "limits", "memory")),
    ),
    Mutation("enforce-domain-suffix-missing", _del_profile(("enforce_domain_suffix",))),
    Mutation(
        "enforce-domain-suffix-type", _set_profile(("enforce_domain_suffix",), "true")
    ),
    Mutation("unknown-top-level-field", _set_profile(("extra",), True)),
    Mutation("environments-missing", _del_profile(("environments",))),
    Mutation("environments-type", _set_profile(("environments",), {})),
    Mutation("environments-empty", _set_profile(("environments",), [])),
    Mutation("environments-duplicate-name", _env_duplicate),
    Mutation("environment-entry-type", _env_entry_type),
    Mutation("environment-name-missing", _del_env("name")),
    Mutation("environment-name-pattern", _set_env("name", "Staging")),
    Mutation(
        "environment-name-length",
        _set_env("name", "a" * (ENVIRONMENT_NAME_MAX_LENGTH + 1)),
    ),
    Mutation("environment-destination-missing", _del_env("argocd_destination")),
    Mutation("environment-ingress-class-empty", _set_env("ingress_class", "")),
    Mutation("environment-domain-suffix-missing", _del_env("domain_suffix")),
    Mutation(
        "environment-domain-suffix-wildcard", _set_env("domain_suffix", "*.example.com")
    ),
    Mutation("environment-namespace-missing", _del_env("namespace_pattern")),
    Mutation(
        "environment-namespace-placeholder", _set_env("namespace_pattern", "{svc}")
    ),
    Mutation(
        "environment-namespace-not-label", _set_env("namespace_pattern", "Apps_{env}")
    ),
    Mutation("environment-namespace-too-long", _set_env("namespace_pattern", "n" * 64)),
    Mutation(
        "environment-secret-path-placeholder",
        _set_env("secret_path_pattern", "apps/{team}"),
    ),
    Mutation("environment-unknown-field", _set_env("vault_token", _PLACEHOLDER_VALUE)),
)


def profile_mutations() -> tuple[Mutation, ...]:
    """Catalog of Profile mutations; each breaks exactly one Profile rule."""
    return _PROFILE_MUTATIONS
