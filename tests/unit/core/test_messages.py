import inspect

import pytest

from platypus_cd.core.messages import (
    JSON_TYPES,
    PATTERN_DESCRIPTIONS,
    RULE_PARAMS,
    Rule,
    message,
)
from platypus_cd.core.spec import (
    MAX_ENV_ENTRIES,
    NAME_MAX_LENGTH,
    NAME_PATTERN,
    PORT_MAX,
    PORT_MIN,
)

# Minimal valid parameters per rule, all taken from rule metadata.
SAMPLE_PARAMS: dict[Rule, dict[str, object]] = {
    Rule.TYPE: {"expected_type": "integer"},
    Rule.REQUIRED: {},
    Rule.UNKNOWN_FIELD: {},
    Rule.ENUM: {"allowed": ("openbao", "vault")},
    Rule.PATTERN: {"pattern": NAME_PATTERN},
    Rule.LENGTH: {"maximum": NAME_MAX_LENGTH},
    Rule.RANGE: {"minimum": PORT_MIN, "maximum": PORT_MAX},
    Rule.ENTRY_COUNT: {"maximum": MAX_ENV_ENTRIES},
    Rule.NON_STRING_KEY: {},
    Rule.INVALID_VALUE: {},
    Rule.REPLICAS_MAX_BELOW_MIN: {},
    Rule.LIMIT_BELOW_REQUEST: {},
    Rule.DUPLICATE_SECRET: {},
    Rule.SECRET_COLLIDES_ENV: {},
    Rule.INGRESS_HOST_REQUIRED: {},
    Rule.DOMAIN_SUFFIX: {},
    Rule.FORBIDDEN_OVERRIDE_KEY: {"section": "helm"},
    Rule.UNKNOWN_PLACEHOLDER: {},
    Rule.NAMESPACE_NOT_DNS_LABEL: {"maximum": 63},
    Rule.DUPLICATE_ENVIRONMENT: {},
    Rule.ENVIRONMENT_NOT_FOUND: {
        "environment": "prod",
        "environments": ("staging", "production"),
    },
    Rule.LATEST_TAG: {},
    Rule.ADAPTER_FAILED: {
        "adapter": "helm",
        "operation": "render",
        "exception_class": "KeyError",
    },
    Rule.UNSUPPORTED_CONTRACT_VERSION: {"adapter": "helm"},
    Rule.DUPLICATE_ARTIFACT_PATH: {"adapter": "argocd", "other_adapter": "helm"},
    Rule.TEMPLATE_FAILED: {"adapter": "helm", "template_version": "1.0.0"},
}

# Names that would carry the value that broke a rule.
INPUT_VALUE_NAMES = {"value", "values", "input", "data", "actual", "instance", "key"}


def test_every_rule_has_catalog_entry_and_sample():
    assert set(RULE_PARAMS) == set(Rule)
    assert set(SAMPLE_PARAMS) == set(Rule)


@pytest.mark.parametrize("rule", list(Rule))
def test_every_rule_builds_non_empty_english_message(rule):
    text = message(rule, **SAMPLE_PARAMS[rule])
    assert text.strip()
    assert text.isascii()
    assert "\n" not in text


def test_port_message_names_range():
    text = message(Rule.RANGE, minimum=PORT_MIN, maximum=PORT_MAX)
    assert "1" in text
    assert "65535" in text
    assert text == "must be from 1 to 65535"


def test_latest_message_names_latest():
    assert "latest" in message(Rule.LATEST_TAG)


def test_builder_signature_has_no_input_value_parameter():
    sig = inspect.signature(message)
    params = list(sig.parameters.values())
    assert params[0].name == "rule"
    kinds = {p.kind for p in params[1:]}
    assert kinds == {inspect.Parameter.KEYWORD_ONLY}
    assert not INPUT_VALUE_NAMES & set(sig.parameters)
    accepted = {name for req, opt in RULE_PARAMS.values() for name in req | opt}
    assert accepted == set(sig.parameters) - {"rule"}


def test_builder_rejects_parameter_rule_does_not_accept():
    with pytest.raises(TypeError, match="does not accept"):
        message(Rule.DUPLICATE_SECRET, environment="staging")
    with pytest.raises(TypeError):
        message(Rule.REQUIRED, value="CANARY-1")  # type: ignore[call-arg]


def test_builder_requires_declared_parameters():
    with pytest.raises(TypeError, match="requires"):
        message(Rule.TYPE)
    with pytest.raises(TypeError, match="minimum or maximum"):
        message(Rule.RANGE)


