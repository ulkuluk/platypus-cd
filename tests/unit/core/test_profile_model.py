"""Unit tests for the Profile model (Requirement 6, K-21, K-22, K-31)."""

from __future__ import annotations

import copy
import dataclasses
import itertools
import re
from typing import Annotated, Any

import pytest
from pydantic import Field, TypeAdapter, ValidationError

from platypus_cd.core import profile as profile_module
from platypus_cd.core.profile import Environment, Profile, SelectedEnvironment

# Example profile from docs/Perencanaan.md section 4.9.
EXAMPLE: dict[str, Any] = {
    "git": {"host_url": "https://git.example.com"},
    "registry": {"host": "registry.example.com"},
    "gitops": {
        "repo": "group/infra",
        "branch": "main",
        "chart_path": "charts/generic-service",
        "values_path": "helm-values/{service}/{env}.yaml",
        "app_path": "argocd/{service}-{env}.yaml",
    },
    "argocd": {"namespace": "argocd", "project": "default"},
    "secrets": {
        "kind": "openbao",
        "addr": "https://openbao.example.com",
        "mount": "secret",
    },
    "defaults": {
        "resources": {
            "requests": {"cpu": "100m", "memory": "128Mi"},
            "limits": {"cpu": "500m", "memory": "512Mi"},
        }
    },
    "enforce_domain_suffix": False,
    "environments": [
        {
            "name": "staging",
            "argocd_destination": "https://kubernetes.default.svc",
            "namespace_pattern": "{service}-{env}",
            "domain_suffix": "example.com",
            "ingress_class": "nginx",
            "secret_path_pattern": "apps/{service}/{env}",
        }
    ],
}


def _with(path: tuple[str | int, ...], value: Any) -> dict[str, Any]:
    data = copy.deepcopy(EXAMPLE)
    node: Any = data
    for part in path[:-1]:
        node = node[part]
    node[path[-1]] = value
    return data


def _without(path: tuple[str | int, ...]) -> dict[str, Any]:
    data = copy.deepcopy(EXAMPLE)
    node: Any = data
    for part in path[:-1]:
        node = node[part]
    del node[path[-1]]
    return data


def _error_locs(data: dict[str, Any]) -> list[tuple[str | int, ...]]:
    with pytest.raises(ValidationError) as exc_info:
        Profile.model_validate(data)
    return [tuple(e["loc"]) for e in exc_info.value.errors()]


# --- Accepted input ----------------------------------------------------------


def test_accepts_example_profile_from_4_9() -> None:
    profile = Profile.model_validate(EXAMPLE)
    assert profile.git.host_url == "https://git.example.com"
    assert profile.secrets.kind == "openbao"
    assert profile.enforce_domain_suffix is False
    assert profile.defaults.resources.limits.memory == "512Mi"
    env = profile.environments[0]
    assert env.name == "staging"
    assert env.secret_path_pattern == "apps/{service}/{env}"


def test_secrets_fields_and_secret_path_pattern_are_optional() -> None:
    data = _with(("secrets",), {})
    del data["environments"][0]["secret_path_pattern"]
    profile = Profile.model_validate(data)
    assert profile.secrets.kind is None
    assert profile.secrets.addr is None
    assert profile.secrets.mount is None
    assert profile.environments[0].secret_path_pattern is None
    assert Profile.model_validate(_without(("secrets",))).secrets.kind is None


@pytest.mark.parametrize("kind", ["openbao", "vault"])
def test_accepts_known_secrets_kind(kind: str) -> None:
    assert Profile.model_validate(_with(("secrets", "kind"), kind)).secrets.kind == kind


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("git", "host_url"), "http://gitlab:8080"),
        (("git", "host_url"), "https://10.0.0.1"),
        (("registry", "host"), "registry:5000"),
        (("registry", "host"), "localhost"),
        (("registry", "host"), "ghcr.io"),
        (("gitops", "repo"), "group/sub/infra.v2"),
        (("gitops", "repo"), "group/infra.github"),
        (("gitops", "repo"), "group/..x"),
        (("gitops", "branch"), "release/v1.0"),
        (("gitops", "chart_path"), "generic-service"),
        (("gitops", "chart_path"), ".charts/x"),
        (("gitops", "values_path"), "{env}.yaml"),
        (("gitops", "app_path"), "apps/{service}/{env}/app.yaml"),
        (("environments", 0, "name"), "a" * 22),
        (("environments", 0, "name"), "p"),
    ],
)
def test_accepts_valid_field_values(path: tuple[str | int, ...], value: Any) -> None:
    Profile.model_validate(_with(path, value))


