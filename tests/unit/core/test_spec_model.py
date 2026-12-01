"""Unit tests for the ServiceSpec model (Requirement 2, 20.1)."""

from __future__ import annotations

import copy
import re
from typing import Any

import pytest
from pydantic import ValidationError

from platypus_cd.core import spec as spec_module
from platypus_cd.core.spec import ServiceSpec, to_data

# Example spec from docs/Perencanaan.md section 4.9.
EXAMPLE: dict[str, Any] = {
    "version": 1,
    "name": "payment-api",
    "description": "API pembayaran",
    "image": {"repository": "registry.example.com/team/payment-api", "tag": "latest"},
    "port": 8080,
    "replicas": {"min": 2, "max": 6, "cpuTarget": 80},
    "resources": {
        "requests": {"cpu": "100m", "memory": "128Mi"},
        "limits": {"cpu": "500m", "memory": "512Mi"},
    },
    "env": {"LOG_LEVEL": "info"},
    "secrets": ["DB_URL", "API_KEY"],
    "ingress": {"enabled": True, "host": "pay.example.com", "tls": True, "path": "/"},
    "probes": {"path": "/healthz"},
    "ci": {
        "dockerfile": "Dockerfile",
        "test": {"command": "make test"},
        "deployBranch": "main",
    },
    "overrides": {"helm": {}, "argocd": {}},
}

MINIMAL: dict[str, Any] = {
    "version": 1,
    "name": "payment-api",
    "image": {"repository": "team/payment-api"},
    "port": 8080,
}


def _with(path: tuple[str | int, ...], value: Any, base: dict[str, Any] = EXAMPLE):
    data = copy.deepcopy(base)
    node: Any = data
    for part in path[:-1]:
        node = node[part]
    node[path[-1]] = value
    return data


def _without(path: tuple[str, ...], base: dict[str, Any] = EXAMPLE):
    data = copy.deepcopy(base)
    node: Any = data
    for part in path[:-1]:
        node = node[part]
    del node[path[-1]]
    return data


def _error_locs(data: dict[str, Any]) -> list[tuple[str | int, ...]]:
    with pytest.raises(ValidationError) as exc_info:
        ServiceSpec.model_validate(data)
    return [tuple(e["loc"]) for e in exc_info.value.errors()]


def _assert_rejected_at(data: dict[str, Any], loc: tuple[str | int, ...]) -> None:
    assert _error_locs(data) == [loc]


# --- Accepted input and defaults ---------------------------------------------


def test_accepts_example_spec_from_4_9() -> None:
    spec = ServiceSpec.model_validate(EXAMPLE)
    assert spec.name == "payment-api"
    assert spec.replicas.cpu_target == 80
    assert spec.ci.deploy_branch == "main"
    assert spec.secrets == ["DB_URL", "API_KEY"]
    assert spec.resources.limits.memory == "512Mi"


def test_static_defaults_applied_requirement_2_18() -> None:
    spec = ServiceSpec.model_validate(MINIMAL)
    assert spec.description == ""
    assert spec.image.tag == "latest"
    assert spec.replicas.min == 1
    assert spec.replicas.cpu_target == 80
    assert spec.env == {}
    assert spec.secrets == []
    assert spec.ingress.enabled is False
    assert spec.ingress.tls is True
    assert spec.ingress.path == "/"
    assert spec.probes.path == "/healthz"
    assert spec.ci.dockerfile == "Dockerfile"
    assert spec.ci.test.command == ""
    assert spec.ci.deploy_branch == "main"
    assert spec.overrides.helm == {}
    assert spec.overrides.argocd == {}


def test_dynamic_defaults_stored_as_none() -> None:
    spec = ServiceSpec.model_validate(MINIMAL)
    assert spec.replicas.max is None
    for values in (spec.resources.requests, spec.resources.limits):
        assert values.cpu is None
        assert values.memory is None
    assert spec.ingress.host is None


