"""Unit tests for Validator_Spec stage 3 (spec structure, K-14, K-18)."""

from __future__ import annotations

import copy
from typing import Any

import pytest

from platypus_cd.core.issues import Issue, Level
from platypus_cd.core.messages import Rule, message
from platypus_cd.core.schema import spec_validator
from platypus_cd.core.spec import (
    ENV_KEY_PATTERN,
    NAME_PATTERN,
    PORT_MAX,
    PORT_MIN,
    ServiceSpec,
)
from platypus_cd.core.spec_validation import validate_spec_structure

CANARY = "CANARY-9c2d"

# Example spec from docs/Perencanaan.md section 4.9 (no secrets values).
EXAMPLE: dict[str, Any] = {
    "version": 1,
    "name": "payment-api",
    "description": "Payment service",
    "image": {"repository": "team/payment-api", "tag": "1.4.2"},
    "port": 8080,
    "replicas": {"min": 2, "max": 5, "cpuTarget": 70},
    "resources": {
        "requests": {"cpu": "100m", "memory": "128Mi"},
        "limits": {"cpu": "500m", "memory": "512Mi"},
    },
    "env": {"LOG_LEVEL": "info"},
    "secrets": ["DB_PASSWORD"],
    "ingress": {"enabled": True, "host": "pay.example.com", "tls": True, "path": "/"},
    "probes": {"path": "/healthz"},
    "ci": {"dockerfile": "Dockerfile", "test": {"command": "make test"}},
    "overrides": {"helm": {"podAnnotations": {"a": "b"}}, "argocd": {}},
}


def _data(**changes: Any) -> dict[str, Any]:
    data = copy.deepcopy(EXAMPLE)
    data.update(changes)
    return data


def _issues(data: object) -> tuple[Issue, ...]:
    issues, spec = validate_spec_structure(data)  # type: ignore[arg-type]
    assert spec is None
    return issues


def _paths(data: object) -> list[str]:
    return [issue.path for issue in _issues(data)]


def _only(data: object, path: str) -> Issue:
    issues = _issues(data)
    assert [i.path for i in issues] == [path]
    assert issues[0].level is Level.ERROR
    return issues[0]


def test_valid_example_has_no_issues_and_returns_spec():
    issues, spec = validate_spec_structure(_data())
    assert issues == ()
    assert isinstance(spec, ServiceSpec)
    assert spec.name == "payment-api"


def test_one_issue_per_path_when_both_validators_report():
    data = _data(port=0)
    # Both sources really report this violation.
    assert [list(e.path) for e in spec_validator().iter_errors(data)] == [["port"]]
    with pytest.raises(ValueError):
        ServiceSpec.model_validate(data)
    issue = _only(data, "spec.port")
    assert issue.message == message(Rule.RANGE, minimum=PORT_MIN, maximum=PORT_MAX)


def test_unknown_field_path():
    data = _data()
    data["replicas"]["maximum"] = 3
    issue = _only(data, "spec.replicas.maximum")
    assert issue.message == message(Rule.UNKNOWN_FIELD)


def test_env_key_pattern_reported_at_key():
    data = _data(env={"log_level": "info", "OK": "x"})
    issue = _only(data, "spec.env.log_level")
    assert issue.message == message(Rule.PATTERN, pattern=ENV_KEY_PATTERN)


def test_secret_element_not_string_reported_at_index_without_content():
    data = _data(secrets=[{"DB_PASSWORD": CANARY}, "API_KEY"])
    issue = _only(data, "spec.secrets[0]")
    assert issue.message == message(Rule.TYPE, expected_type="string")
    assert CANARY not in issue.message
    assert "DB_PASSWORD" not in issue.message


def test_secret_element_pattern_reported_at_index():
    issue = _only(_data(secrets=["OK", "bad"]), "spec.secrets[1]")
    assert issue.message == message(Rule.PATTERN, pattern=ENV_KEY_PATTERN)


@pytest.mark.parametrize("secrets", [{"DB_PASSWORD": CANARY}, CANARY])
def test_secrets_not_a_list_reported_at_secrets_without_values(secrets: object):
    issue = _only(_data(secrets=secrets), "spec.secrets")
    assert issue.message == message(Rule.TYPE, expected_type="array")
    assert CANARY not in issue.message
    assert "DB_PASSWORD" not in issue.message


def test_missing_image_reported_at_repository():
    data = _data()
    del data["image"]
    issue = _only(data, "spec.image.repository")
    assert issue.message == message(Rule.REQUIRED)


def test_missing_required_fields_one_issue_each():
    data = _data()
    for key in ("version", "name", "port"):
        del data[key]
    data["image"] = {"tag": "1.0"}
    assert _paths(data) == [
        "spec.image.repository",
        "spec.name",
        "spec.port",
        "spec.version",
    ]


def test_pattern_wins_over_length():
    # jsonschema reports minLength and pattern, Pydantic reports length (K-14).
    issue = _only(_data(name=""), "spec.name")
    assert issue.message == message(Rule.PATTERN, pattern=NAME_PATTERN)