def test_selected_environment_holds_index_and_env() -> None:
    env = Environment.model_validate(EXAMPLE["environments"][0])
    selected = SelectedEnvironment(index=0, env=env)
    assert (selected.index, selected.env.name) == (0, "staging")
    with pytest.raises(dataclasses.FrozenInstanceError):
        selected.index = 1  # type: ignore[misc]


# --- Rejected input ----------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    [
        ("git", "token"),
        ("registry", "password"),
        ("gitops", "token"),
        ("argocd", "server"),
        ("secrets", "token"),
        ("defaults", "replicas"),
        ("defaults", "resources", "requests", "gpu"),
        ("environments", 0, "kubeconfig"),
        ("extra",),
    ],
)
def test_rejects_unknown_field(path: tuple[str | int, ...]) -> None:
    assert _error_locs(_with(path, "x")) == [path]


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("enforce_domain_suffix",), "false"),
        (("enforce_domain_suffix",), 0),
        (("git", "host_url"), 1),
        (("environments",), {"name": "staging"}),
        (("environments", 0, "name"), 1),
        (("defaults", "resources", "requests", "cpu"), 1),
        (("secrets",), []),
        (("secrets", "addr"), 1),
        (("git",), "https://git.example.com"),
    ],
)
def test_rejects_wrong_type_without_coercion(
    path: tuple[str | int, ...], value: Any
) -> None:
    assert _error_locs(_with(path, value)) == [path]


@pytest.mark.parametrize("kind", ["aws", "Vault", "", "OpenBao"])
def test_rejects_other_secrets_kind(kind: str) -> None:
    assert _error_locs(_with(("secrets", "kind"), kind)) == [("secrets", "kind")]


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("git", "host_url"), "https://git.example.com/"),
        (("git", "host_url"), "https://git.example.com/gitlab"),
        (("git", "host_url"), "git.example.com"),
        (("git", "host_url"), "ftp://git.example.com"),
        (("registry", "host"), "https://registry.example.com"),
        (("registry", "host"), "registry.example.com/team"),
        (("registry", "host"), "registry"),
        (("gitops", "repo"), "infra"),
        (("gitops", "repo"), "group/infra.git"),
        (("gitops", "repo"), "group/infra.git.git"),
        (("gitops", "repo"), "group//infra"),
        (("gitops", "repo"), "/group/infra"),
        (("gitops", "repo"), "group/infra/"),
        (("gitops", "repo"), "group/../infra"),
        (("gitops", "repo"), "group/."),
        (("gitops", "branch"), "-main"),
        (("gitops", "branch"), "a..b"),
        (("gitops", "chart_path"), "charts//generic-service"),
        (("gitops", "chart_path"), "charts/./generic-service"),
        (("gitops", "chart_path"), "charts/../generic-service"),
        (("gitops", "chart_path"), "/charts/generic-service"),
        (("gitops", "chart_path"), "charts/generic-service/"),
        (("gitops", "chart_path"), "."),
        (("gitops", "values_path"), "helm-values//{service}/{env}.yaml"),
        (("gitops", "values_path"), "./helm-values/{env}.yaml"),
        (("gitops", "values_path"), "../helm-values/{env}.yaml"),
        (("gitops", "values_path"), "/helm-values/{env}.yaml"),
        (("gitops", "values_path"), "helm-values/{env}.yml"),
        (("gitops", "app_path"), "argocd/../{service}.yaml"),
        (("gitops", "app_path"), "argocd/.//{service}.yaml"),
        (("environments", 0, "name"), "a" * 23),
        (("environments", 0, "name"), "Staging"),
        (("environments", 0, "name"), "stag_ing"),
        (("environments", 0, "domain_suffix"), "example.com."),
        (("environments", 0, "domain_suffix"), "*.example.com"),
        (("defaults", "resources", "limits", "memory"), "-512Mi"),
        (("defaults", "resources", "limits", "cpu"), "500x"),
    ],
)
def test_rejects_field_rule_violation(path: tuple[str | int, ...], value: Any) -> None:
    assert _error_locs(_with(path, value)) == [path]


@pytest.mark.parametrize(
    "path",
    [
        ("git", "host_url"),
        ("registry", "host"),
        ("gitops", "repo"),
        ("gitops", "branch"),
        ("gitops", "chart_path"),
        ("gitops", "values_path"),
        ("gitops", "app_path"),
        ("argocd", "namespace"),
        ("argocd", "project"),
        ("environments", 0, "name"),
        ("environments", 0, "argocd_destination"),
        ("environments", 0, "namespace_pattern"),
        ("environments", 0, "domain_suffix"),
        ("environments", 0, "ingress_class"),
        ("environments", 0, "secret_path_pattern"),
        ("defaults", "resources", "requests", "cpu"),
    ],
)
def test_rejects_empty_string(path: tuple[str | int, ...]) -> None:
    assert _error_locs(_with(path, "")) == [path]