@pytest.mark.parametrize("data", [EXAMPLE, MINIMAL], ids=["example", "minimal"])
def test_to_data_round_trip(data: dict[str, Any]) -> None:
    spec = ServiceSpec.model_validate(data)
    assert ServiceSpec.model_validate(to_data(spec)) == spec


def test_to_data_uses_aliases_and_drops_dynamic_defaults() -> None:
    dumped = to_data(ServiceSpec.model_validate(MINIMAL))
    assert dumped["replicas"] == {"min": 1, "cpuTarget": 80}
    assert dumped["ci"]["deployBranch"] == "main"
    assert dumped["resources"] == {"requests": {}, "limits": {}}
    assert "host" not in dumped["ingress"]


def test_to_data_keeps_null_inside_overrides() -> None:
    data = _with(("overrides", "helm"), {"a": None, "b": {"c": None}})
    spec = ServiceSpec.model_validate(data)
    assert to_data(spec)["overrides"]["helm"] == {"a": None, "b": {"c": None}}
    assert ServiceSpec.model_validate(to_data(spec)) == spec


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("name",), "a"),
        (("name",), "a" * 40),
        (("description",), "x" * 200),
        (("description",), "é" * 200),
        (("description",), ""),
        (("image", "repository"), "app"),
        (("image", "repository"), "registry:5000/app"),
        (("image", "repository"), "localhost/app"),
        (("image", "repository"), "localhost:5000/team/app"),
        (("image", "repository"), "Registry.Example.com/a__b/c-d.e"),
        (("image", "repository"), "a--b/c_d"),
        (("image", "tag"), "1.2.3-rc_1"),
        (("image", "tag"), "_" + "a" * 127),
        (("port",), 1),
        (("port",), 65535),
        (("replicas", "min"), 2147483647),
        (("replicas", "cpuTarget"), 10),
        (("replicas", "cpuTarget"), 95),
        (("resources", "limits", "cpu"), "0"),
        (("resources", "limits", "memory"), "1e3"),
        (("env",), {f"K_{i}": "v" for i in range(50)}),
        (("env",), {"_X": "1"}),
        (("secrets",), []),
        (("ingress", "host"), "localhost"),
        (("ingress", "host"), "a-1.b2.example.com"),
        (("ingress", "host"), ("a" * 63 + ".") * 3 + "b" * 61),
        (("ingress", "path"), "/api/v1"),
        (("probes", "path"), "/"),
        (("ci", "dockerfile"), "docker/app/Dockerfile.prod"),
        (("ci", "dockerfile"), "./.docker/...x/Dockerfile"),
        (("ci", "deployBranch"), "release/1.0"),
        (("ci", "deployBranch"), ".hidden"),
        (("ci", "test", "command"), ""),
        (("ci", "test", "command"), "pytest -q 'a b' && echo ok"),
        (("overrides", "helm"), {"secrets": {"x": [1, None, {"y": True}]}}),
        (("overrides", "argocd"), {"syncPolicy": {"automated": None}, "a": [1]}),
    ],
)
def test_accepts_valid_field_values(path: tuple[str, ...], value: Any) -> None:
    ServiceSpec.model_validate(_with(path, value))


# --- Rejected values: per-field rules ---------------------------------------