def test_type_wins_over_enum():
    # jsonschema reports const and type for "1" (K-14).
    issue = _only(_data(version="1"), "spec.version")
    assert issue.message == message(Rule.TYPE, expected_type="integer")


@pytest.mark.parametrize("version", [2, 0, True, 1.0])
def test_version_other_than_integer_one(version: object):
    assert _paths(_data(version=version)) == ["spec.version"]


@pytest.mark.parametrize(
    ("changes", "path"),
    [
        ({"name": "a" * 41}, "spec.name"),
        ({"name": "Payment"}, "spec.name"),
        ({"description": "x" * 201}, "spec.description"),
        ({"image": {"repository": "https://team/app"}}, "spec.image.repository"),
        ({"image": {"repository": "team/app:1.0"}}, "spec.image.repository"),
        ({"port": 65536}, "spec.port"),
        ({"port": "8080"}, "spec.port"),
        ({"replicas": {"min": 0}}, "spec.replicas.min"),
        ({"replicas": {"min": -1}}, "spec.replicas.min"),
        ({"replicas": {"cpuTarget": 9}}, "spec.replicas.cpuTarget"),
        ({"replicas": {"cpuTarget": 96}}, "spec.replicas.cpuTarget"),
        (
            {"resources": {"limits": {"memory": "512MB"}}},
            "spec.resources.limits.memory",
        ),
        ({"resources": {"requests": {"cpu": "-1"}}}, "spec.resources.requests.cpu"),
        ({"env": {f"K{i}": "v" for i in range(51)}}, "spec.env"),
        ({"env": {"LOG_LEVEL": 5}}, "spec.env.LOG_LEVEL"),
        ({"env": {"DEBUG": True}}, "spec.env.DEBUG"),
        ({"ingress": {"host": "Bad_Host"}}, "spec.ingress.host"),
        ({"ingress": {"path": ""}}, "spec.ingress.path"),
        (
            {"ingress": {"enabled": "true", "host": "a.example.com"}},
            "spec.ingress.enabled",
        ),
        ({"probes": {"path": "healthz"}}, "spec.probes.path"),
        ({"overrides": {"kustomize": {}}}, "spec.overrides.kustomize"),
        ({"overrides": {"helm": []}}, "spec.overrides.helm"),
        ({"extra": 1}, "spec.extra"),
    ],
)
def test_per_field_rule_paths(changes: dict[str, Any], path: str):
    _only(_data(**changes), path)


def test_registry_port_is_not_a_tag():
    issues, spec = validate_spec_structure(
        _data(image={"repository": "registry:5000/app"})
    )
    assert issues == ()
    assert spec is not None


def test_overrides_accept_any_nested_keys():
    overrides = {"helm": {"a": {"b": [{"c": None}]}}, "argocd": {"x": {"y": 1}}}
    issues, _spec = validate_spec_structure(_data(overrides=overrides))
    assert issues == ()


def test_all_violations_reported_in_one_pass():
    data = _data(port=0, name="Bad", description="x" * 201)
    data["replicas"]["maximum"] = 1
    data["env"] = {"bad": "x"}
    assert _paths(data) == [
        "spec.description",
        "spec.env.bad",
        "spec.name",
        "spec.port",
        "spec.replicas.maximum",
    ]


@pytest.mark.parametrize(
    ("data", "path"),
    [
        ({**EXAMPLE, 5: "x"}, "spec"),
        (_data(env={5: "x", "OK": "y"}), "spec.env"),
        (_data(env={True: None}), "spec.env"),
        (_data(env={None: 5}), "spec.env"),
        (_data(env={1.5: "x"}), "spec.env"),
        (_data(overrides={"helm": {None: 1}}), "spec.overrides.helm"),
    ],
)
def test_non_string_keys_reported_at_mapping(data: dict[Any, Any], path: str):
    issue = _only(data, path)
    assert issue.message == message(Rule.NON_STRING_KEY)


def test_env_key_named_like_pydantic_marker():
    issue = _only(_data(env={"[key]": 4}), "spec.env.[key]")
    assert issue.message == message(Rule.TYPE, expected_type="string")


@pytest.mark.parametrize("data", [[], None, CANARY, 5])
def test_root_not_a_mapping(data: object):
    issue = _only(data, "spec")
    assert issue.message == message(Rule.TYPE, expected_type="object")


def test_no_input_value_in_any_message():
    data = _data(
        name=CANARY,
        description=CANARY * 30,
        image={"repository": CANARY, "tag": CANARY + " x"},
        port=CANARY,
        env={CANARY: CANARY, "A": 1},
        secrets={CANARY: CANARY},
        ingress={"host": CANARY, "path": CANARY},
        ci={"dockerfile": "/" + CANARY, "deployBranch": "-" + CANARY},
    )
    data[CANARY] = CANARY
    issues = _issues(data)
    assert len(issues) >= 10
    assert all(CANARY not in issue.message for issue in issues)
    assert all(issue.message for issue in issues)


def test_validation_is_deterministic():
    data = _data(port=0, env={"bad": 1}, secrets=[1, "x"])
    assert validate_spec_structure(data) == validate_spec_structure(copy.deepcopy(data))