@pytest.mark.parametrize(
    ("kwargs", "error"),
    [
        ({"rule": Rule.TYPE, "expected_type": "CANARY-1"}, ValueError),
        ({"rule": Rule.FORBIDDEN_OVERRIDE_KEY, "section": "secrets"}, ValueError),
        (
            {
                "rule": Rule.ADAPTER_FAILED,
                "adapter": "helm",
                "operation": "apply",
                "exception_class": "KeyError",
            },
            ValueError,
        ),
        (
            {
                "rule": Rule.ADAPTER_FAILED,
                "adapter": "helm",
                "operation": "render",
                "exception_class": "boom: CANARY-1",
            },
            ValueError,
        ),
        ({"rule": Rule.RANGE, "minimum": 5, "maximum": 1}, ValueError),
        ({"rule": Rule.RANGE, "minimum": True}, TypeError),
        ({"rule": Rule.ENUM, "allowed": "vault"}, TypeError),
        ({"rule": Rule.ENUM, "allowed": ()}, ValueError),
        ({"rule": Rule.LIMIT_BELOW_REQUEST, "limit_from_profile": 1}, TypeError),
        ({"rule": "required"}, TypeError),
    ],
)
def test_builder_rejects_values_outside_metadata(kwargs, error):
    with pytest.raises(error):
        message(**kwargs)


def test_type_message_uses_article():
    assert message(Rule.TYPE, expected_type="integer").startswith("must be an integer")
    assert message(Rule.TYPE, expected_type="string").startswith("must be a string")
    assert JSON_TYPES >= {"string", "integer", "array", "object", "boolean"}


def test_enum_message_lists_allowed_values():
    assert message(Rule.ENUM, allowed=("openbao", "vault")) == (
        "must be one of: 'openbao', 'vault'"
    )
    assert message(Rule.ENUM, allowed=[1]) == "must be one of: 1"


def test_pattern_message_uses_description_or_regex():
    assert message(Rule.PATTERN, pattern=NAME_PATTERN) == (
        "must be " + PATTERN_DESCRIPTIONS[NAME_PATTERN]
    )
    assert "DNS-1123" in message(Rule.PATTERN, pattern=NAME_PATTERN)
    assert message(Rule.PATTERN, pattern="^[a-z]$") == "must match the pattern ^[a-z]$"


def test_bounds_messages():
    assert message(Rule.LENGTH, maximum=200) == "length must be at most 200 characters"
    assert message(Rule.LENGTH, minimum=1) == "length must be at least 1 character"
    assert message(Rule.ENTRY_COUNT, maximum=50) == "must have at most 50 entries"
    assert message(Rule.RANGE, minimum=10, maximum=95) == "must be from 10 to 95"
    assert "63" in message(Rule.NAMESPACE_NOT_DNS_LABEL, maximum=63)


@pytest.mark.parametrize(
    ("from_limit", "from_request", "expected"),
    [
        (False, False, None),
        (True, False, "the limit comes from profile.defaults.resources"),
        (False, True, "the request comes from profile.defaults.resources"),
        (True, True, "the limit and the request come from profile.defaults.resources"),
    ],
)
def test_limit_message_names_profile_origin(from_limit, from_request, expected):
    text = message(
        Rule.LIMIT_BELOW_REQUEST,
        limit_from_profile=from_limit,
        request_from_profile=from_request,
    )
    assert "resources.requests" in text
    if expected is None:
        assert "profile" not in text
    else:
        assert expected in text


def test_environment_not_found_names_requested_and_available():
    text = message(
        Rule.ENVIRONMENT_NOT_FOUND,
        environment="prod",
        environments=["staging", "production"],
    )
    assert "'prod'" in text
    assert "'staging', 'production'" in text
    empty = message(Rule.ENVIRONMENT_NOT_FOUND, environment="x", environments=())
    assert empty.endswith("available: none")


def test_environment_name_is_escaped():
    text = message(
        Rule.ENVIRONMENT_NOT_FOUND, environment="a'\n\u2028b", environments=()
    )
    assert "\n" not in text
    assert "\u2028" not in text
    assert "'a\\'\\x0a\\u2028b'" in text


def test_adapter_messages():
    failed = message(
        Rule.ADAPTER_FAILED,
        adapter="helm",
        operation="validate",
        exception_class="ValueError",
    )
    assert "'helm'" in failed
    assert "validate" in failed
    assert "ValueError" in failed
    unsupported = message(Rule.UNSUPPORTED_CONTRACT_VERSION, adapter="x")
    assert "'1'" in unsupported
    dup = message(Rule.DUPLICATE_ARTIFACT_PATH, adapter="argocd", other_adapter="helm")
    assert "'argocd'" in dup
    assert "'helm'" in dup
    assert "helm@1.0.0" in message(
        Rule.TEMPLATE_FAILED, adapter="helm", template_version="1.0.0"
    )


def test_secret_messages_carry_no_names():
    for rule in (Rule.DUPLICATE_SECRET, Rule.SECRET_COLLIDES_ENV):
        assert RULE_PARAMS[rule] == (frozenset(), frozenset())
    assert "overrides.helm" in message(Rule.FORBIDDEN_OVERRIDE_KEY, section="helm")


def test_messages_are_deterministic():
    for rule in Rule:
        assert message(rule, **SAMPLE_PARAMS[rule]) == message(
            rule, **SAMPLE_PARAMS[rule]
        )