@pytest.mark.parametrize(
    ("path", "value"),
    [
        # 2.2 version
        (("version",), 2),
        (("version",), 0),
        # 2.3 name
        (("name",), "Payment-Api"),
        (("name",), "-payment"),
        (("name",), "payment-"),
        (("name",), "pay_api"),
        (("name",), ""),
        (("name",), "a" * 41),
        (("name",), "payment\n"),
        # 2.4 description
        (("description",), "x" * 201),
        # 2.5 repository
        (("image", "repository"), "https://registry.example.com/app"),
        (("image", "repository"), "team/payment-api:1.0"),
        (("image", "repository"), "payment-api:1.0"),
        (("image", "repository"), "registry:5000/app:1.0"),
        (("image", "repository"), "team/app@sha256:" + "a" * 64),
        (("image", "repository"), "Team/App"),
        (("image", "repository"), "team//app"),
        (("image", "repository"), "/team/app"),
        (("image", "repository"), "team/app/"),
        (("image", "repository"), "a___b"),
        (("image", "repository"), ""),
        # image.tag
        (("image", "tag"), "-rc"),
        (("image", "tag"), ".x"),
        (("image", "tag"), "a" * 129),
        (("image", "tag"), "v1:2"),
        (("image", "tag"), ""),
        # 2.6 port
        (("port",), 0),
        (("port",), 65536),
        (("port",), -1),
        # 2.7 replicas
        (("replicas", "min"), 0),
        (("replicas", "min"), -1),
        (("replicas", "min"), 2147483648),
        (("replicas", "max"), 0),
        (("replicas", "max"), 2147483648),
        # 2.8 cpuTarget
        (("replicas", "cpuTarget"), 9),
        (("replicas", "cpuTarget"), 96),
        # 2.9 quantity
        (("resources", "requests", "cpu"), "-1"),
        (("resources", "requests", "memory"), "1KB"),
        (("resources", "limits", "cpu"), "1 m"),
        (("resources", "limits", "memory"), ""),
        # 2.13 host
        (("ingress", "host"), "Pay.example.com"),
        (("ingress", "host"), "*.example.com"),
        (("ingress", "host"), "pay.example.com."),
        (("ingress", "host"), "192.168.0.1"),
        (("ingress", "host"), "pay.example.1com"),
        (("ingress", "host"), "-pay.example.com"),
        (("ingress", "host"), "pay..example.com"),
        (("ingress", "host"), "a" * 64 + ".com"),
        (("ingress", "host"), ("a" * 63 + ".") * 3 + "b" * 62),
        (("ingress", "host"), "[::1]"),
        (("ingress", "host"), "pay_api.example.com"),
        (("ingress", "host"), ""),
        # 2.14 path
        (("ingress", "path"), ""),
        (("ingress", "path"), "api"),
        (("ingress", "path"), "/a b"),
        (("ingress", "path"), "/a\n"),
        (("ingress", "path"), "/a\x1c"),
        (("ingress", "path"), "/a\ufeff"),
        (("probes", "path"), "healthz"),
        (("probes", "path"), ""),
        # ci.dockerfile
        (("ci", "dockerfile"), "/Dockerfile"),
        (("ci", "dockerfile"), "../Dockerfile"),
        (("ci", "dockerfile"), "a/../Dockerfile"),
        (("ci", "dockerfile"), "a/.."),
        (("ci", "dockerfile"), "a//Dockerfile"),
        (("ci", "dockerfile"), "a/"),
        (("ci", "dockerfile"), "Docker file"),
        (("ci", "dockerfile"), "Dockerfile;rm"),
        (("ci", "dockerfile"), ""),
        # ci.deployBranch
        (("ci", "deployBranch"), "-main"),
        (("ci", "deployBranch"), "/main"),
        (("ci", "deployBranch"), "a..b"),
        (("ci", "deployBranch"), ".."),
        (("ci", "deployBranch"), "main branch"),
        (("ci", "deployBranch"), "$CI"),
        (("ci", "deployBranch"), ""),
        # ci.test.command
        (("ci", "test", "command"), " "),
        (("ci", "test", "command"), " make test"),
        (("ci", "test", "command"), "make test "),
        (("ci", "test", "command"), "make\ntest"),
        (("ci", "test", "command"), "make\ttest"),
        (("ci", "test", "command"), "make test\n"),
        (("ci", "test", "command"), "make\x00test"),
        (("ci", "test", "command"), "make\x85test"),
        (("ci", "test", "command"), "make\u2028test"),
        (("ci", "test", "command"), "make test\u3000"),
    ],
)
def test_rejects_field_rule_violation(path: tuple[str, ...], value: Any) -> None:
    _assert_rejected_at(_with(path, value), path)


def test_rejects_env_key_pattern_per_key() -> None:
    # Requirement 2.10: one error per offending key, located at that key.
    data = _with(("env",), {"log_level": "x", "OK": "y", "1A": "z", "A-B": "w"})
    locs = _error_locs(data)
    assert sorted(locs) == sorted(
        [
            ("env", "log_level", "[key]"),
            ("env", "1A", "[key]"),
            ("env", "A-B", "[key]"),
        ]
    )