@pytest.mark.parametrize(
    "path",
    [
        ("git",),
        ("git", "host_url"),
        ("registry", "host"),
        ("gitops", "repo"),
        ("gitops", "app_path"),
        ("argocd", "project"),
        ("defaults", "resources", "limits"),
        ("defaults", "resources", "requests", "memory"),
        ("enforce_domain_suffix",),
        ("environments",),
        ("environments", 0, "name"),
        ("environments", 0, "argocd_destination"),
        ("environments", 0, "namespace_pattern"),
        ("environments", 0, "domain_suffix"),
        ("environments", 0, "ingress_class"),
    ],
)
def test_rejects_missing_required_field(path: tuple[str | int, ...]) -> None:
    assert _error_locs(_without(path)) == [path]


def test_rejects_empty_environments() -> None:
    assert _error_locs(_with(("environments",), [])) == [("environments",)]


@pytest.mark.parametrize(
    "path",
    [
        ("secrets", "kind"),
        ("secrets", "addr"),
        ("secrets", "mount"),
        ("secrets",),
        ("environments", 0, "secret_path_pattern"),
        ("enforce_domain_suffix",),
    ],
)
def test_rejects_explicit_null(path: tuple[str | int, ...]) -> None:
    assert _error_locs(_with(path, None)) == [path]


def test_reports_every_violation_with_its_index() -> None:
    data = _with(("git", "token"), "x")
    second = copy.deepcopy(data["environments"][0])
    second["name"] = ""
    data["environments"].append(second)
    data["enforce_domain_suffix"] = "false"
    assert sorted(map(str, _error_locs(data))) == sorted(
        map(
            str,
            [("git", "token"), ("enforce_domain_suffix",), ("environments", 1, "name")],
        )
    )


# --- Path and repo patterns match their reference definition -----------------


def _segments_ok(value: str, chars: str, min_segments: int) -> bool:
    segments = value.split("/")
    return len(segments) >= min_segments and all(
        s not in ("", ".", "..") and set(s) <= set(chars) for s in segments
    )


_REPO_CHARS = "ait.g/"
_FILE_CHARS = "a.{}/"


def _strings(alphabet: str, max_length: int):
    for length in range(max_length + 1):
        for chars in itertools.product(alphabet, repeat=length):
            yield "".join(chars)


def _check_pattern(pattern: str, candidates, reference) -> None:
    # Python ``re`` (used by jsonschema) and the Rust engine in pydantic-core
    # must both agree with the reference definition.
    compiled = re.compile(pattern)
    pydantic_adapter = TypeAdapter(Annotated[str, Field(pattern=pattern)])
    for value in candidates:
        expected = reference(value)
        assert bool(compiled.fullmatch(value)) is expected, (pattern, value)
        try:
            pydantic_adapter.validate_python(value)
            accepted = True
        except ValidationError:
            accepted = False
        assert accepted is expected, (pattern, value)


def test_gitops_repo_pattern_matches_reference() -> None:
    _check_pattern(
        profile_module.GITOPS_REPO_PATTERN,
        _strings(_REPO_CHARS, 6),
        lambda v: _segments_ok(v, "ait.g", 2) and not v.endswith(".git"),
    )


def test_chart_path_pattern_matches_reference() -> None:
    _check_pattern(
        profile_module.CHART_PATH_PATTERN,
        _strings("a./", 7),
        lambda v: _segments_ok(v, "a.", 1),
    )


def test_gitops_file_path_pattern_matches_reference() -> None:
    _check_pattern(
        profile_module.GITOPS_FILE_PATH_PATTERN,
        (s + ".yaml" for s in _strings(_FILE_CHARS, 5)),
        lambda v: _segments_ok(v, "a.{}yml", 1),
    )


_PATTERN_SAMPLES = {
    "GIT_HOST_URL_PATTERN": (
        ["https://git.example.com", "http://localhost:8080"],
        ["https://", "https://a/", "https://a b", "https://-a"],
    ),
    "REGISTRY_HOST_PATTERN": (
        ["registry.example.com:5000", "localhost:5000", "reg:5000"],
        ["reg", "a/b", ".a", "a.", "localhost/x"],
    ),
}


@pytest.mark.parametrize("name", sorted(_PATTERN_SAMPLES))
def test_host_patterns_agree_with_python_re(name: str) -> None:
    pattern = re.compile(getattr(profile_module, name))
    accepted, rejected = _PATTERN_SAMPLES[name]
    for value in accepted:
        assert pattern.search(value), (name, value)
    for value in rejected:
        assert not pattern.search(value), (name, value)
