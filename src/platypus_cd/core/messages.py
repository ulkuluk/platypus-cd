"""English message catalog for every Issue rule code (design engine-cli K-18).

Every Issue message is built here from a rule code (``Rule``) and parameters
taken from schema or model metadata: numeric limits, allowed enum values,
patterns, and JSON types. The text of jsonschema and Pydantic errors is never
used, because it can contain input values (design, Error Handling).

``message`` has no parameter that carries an input value. The value that
broke a rule, including secret key names (K-18) and anything under
``spec.secrets`` or ``spec.overrides.helm.secrets`` (Requirement 20.4), is
never passed in, so it cannot appear in a message. The Issue path already
points at the offending field, list element, or map key.

The only parameters that are not schema metadata are the exceptions listed
in design (Error Handling, Aturan pesan): the requested Environment name and
the list of Environment names (Requirement 6.3), Adapter names, the
operation name, the exception class name, and the Template version.

All messages are English (Requirement 5.5, 5.8), not empty, and name the
rule that was broken, for example the range 1 to 65535 for ``port``.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

from platypus_cd.core.contract import SUPPORTED_CONTRACT_VERSIONS
from platypus_cd.core.profile import (
    CHART_PATH_PATTERN,
    GIT_HOST_URL_PATTERN,
    GITOPS_FILE_PATH_PATTERN,
    GITOPS_REPO_PATTERN,
    REGISTRY_HOST_PATTERN,
)
from platypus_cd.core.quantity import QUANTITY_PATTERN
from platypus_cd.core.spec import (
    CI_DOCKERFILE_PATTERN,
    CI_TEST_COMMAND_PATTERN,
    DEPLOY_BRANCH_PATTERN,
    ENV_KEY_PATTERN,
    HOST_PATTERN,
    HTTP_PATH_PATTERN,
    IMAGE_REPOSITORY_PATTERN,
    IMAGE_TAG_PATTERN,
    NAME_PATTERN,
)

__all__ = [
    "JSON_TYPES",
    "PATTERN_DESCRIPTIONS",
    "RULE_PARAMS",
    "Rule",
    "message",
]


class Rule(StrEnum):
    """Rule codes. One catalog entry exists for every code."""

    # Per-field rules from the models and Skema_Spec.
    TYPE = "type"
    REQUIRED = "required"
    UNKNOWN_FIELD = "unknown-field"
    ENUM = "enum"
    PATTERN = "pattern"
    LENGTH = "length"
    RANGE = "range"
    ENTRY_COUNT = "entry-count"
    # A mapping key that is not a string (YAML ``5:``, ``true:``, ``null:``).
    # The Issue path is the mapping, because such a key has no path notation.
    NON_STRING_KEY = "non-string-key"
    # Fallback for a validation error type without a specific mapping.
    INVALID_VALUE = "invalid-value"
    # Cross-field rules and rules that need the Profile.
    REPLICAS_MAX_BELOW_MIN = "replicas-max-below-min"
    LIMIT_BELOW_REQUEST = "limit-below-request"
    DUPLICATE_SECRET = "duplicate-secret"
    SECRET_COLLIDES_ENV = "secret-collides-env"
    INGRESS_HOST_REQUIRED = "ingress-host-required"
    DOMAIN_SUFFIX = "domain-suffix"
    FORBIDDEN_OVERRIDE_KEY = "forbidden-override-key"
    UNKNOWN_PLACEHOLDER = "unknown-placeholder"
    NAMESPACE_NOT_DNS_LABEL = "namespace-not-dns-label"
    DUPLICATE_ENVIRONMENT = "duplicate-environment"
    ENVIRONMENT_NOT_FOUND = "environment-not-found"
    # Warnings.
    LATEST_TAG = "latest-tag"
    # Core and Adapter.
    ADAPTER_FAILED = "adapter-failed"
    UNSUPPORTED_CONTRACT_VERSION = "unsupported-contract-version"
    DUPLICATE_ARTIFACT_PATH = "duplicate-artifact-path"
    TEMPLATE_FAILED = "template-failed"


#: Type names accepted for ``expected_type`` (JSON Schema type names).
JSON_TYPES = frozenset(
    {"array", "boolean", "integer", "null", "number", "object", "string"}
)

_OPERATIONS = frozenset({"validate", "render"})
_OVERRIDE_SECTIONS = frozenset({"helm", "argocd"})

#: Human-readable descriptions for the patterns defined in the models. A
#: pattern without an entry is quoted as a regular expression.
PATTERN_DESCRIPTIONS: Mapping[str, str] = {
    NAME_PATTERN: (
        "a DNS-1123 label: lower-case letters, digits and '-', "
        "starting and ending with a letter or digit"
    ),
    IMAGE_REPOSITORY_PATTERN: (
        "a Docker image name without tag or digest, optionally starting "
        "with a registry host"
    ),
    IMAGE_TAG_PATTERN: (
        "a Docker tag: letters, digits, '_', '.' and '-', starting with a "
        "letter, digit or '_', at most 128 characters"
    ),
    ENV_KEY_PATTERN: ("upper-case letters, digits and '_', not starting with a digit"),
    QUANTITY_PATTERN: (
        "a Kubernetes quantity without sign, for example 250m, 0.5 or 512Mi"
    ),
    HOST_PATTERN: (
        "a lower-case DNS name without wildcard or trailing dot, whose "
        "last label starts with a letter"
    ),
    HTTP_PATH_PATTERN: "an HTTP path that starts with '/' and has no whitespace",
    CI_DOCKERFILE_PATTERN: (
        "a relative path of letters, digits, '.', '_', '-' and '/', "
        "without '..' segments"
    ),
    DEPLOY_BRANCH_PATTERN: (
        "a branch name of letters, digits, '.', '_', '-' and '/', without "
        "'..' and not starting with '-' or '/'"
    ),
    CI_TEST_COMMAND_PATTERN: (
        "a single line without control characters and without leading or "
        "trailing whitespace"
    ),
    GIT_HOST_URL_PATTERN: (
        "an http:// or https:// URL with host and optional port, without "
        "path or trailing '/'"
    ),
    REGISTRY_HOST_PATTERN: (
        "a registry host that contains '.' or ':' or is localhost, with an "
        "optional port"
    ),
    GITOPS_REPO_PATTERN: (
        "a repository path of two or more segments separated by '/', not "
        "ending in '.git'"
    ),
    CHART_PATH_PATTERN: (
        "a relative path without leading or trailing '/' and without "
        "empty, '.' or '..' segments"
    ),
    GITOPS_FILE_PATH_PATTERN: (
        "a relative path ending in '.yaml', without leading '/' and without "
        "empty, '.' or '..' segments"
    ),
}


@dataclass(frozen=True, slots=True)
class _Entry:
    required: frozenset[str]
    optional: frozenset[str]
    build: Callable[[Mapping[str, object]], str]


def _quote(text: str) -> str:
    """Quote a name, escaping quotes and non-printable characters."""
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


def _literal(value: object) -> str:
    if isinstance(value, str):
        return _quote(value)
    return str(value)


def _bounds(params: Mapping[str, object], unit: str = "") -> str:
    low = params.get("minimum")
    high = params.get("maximum")
    if low is not None and high is not None:
        text = f"from {low} to {high}"
    elif low is not None:
        text = f"at least {low}"
    else:
        text = f"at most {high}"
    if not unit:
        return text
    last = high if high is not None else low
    return f"{text} {unit[:-1] if last == 1 else unit}"


def _type(p: Mapping[str, object]) -> str:
    expected = str(p["expected_type"])
    article = "an" if expected[0] in "aeiou" else "a"
    return f"must be {article} {expected}; values of another type are not converted"


def _enum(p: Mapping[str, object]) -> str:
    allowed: tuple[object, ...] = p["allowed"]  # type: ignore[assignment]
    return "must be one of: " + ", ".join(_literal(v) for v in allowed)


def _pattern(p: Mapping[str, object]) -> str:
    pattern = str(p["pattern"])
    description = PATTERN_DESCRIPTIONS.get(pattern)
    if description is not None:
        return f"must be {description}"
    return f"must match the pattern {pattern}"


def _limit_below_request(p: Mapping[str, object]) -> str:
    text = "must be greater than or equal to the matching value in resources.requests"
    limit = bool(p.get("limit_from_profile"))
    request = bool(p.get("request_from_profile"))
    if limit and request:
        source = "the limit and the request come"
    elif limit:
        source = "the limit comes"
    elif request:
        source = "the request comes"
    else:
        return text
    return f"{text} ({source} from profile.defaults.resources)"


def _environment_not_found(p: Mapping[str, object]) -> str:
    names: tuple[str, ...] = p["environments"]  # type: ignore[assignment]
    available = ", ".join(_quote(n) for n in names) if names else "none"
    return (
        f"environment {_quote(str(p['environment']))} is not defined in "
        f"profile.environments; available: {available}"
    )


def _adapter_failed(p: Mapping[str, object]) -> str:
    return (
        f"adapter {_quote(str(p['adapter']))} failed during {p['operation']} "
        f"with {p['exception_class']}"
    )


def _unsupported_contract_version(p: Mapping[str, object]) -> str:
    supported = ", ".join(
        _quote(v) for v in sorted(SUPPORTED_CONTRACT_VERSIONS, key=lambda v: int(v))
    )
    return (
        f"adapter {_quote(str(p['adapter']))} declares an unsupported contract "
        f"version; supported versions: {supported}; the adapter was not run"
    )


def _duplicate_artifact_path(p: Mapping[str, object]) -> str:
    return (
        f"adapter {_quote(str(p['adapter']))} produced an artifact with the "
        f"same repo and path as adapter {_quote(str(p['other_adapter']))}"
    )


def _template_failed(p: Mapping[str, object]) -> str:
    return (
        f"template {p['adapter']}@{p['template_version']} failed to render; "
        "no artifact was produced from it"
    )


def _fixed(text: str) -> Callable[[Mapping[str, object]], str]:
    return lambda _p: text


def _entry(
    build: Callable[[Mapping[str, object]], str],
    required: Sequence[str] = (),
    optional: Sequence[str] = (),
) -> _Entry:
    return _Entry(frozenset(required), frozenset(optional), build)


_BOUNDS = ("minimum", "maximum")

_CATALOG: Mapping[Rule, _Entry] = {
    Rule.TYPE: _entry(_type, required=("expected_type",)),
    Rule.REQUIRED: _entry(_fixed("required field is missing")),
    Rule.UNKNOWN_FIELD: _entry(_fixed("unknown field is not allowed here")),
    Rule.ENUM: _entry(_enum, required=("allowed",)),
    Rule.PATTERN: _entry(_pattern, required=("pattern",)),
    Rule.LENGTH: _entry(
        lambda p: f"length must be {_bounds(p, 'characters')}", optional=_BOUNDS
    ),
    Rule.RANGE: _entry(lambda p: f"must be {_bounds(p)}", optional=_BOUNDS),
    Rule.ENTRY_COUNT: _entry(
        lambda p: f"must have {_bounds(p, 'entries')}", optional=_BOUNDS
    ),
    Rule.NON_STRING_KEY: _entry(_fixed("all keys in this mapping must be strings")),
    Rule.INVALID_VALUE: _entry(_fixed("value is not valid for this field")),
    Rule.REPLICAS_MAX_BELOW_MIN: _entry(
        _fixed("must be greater than or equal to replicas.min")
    ),
    Rule.LIMIT_BELOW_REQUEST: _entry(
        _limit_below_request, optional=("limit_from_profile", "request_from_profile")
    ),
    Rule.DUPLICATE_SECRET: _entry(_fixed("secret key names must be unique")),
    Rule.SECRET_COLLIDES_ENV: _entry(
        _fixed("secret key name must not also be a key in env")
    ),
    Rule.INGRESS_HOST_REQUIRED: _entry(
        _fixed("is required and must not be empty when ingress.enabled is true")
    ),
    Rule.DOMAIN_SUFFIX: _entry(
        _fixed(
            "must equal the domain_suffix of the selected environment or end "
            "with '.' followed by it, because the profile sets "
            "enforce_domain_suffix to true"
        )
    ),
    Rule.FORBIDDEN_OVERRIDE_KEY: _entry(
        lambda p: f"this top-level key is not allowed in overrides.{p['section']}",
        required=("section",),
    ),
    Rule.UNKNOWN_PLACEHOLDER: _entry(
        _fixed("only the placeholders {service} and {env} are allowed")
    ),
    Rule.NAMESPACE_NOT_DNS_LABEL: _entry(
        lambda p: (
            "must produce a DNS-1123 label of at most "
            f"{p['maximum']} characters after substituting {{service}} and {{env}}"
        ),
        required=("maximum",),
    ),
    Rule.DUPLICATE_ENVIRONMENT: _entry(_fixed("environment names must be unique")),
    Rule.ENVIRONMENT_NOT_FOUND: _entry(
        _environment_not_found, required=("environment", "environments")
    ),
    Rule.LATEST_TAG: _entry(
        _fixed(
            "image tag 'latest' is mutable and makes deployments not "
            "reproducible; set a specific tag"
        )
    ),
    Rule.ADAPTER_FAILED: _entry(
        _adapter_failed, required=("adapter", "operation", "exception_class")
    ),
    Rule.UNSUPPORTED_CONTRACT_VERSION: _entry(
        _unsupported_contract_version, required=("adapter",)
    ),
    Rule.DUPLICATE_ARTIFACT_PATH: _entry(
        _duplicate_artifact_path, required=("adapter", "other_adapter")
    ),
    Rule.TEMPLATE_FAILED: _entry(
        _template_failed, required=("adapter", "template_version")
    ),
}

#: Parameters each rule requires and accepts: ``{rule: (required, optional)}``.
RULE_PARAMS: Mapping[Rule, tuple[frozenset[str], frozenset[str]]] = {
    rule: (entry.required, entry.optional) for rule, entry in _CATALOG.items()
}


def _check_int(name: str, value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be int")


def _check_str(name: str, value: object) -> None:
    if not isinstance(value, str) or not value:
        raise TypeError(f"{name} must be a non-empty str")


def message(
    rule: Rule,
    *,
    expected_type: str | None = None,
    allowed: Sequence[str | int] | None = None,
    pattern: str | None = None,
    minimum: int | None = None,
    maximum: int | None = None,
    limit_from_profile: bool | None = None,
    request_from_profile: bool | None = None,
    section: str | None = None,
    environment: str | None = None,
    environments: Sequence[str] | None = None,
    adapter: str | None = None,
    operation: str | None = None,
    exception_class: str | None = None,
    other_adapter: str | None = None,
    template_version: str | None = None,
) -> str:
    """Build the English message for ``rule`` from rule metadata.

    Each rule accepts only the parameters listed in ``RULE_PARAMS``. Passing
    a parameter the rule does not accept, or leaving out a required one,
    raises ``TypeError``. Parameter values outside their known set (for
    example an ``expected_type`` that is not a JSON type) raise
    ``ValueError``.
    """
    if not isinstance(rule, Rule):
        raise TypeError("rule must be a Rule")
    given: dict[str, object] = {
        name: value
        for name, value in (
            ("expected_type", expected_type),
            ("allowed", allowed),
            ("pattern", pattern),
            ("minimum", minimum),
            ("maximum", maximum),
            ("limit_from_profile", limit_from_profile),
            ("request_from_profile", request_from_profile),
            ("section", section),
            ("environment", environment),
            ("environments", environments),
            ("adapter", adapter),
            ("operation", operation),
            ("exception_class", exception_class),
            ("other_adapter", other_adapter),
            ("template_version", template_version),
        )
        if value is not None
    }
    entry = _CATALOG[rule]
    unexpected = given.keys() - entry.required - entry.optional
    if unexpected:
        raise TypeError(f"{rule} does not accept: {', '.join(sorted(unexpected))}")
    missing = entry.required - given.keys()
    if missing:
        raise TypeError(f"{rule} requires: {', '.join(sorted(missing))}")
    _validate(rule, given)
    return entry.build(given)


def _validate(rule: Rule, given: dict[str, object]) -> None:
    for name in ("minimum", "maximum"):
        if name in given:
            _check_int(name, given[name])
    if rule in (Rule.LENGTH, Rule.RANGE, Rule.ENTRY_COUNT):
        if "minimum" not in given and "maximum" not in given:
            raise TypeError(f"{rule} requires minimum or maximum")
        low, high = given.get("minimum"), given.get("maximum")
        if isinstance(low, int) and isinstance(high, int) and low > high:
            raise ValueError("minimum must not be greater than maximum")
    for name in ("limit_from_profile", "request_from_profile"):
        if name in given and not isinstance(given[name], bool):
            raise TypeError(f"{name} must be bool")
    for name in (
        "expected_type",
        "pattern",
        "section",
        "adapter",
        "operation",
        "exception_class",
        "other_adapter",
        "template_version",
    ):
        if name in given:
            _check_str(name, given[name])
    # The requested Environment name comes from the caller and may be empty;
    # it is quoted in the message either way (Requirement 6.3).
    if "environment" in given and not isinstance(given["environment"], str):
        raise TypeError("environment must be str")
    if "expected_type" in given and given["expected_type"] not in JSON_TYPES:
        raise ValueError("expected_type must be a JSON Schema type name")
    if "section" in given and given["section"] not in _OVERRIDE_SECTIONS:
        raise ValueError("section must be 'helm' or 'argocd'")
    if "operation" in given and given["operation"] not in _OPERATIONS:
        raise ValueError("operation must be 'validate' or 'render'")
    if "exception_class" in given and not str(given["exception_class"]).isidentifier():
        raise ValueError("exception_class must be a class name")
    if "allowed" in given:
        given["allowed"] = _sequence("allowed", given["allowed"], (str, int))
        if not given["allowed"]:
            raise ValueError("allowed must not be empty")
    if "environments" in given:
        given["environments"] = _sequence("environments", given["environments"], (str,))


def _sequence(name: str, value: object, types: tuple[type, ...]) -> tuple[object, ...]:
    if isinstance(value, str | bytes) or not isinstance(value, Sequence):
        raise TypeError(f"{name} must be a sequence")
    items = tuple(value)
    for item in items:
        if isinstance(item, bool) or not isinstance(item, types):
            raise TypeError(f"{name} has an element of the wrong type")
    return items