def test_rejects_51_env_entries() -> None:
    # Requirement 2.11.
    data = _with(("env",), {f"K_{i}": "v" for i in range(51)})
    _assert_rejected_at(data, ("env",))


def test_rejects_secret_elements_per_index() -> None:
    # Requirement 2.12: one error per offending element, at its index.
    data = _with(("secrets",), ["DB_URL", "db_url", "OK", "1X"])
    assert _error_locs(data) == [("secrets", 1), ("secrets", 3)]


@pytest.mark.parametrize(
    ("value", "loc"),
    [
        # Requirement 20.2: not a list.
        ({"DB_URL": "s3cr3t"}, ("secrets",)),
        ("DB_URL", ("secrets",)),
        # Requirement 20.3: element is not a string.
        ([{"DB_URL": "s3cr3t"}], ("secrets", 0)),
        ([1], ("secrets", 0)),
    ],
)
def test_secrets_holds_only_key_names(value: Any, loc: tuple[str | int, ...]) -> None:
    _assert_rejected_at(_with(("secrets",), value), loc)


# --- Unknown fields (2.15) and overrides (2.16) ------------------------------


@pytest.mark.parametrize(
    "path",
    [
        ("extra",),
        ("image", "digest"),
        ("replicas", "maximum"),
        ("resources", "requests", "storage"),
        ("resources", "other"),
        ("ingress", "className"),
        ("probes", "port"),
        ("ci", "image"),
        ("ci", "test", "image"),
        ("overrides", "other"),
    ],
)
def test_rejects_unknown_field(path: tuple[str, ...]) -> None:
    _assert_rejected_at(_with(path, "x"), path)


@pytest.mark.parametrize(
    ("path", "alias"),
    [
        (("replicas", "cpu_target"), "cpuTarget"),
        (("ci", "deploy_branch"), "deployBranch"),
    ],
)
def test_python_field_name_is_not_an_accepted_key(
    path: tuple[str, ...], alias: str
) -> None:
    data = _without((*path[:-1], alias))
    _assert_rejected_at(_with(path, 80, data), path)


def test_overrides_accept_any_nested_content() -> None:
    nested = {"a": {"b": {"c": [1, 2.5, None, True, {"d": "e"}]}}, "secrets": {"x": 1}}
    data = _with(("overrides",), {"helm": nested, "argocd": {"project": "x"}})
    spec = ServiceSpec.model_validate(data)
    assert spec.overrides.helm == nested


def test_overrides_reject_non_string_top_level_key() -> None:
    _assert_rejected_at(
        _with(("overrides", "helm"), {1: "x"}), ("overrides", "helm", 1, "[key]")
    )


# --- Required fields (2.19) --------------------------------------------------


@pytest.mark.parametrize(
    "path", [("version",), ("name",), ("port",), ("image", "repository"), ("image",)]
)
def test_rejects_missing_required_field(path: tuple[str, ...]) -> None:
    _assert_rejected_at(_without(path), path)


def test_missing_fields_reported_together() -> None:
    locs = _error_locs({"image": {}})
    assert sorted(locs, key=repr) == sorted(
        [("version",), ("name",), ("port",), ("image", "repository")], key=repr
    )


