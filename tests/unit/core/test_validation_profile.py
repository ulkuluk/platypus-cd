"""Unit tests for Validator_Spec stages 1 and 2 (Requirement 6, K-21, K-22)."""

from __future__ import annotations

import copy
from typing import Any

import pytest

from platypus_cd.core.issues import Issue, Level, format_path
from platypus_cd.core.messages import Rule, message
from platypus_cd.core.profile import GITOPS_FILE_PATH_PATTERN, Profile
from platypus_cd.core.spec_validation import (
    _map_error,
    run_profile_stages,
    select_environment,
    validate_profile,
)

CANARY = "CANARY-5f1e"

ENVIRONMENT: dict[str, Any] = {
    "name": "staging",
    "argocd_destination": "https://kubernetes.default.svc",
    "namespace_pattern": "{service}-{env}",
    "domain_suffix": "example.com",
    "ingress_class": "nginx",
    "secret_path_pattern": "apps/{service}/{env}",
}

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
    "environments": [ENVIRONMENT],
}


def _data() -> dict[str, Any]:
    return copy.deepcopy(EXAMPLE)


def _with(path: tuple[str | int, ...], value: Any) -> dict[str, Any]:
    data = _data()
    node: Any = data
    for part in path[:-1]:
        node = node[part]
    node[path[-1]] = value
    return data


def _without(path: tuple[str | int, ...]) -> dict[str, Any]:
    data = _data()
    node: Any = data
    for part in path[:-1]:
        node = node[part]
    del node[path[-1]]
    return data


def _with_environments(*names: str) -> dict[str, Any]:
    return _with(("environments",), [dict(ENVIRONMENT, name=name) for name in names])


def _only(issues: tuple[Issue, ...]) -> Issue:
    assert len(issues) == 1, issues
    (issue,) = issues
    assert issue.level is Level.ERROR
    return issue


# --- Stage 1 -----------------------------------------------------------------


def test_example_profile_has_no_issue():
    issues, profile = validate_profile(_data())
    assert issues == ()
    assert isinstance(profile, Profile)


def test_profile_without_optional_secret_fields_has_no_issue():
    data = _without(("secrets",))
    del data["environments"][0]["secret_path_pattern"]
    assert validate_profile(data)[0] == ()


def test_unknown_field_git_token():
    issues, profile = validate_profile(_with(("git", "token"), CANARY))
    issue = _only(issues)
    assert issue.path == "profile.git.token"
    assert issue.message == message(Rule.UNKNOWN_FIELD)
    assert profile is None


def test_missing_registry_host():
    issue = _only(validate_profile(_without(("registry", "host")))[0])
    assert issue.path == "profile.registry.host"
    assert issue.message == message(Rule.REQUIRED)


def test_invalid_secrets_kind():
    issue = _only(validate_profile(_with(("secrets", "kind"), CANARY))[0])
    assert issue.path == "profile.secrets.kind"
    assert issue.message == "must be one of: 'openbao', 'vault'"


@pytest.mark.parametrize("value", [None, 5, "Vault"])
def test_secrets_kind_of_other_type_or_case_is_enum_issue(value):
    issue = _only(validate_profile(_with(("secrets", "kind"), value))[0])
    assert issue.path == "profile.secrets.kind"
    assert issue.message == message(Rule.ENUM, allowed=("openbao", "vault"))


@pytest.mark.parametrize(
    "path",
    [
        ("environments", 0, "namespace_pattern"),
        ("environments", 0, "secret_path_pattern"),
        ("gitops", "values_path"),
        ("gitops", "app_path"),
    ],
)
def test_unknown_placeholder_gives_one_issue_per_field(path):
    value = "{team}-{env}.yaml" if path[0] == "gitops" else "{team}-{env}"
    issue = _only(validate_profile(_with(path, value))[0])
    assert issue.path == format_path("profile", path)
    assert issue.message == message(Rule.UNKNOWN_PLACEHOLDER)


def test_namespace_pattern_path():
    data = _with(("environments", 0, "namespace_pattern"), "{team}")
    issue = _only(validate_profile(data)[0])
    assert issue.path == "profile.environments[0].namespace_pattern"


def test_pattern_and_placeholder_violation_gives_one_issue():
    # Fails the model pattern (not ".yaml") and has an unknown placeholder.
    data = _with(("gitops", "values_path"), "values/{team}.yml")
    issue = _only(validate_profile(data)[0])
    assert issue.path == "profile.gitops.values_path"
    assert issue.message == message(Rule.PATTERN, pattern=GITOPS_FILE_PATH_PATTERN)


def test_empty_namespace_pattern_is_length_issue_only():
    data = _with(("environments", 0, "namespace_pattern"), "")
    issue = _only(validate_profile(data)[0])
    assert issue.message == message(Rule.LENGTH, minimum=1)


def test_type_mismatch_is_not_coerced():
    issue = _only(validate_profile(_with(("enforce_domain_suffix",), "false"))[0])
    assert issue.path == "profile.enforce_domain_suffix"
    assert issue.message == message(Rule.TYPE, expected_type="boolean")


@pytest.mark.parametrize(
    ("path", "value", "expected_type"),
    [
        (("git",), "https://git.example.com", "object"),
        (("environments",), {}, "array"),
        (("argocd", "project"), 7, "string"),
        (("environments", 0), "staging", "object"),
    ],
)
def test_type_issue_names_json_type(path, value, expected_type):
    issue = _only(validate_profile(_with(path, value))[0])
    assert issue.message == message(Rule.TYPE, expected_type=expected_type)