# --- Wrong types without coercion (2.20) and explicit null (K-15) ------------


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("version",), "1"),
        (("version",), 1.0),
        (("version",), True),
        (("name",), 1),
        (("description",), 1),
        (("image",), "registry.example.com/app"),
        (("image", "tag"), 1.0),
        (("port",), "8080"),
        (("port",), 8080.0),
        (("port",), True),
        (("replicas",), 2),
        (("replicas", "min"), "2"),
        (("replicas", "cpuTarget"), 80.5),
        (("resources", "limits", "cpu"), 1),
        (("resources", "limits"), "500m"),
        (("env",), ["LOG_LEVEL=info"]),
        (("env", "LOG_LEVEL"), 1),
        (("env", "LOG_LEVEL"), True),
        (("ingress", "enabled"), "true"),
        (("ingress", "enabled"), 1),
        (("ingress", "tls"), "yes"),
        (("ingress", "host"), 1),
        (("probes",), "/healthz"),
        (("ci", "test"), "make test"),
        (("ci", "deployBranch"), 1),
        (("overrides",), []),
        (("overrides", "helm"), []),
        (("overrides", "helm"), "x"),
        (("overrides", "argocd"), 1),
    ],
)
def test_rejects_wrong_type_without_coercion(path: tuple[str, ...], value: Any) -> None:
    _assert_rejected_at(_with(path, value), path)


@pytest.mark.parametrize(
    "path",
    [
        ("version",),
        ("name",),
        ("description",),
        ("image",),
        ("image", "tag"),
        ("port",),
        ("replicas",),
        ("replicas", "min"),
        ("replicas", "max"),
        ("replicas", "cpuTarget"),
        ("resources",),
        ("resources", "requests"),
        ("resources", "requests", "cpu"),
        ("resources", "limits", "memory"),
        ("env",),
        ("env", "LOG_LEVEL"),
        ("secrets",),
        ("secrets", 0),
        ("ingress",),
        ("ingress", "enabled"),
        ("ingress", "host"),
        ("ingress", "path"),
        ("probes", "path"),
        ("ci",),
        ("ci", "dockerfile"),
        ("ci", "test"),
        ("ci", "test", "command"),
        ("ci", "deployBranch"),
        ("overrides",),
        ("overrides", "helm"),
        ("overrides", "argocd"),
    ],
)
def test_rejects_explicit_null(path: tuple[str | int, ...]) -> None:
    _assert_rejected_at(_with(path, None), path)


# --- Patterns are portable to Python ``re`` (used by jsonschema) -------------

_PATTERN_SAMPLES = {
    "NAME_PATTERN": (["a", "payment-api"], ["A", "a-", "a\n"]),
    "IMAGE_REPOSITORY_PATTERN": (
        ["registry:5000/app", "localhost/a", "a.b/c"],
        ["a:1", "https://a/b", "a\n"],
    ),
    "IMAGE_TAG_PATTERN": (["latest", "1.0"], ["-x", "a\n"]),
    "ENV_KEY_PATTERN": (["A_1", "_"], ["a", "1A", "A\n"]),
    "HOST_PATTERN": (["pay.example.com"], ["1.2.3.4", "a.", "a\n"]),
    "HTTP_PATH_PATTERN": (["/", "/a/b"], ["", "/a b", "/\x1c", "/\ufeff"]),
    "CI_DOCKERFILE_PATTERN": (["Dockerfile", "a/b"], ["..", "/a", "a//b"]),
    "DEPLOY_BRANCH_PATTERN": (["main", "a.b/c"], ["a..b", "-a", "/a"]),
    "CI_TEST_COMMAND_PATTERN": (["", "make test"], [" ", "a\tb", "a ", "a\u2028"]),
}


@pytest.mark.parametrize("name", sorted(_PATTERN_SAMPLES))
def test_patterns_agree_with_python_re(name: str) -> None:
    pattern = re.compile(getattr(spec_module, name))
    accepted, rejected = _PATTERN_SAMPLES[name]
    for value in accepted:
        assert pattern.search(value), (name, value)
    for value in rejected:
        # ``re.search`` lets ``$`` match before a final "\n"; that direction
        # (schema looser than model) is allowed by Requirement 7.4 and 7.5.
        if value.endswith("\n"):
            continue
        assert not pattern.search(value), (name, value)


def test_env_key_pattern_exported_as_property_names() -> None:
    env = ServiceSpec.model_json_schema(by_alias=True)["properties"]["env"]
    assert env["propertyNames"] == {"pattern": spec_module.ENV_KEY_PATTERN}
    assert env["additionalProperties"] == {"type": "string"}
    assert env["maxProperties"] == 50
    assert "patternProperties" not in env