def test_root_that_is_not_a_mapping():
    issue = _only(validate_profile([CANARY])[0])  # type: ignore[arg-type]
    assert issue.path == "profile"
    assert issue.message == message(Rule.TYPE, expected_type="object")


def test_empty_environments_is_entry_count_issue():
    issue = _only(validate_profile(_with(("environments",), []))[0])
    assert issue.path == "profile.environments"
    assert issue.message == message(Rule.ENTRY_COUNT, minimum=1)


def test_environment_name_too_long_names_both_bounds():
    data = _with(("environments", 0, "name"), "a" * 23)
    issue = _only(validate_profile(data)[0])
    assert issue.path == "profile.environments[0].name"
    assert issue.message == "length must be from 1 to 22 characters"


def test_environment_name_pattern():
    issue = _only(validate_profile(_with(("environments", 0, "name"), "Prod"))[0])
    assert issue.path == "profile.environments[0].name"
    assert "DNS-1123" in issue.message


def test_duplicate_environment_names_give_one_issue():
    data = _with_environments("staging", "prod", "staging", "staging")
    issue = _only(validate_profile(data)[0])
    assert issue.path == "profile.environments"
    assert issue.message == message(Rule.DUPLICATE_ENVIRONMENT)


def test_environment_names_are_compared_exactly():
    # "Prod" fails the name pattern; it is not a duplicate of "prod".
    data = _with_environments("prod", "Prod")
    issue = _only(validate_profile(data)[0])
    assert issue.path == "profile.environments[1].name"


def test_non_string_key_points_at_mapping():
    data = _data()
    data["git"][5] = CANARY
    data["git"][True] = CANARY
    issue = _only(validate_profile(data)[0])
    assert issue.path == "profile.git"
    assert issue.message == message(Rule.NON_STRING_KEY)


def test_independent_violations_are_reported_together():
    data = _without(("registry", "host"))
    data["git"]["token"] = CANARY
    data["secrets"]["kind"] = CANARY
    data["environments"] = [
        dict(ENVIRONMENT, namespace_pattern="{team}"),
        dict(ENVIRONMENT, name="prod", secret_path_pattern="{x}"),
    ]
    issues, profile = validate_profile(data)
    assert profile is None
    assert [i.path for i in issues] == [
        "profile.environments[0].namespace_pattern",
        "profile.environments[1].secret_path_pattern",
        "profile.git.token",
        "profile.registry.host",
        "profile.secrets.kind",
    ]


def test_placeholder_check_runs_when_model_fails_elsewhere():
    data = _without(("argocd",))
    data["gitops"]["app_path"] = "argocd/{team}.yaml"
    paths = [i.path for i in validate_profile(data)[0]]
    assert paths == ["profile.argocd", "profile.gitops.app_path"]


def test_messages_never_contain_input_values():
    data = _with(("git", "host_url"), CANARY)
    data["registry"]["host"] = CANARY
    data["argocd"]["project"] = 1
    data["secrets"]["kind"] = CANARY
    data["environments"][0]["namespace_pattern"] = "{" + CANARY + "}"
    data["environments"][0]["domain_suffix"] = CANARY
    issues = validate_profile(data)[0]
    assert len(issues) == 6
    assert all(CANARY not in i.message for i in issues)


def test_unmapped_pydantic_error_type_uses_fallback():
    loc, rule, text = _map_error(
        {"type": "custom_error", "loc": ("git", "host_url"), "msg": CANARY}
    )
    assert loc == ("git", "host_url")
    assert rule is Rule.INVALID_VALUE
    assert text == message(Rule.INVALID_VALUE)


def test_validation_is_deterministic():
    data = _without(("registry", "host"))
    data["git"]["token"] = CANARY
    assert validate_profile(data) == validate_profile(copy.deepcopy(data))


# --- Stage 2 -----------------------------------------------------------------


def test_select_existing_environment():
    data = _with_environments("staging", "production")
    issues, profile, selected = run_profile_stages(data, "production")
    assert issues == ()
    assert profile is not None
    assert selected is not None
    assert selected.index == 1
    assert selected.env.name == "production"


def test_missing_environment_gives_one_issue_with_all_names():
    data = _with_environments("staging", "production", "dev")
    issues, profile, selected = run_profile_stages(data, "prod")
    issue = _only(issues)
    assert issue.path == "profile.environments"
    assert issue.message == (
        "environment 'prod' is not defined in profile.environments; "
        "available: 'staging', 'production', 'dev'"
    )
    assert profile is None
    assert selected is None


def test_environment_match_is_exact():
    _profile = validate_profile(_data())[1]
    assert _profile is not None
    issue = _only(select_environment(_profile, "Staging")[0])
    assert "'Staging'" in issue.message
    assert "'staging'" in issue.message


def test_empty_requested_environment_is_quoted():
    _profile = validate_profile(_data())[1]
    assert _profile is not None
    issue = _only(select_environment(_profile, "")[0])
    assert issue.message.startswith("environment '' is not defined")


def test_select_environment_rejects_non_string():
    _profile = validate_profile(_data())[1]
    assert _profile is not None
    with pytest.raises(TypeError):
        select_environment(_profile, 1)  # type: ignore[arg-type]


def test_stage_two_skipped_when_stage_one_fails():
    data = _with(("git", "token"), CANARY)
    issues, profile, selected = run_profile_stages(data, "missing")
    assert [i.path for i in issues] == ["profile.git.token"]
    assert profile is None
    assert selected is None
