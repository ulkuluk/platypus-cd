"""Unit tests for Validator_Spec stage 5 (cross-field rules, Requirement 3)."""

from __future__ import annotations

import copy
from typing import Any

import pytest

from platypus_cd.core.issues import Issue, Level
from platypus_cd.core.messages import Rule, message
from platypus_cd.core.spec import ServiceSpec
from platypus_cd.core.spec_validation import (
    run_profile_stages,
    validate_cross_field,
    validate_spec_structure,
    with_replicas_default,
)

CANARY = "CANARYX"

SPEC: dict[str, Any] = {
    "version": 1,
    "name": "payment-api",
    "image": {"repository": "team/payment-api", "tag": "1.4.2"},
    "port": 8080,
}

ENVIRONMENT: dict[str, Any] = {
    "name": "staging",
    "argocd_destination": "https://kubernetes.default.svc",
    "namespace_pattern": "{service}-{env}",
    "domain_suffix": "example.com",
    "ingress_class": "nginx",
    "secret_path_pattern": "apps/{service}/{env}",
}

PROFILE: dict[str, Any] = {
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
    "secrets": {"kind": "openbao"},
    "defaults": {
        "resources": {
            "requests": {"cpu": "100m", "memory": "128Mi"},
            "limits": {"cpu": "500m", "memory": "512Mi"},
        }
    },
    "enforce_domain_suffix": False,
    "environments": [ENVIRONMENT],
}


def _spec(**fields: Any) -> dict[str, Any]:
    data = copy.deepcopy(SPEC)
    data.update(copy.deepcopy(fields))
    return data


def _profile(**fields: Any) -> dict[str, Any]:
    data = copy.deepcopy(PROFILE)
    data.update(copy.deepcopy(fields))
    return data


def _check(
    spec: dict[str, Any],
    profile: dict[str, Any] | None = None,
    environment: str = "staging",
) -> tuple[Issue, ...]:
    structure, _spec_obj = validate_spec_structure(spec)
    _issues, prof, selected = run_profile_stages(
        PROFILE if profile is None else profile, environment
    )
    return validate_cross_field(spec, structure, prof, selected)


def _paths(issues: tuple[Issue, ...]) -> list[str]:
    return [i.path for i in issues]


def _resources(requests: dict[str, str], limits: dict[str, str]) -> dict[str, Any]:
    return {"requests": requests, "limits": limits}


def test_valid_spec_has_no_issue() -> None:
    assert _check(_spec()) == ()


def test_non_mapping_spec_has_no_issue() -> None:
    assert validate_cross_field(["x"], ()) == ()


# --- replicas (Requirement 3.1, 3.13, 2.18) ----------------------------------


def test_max_below_min_is_rejected() -> None:
    issues = _check(_spec(replicas={"min": 3, "max": 2}))
    assert issues == (
        Issue(Level.ERROR, "spec.replicas.max", message(Rule.REPLICAS_MAX_BELOW_MIN)),
    )


@pytest.mark.parametrize(
    "replicas", [{"min": 3}, {"min": 2, "max": 2}, {"max": 1}, {"min": 1, "max": 5}]
)
def test_max_at_or_above_min_is_accepted(replicas: dict[str, int]) -> None:
    assert _check(_spec(replicas=replicas)) == ()


def test_max_below_failed_min_is_skipped() -> None:
    data = _spec(replicas={"min": 0, "max": 1})
    structure, _ = validate_spec_structure(data)
    assert _paths(structure) == ["spec.replicas.min"]
    assert _check(data) == ()


@pytest.mark.parametrize(("replicas", "expected"), [({"min": 3}, 3), ({}, 1)])
def test_dynamic_max_equals_min(replicas: dict[str, int], expected: int) -> None:
    _issues, spec = validate_spec_structure(_spec(replicas=replicas))
    assert spec is not None and spec.replicas.max is None
    filled = with_replicas_default(spec)
    assert filled.replicas.min == expected
    assert filled.replicas.max == expected
    assert spec.replicas.max is None


def test_explicit_max_is_kept() -> None:
    _issues, spec = validate_spec_structure(_spec(replicas={"min": 1, "max": 4}))
    assert spec is not None
    assert with_replicas_default(spec) is spec


# --- resources (Requirement 3.2, 3.3, 3.4, K-17) -----------------------------


@pytest.mark.parametrize("field", ["cpu", "memory"])
def test_limit_below_request_from_spec(field: str) -> None:
    values = {"cpu": ("2", "1"), "memory": ("1Gi", "512Mi")}[field]
    spec = _spec(
        resources=_resources({field: values[0]}, {field: values[1]}),
    )
    issues = _check(spec)
    assert issues == (
        Issue(
            Level.ERROR,
            f"spec.resources.limits.{field}",
            message(
                Rule.LIMIT_BELOW_REQUEST,
                limit_from_profile=False,
                request_from_profile=False,
            ),
        ),
    )
    assert "profile" not in issues[0].message


@pytest.mark.parametrize(
    ("req", "limit"),
    [("500m", "0.5"), ("0.5", "500m"), ("1024", "1Ki"), ("1Gi", "1024Mi")],
)
def test_equal_magnitudes_are_accepted(req: str, limit: str) -> None:
    spec = _spec(resources=_resources({"cpu": req}, {"cpu": limit}))
    assert _check(spec) == ()


def test_comparison_is_by_magnitude_not_text() -> None:
    # "900m" sorts after "1" as text but is smaller.
    spec = _spec(resources=_resources({"cpu": "1"}, {"cpu": "900m"}))
    assert _paths(_check(spec)) == ["spec.resources.limits.cpu"]
    spec = _spec(resources=_resources({"cpu": "900m"}, {"cpu": "1"}))
    assert _check(spec) == ()


def test_limit_from_profile_is_named_in_message() -> None:
    # Profile limit cpu is 500m.
    spec = _spec(resources={"requests": {"cpu": "1"}})
    (issue,) = _check(spec)
    assert issue.path == "spec.resources.limits.cpu"
    assert issue.message == message(
        Rule.LIMIT_BELOW_REQUEST, limit_from_profile=True, request_from_profile=False
    )
    assert "the limit comes from profile.defaults.resources" in issue.message


def test_request_from_profile_is_named_in_message() -> None:
    # Profile request memory is 128Mi.
    spec = _spec(resources={"limits": {"memory": "64Mi"}})
    (issue,) = _check(spec)
    assert issue.path == "spec.resources.limits.memory"
    assert "the request comes from profile.defaults.resources" in issue.message


def test_both_from_profile_are_named_in_message() -> None:
    profile = _profile(
        defaults={
            "resources": {
                "requests": {"cpu": "1", "memory": "128Mi"},
                "limits": {"cpu": "500m", "memory": "512Mi"},
            }
        }
    )
    (issue,) = _check(_spec(), profile)
    assert issue.path == "spec.resources.limits.cpu"
    assert "the limit and the request come from" in issue.message


def test_failed_quantity_is_skipped() -> None:
    spec = _spec(resources=_resources({"cpu": "2"}, {"cpu": "-1"}))
    structure, _ = validate_spec_structure(spec)
    assert _paths(structure) == ["spec.resources.limits.cpu"]
    assert _check(spec) == ()


def test_spec_values_compared_without_profile() -> None:
    spec = _spec(resources=_resources({"cpu": "2"}, {"cpu": "1"}))
    broken = _profile(enforce_domain_suffix="false")
    assert _paths(_check(spec, broken)) == ["spec.resources.limits.cpu"]


def test_profile_defaults_skipped_when_profile_fails() -> None:
    spec = _spec(resources={"requests": {"cpu": "1"}})
    assert _check(spec, _profile(enforce_domain_suffix="false")) == ()
    assert _check(spec, environment="missing") == ()


@pytest.mark.parametrize(
    "resources",
    [
        _resources({"cpu": "1"}, {"cpu": "1e99999999999999999999"}),
        _resources({"cpu": "1e99999999999999999999"}, {"cpu": "1"}),
        _resources({"cpu": "1"}, {"cpu": "1e-99999999999999999999"}),
    ],
)
def test_out_of_range_exponent_does_not_crash(resources: dict[str, Any]) -> None:
    spec = _spec(resources=resources)
    structure, _ = validate_spec_structure(spec)
    assert structure == ()
    assert _check(spec) == ()


# --- secrets (Requirement 3.5, 3.6, K-14, K-18) ------------------------------


def test_name_three_times_gives_one_issue() -> None:
    spec = _spec(secrets=[CANARY, "DB_PASSWORD", CANARY, CANARY])
    assert _check(spec) == (
        Issue(Level.ERROR, "spec.secrets", message(Rule.DUPLICATE_SECRET)),
    )


def test_unique_secrets_are_accepted() -> None:
    assert _check(_spec(secrets=["A", "B"], env={"C": "x"})) == ()


def test_secret_colliding_with_env_is_rejected_at_index() -> None:
    spec = _spec(secrets=["DB_PASSWORD", CANARY], env={CANARY: "x", "LOG": "y"})
    issues = _check(spec)
    assert issues == (
        Issue(Level.ERROR, "spec.secrets[1]", message(Rule.SECRET_COLLIDES_ENV)),
    )
    assert CANARY not in issues[0].message


def test_duplicate_and_collision_are_reported_together() -> None:
    spec = _spec(secrets=["A", CANARY, CANARY], env={CANARY: "x"})
    assert _paths(_check(spec)) == [
        "spec.secrets",
        "spec.secrets[1]",
        "spec.secrets[2]",
    ]


def test_failed_secret_elements_are_skipped() -> None:
    spec = _spec(secrets=["bad", "bad"], env={"X": "y"})
    structure, _ = validate_spec_structure(spec)
    assert _paths(structure) == ["spec.secrets[0]", "spec.secrets[1]"]
    assert _check(spec) == ()


def test_collision_skipped_when_env_failed() -> None:
    spec = _spec(secrets=["A"], env={"A": 1})
    structure, _ = validate_spec_structure(spec)
    assert _paths(structure) == ["spec.env.A"]
    assert _check(spec) == ()


# --- ingress (Requirement 3.7, 3.8, 3.9, K-19) -------------------------------


def test_enabled_without_host_is_rejected() -> None:
    assert _check(_spec(ingress={"enabled": True})) == (
        Issue(Level.ERROR, "spec.ingress.host", message(Rule.INGRESS_HOST_REQUIRED)),
    )


def test_enabled_with_empty_host_reports_only_stage_3() -> None:
    spec = _spec(ingress={"enabled": True, "host": ""})
    structure, _ = validate_spec_structure(spec)
    assert _paths(structure) == ["spec.ingress.host"]
    assert _check(spec) == ()


@pytest.mark.parametrize("ingress", [{}, {"enabled": False}, {"enabled": "yes"}])
def test_disabled_without_host_is_accepted(ingress: dict[str, Any]) -> None:
    assert _check(_spec(ingress=ingress)) == ()


ENFORCED = _profile(enforce_domain_suffix=True)


@pytest.mark.parametrize("host", ["pay.example.com", "example.com", "a.b.example.com"])
def test_host_with_suffix_is_accepted(host: str) -> None:
    assert _check(_spec(ingress={"enabled": True, "host": host}), ENFORCED) == ()


@pytest.mark.parametrize("host", ["badexample.com", "example.org", "pay.example.co"])
def test_host_without_suffix_is_rejected(host: str) -> None:
    issues = _check(_spec(ingress={"enabled": True, "host": host}), ENFORCED)
    assert issues == (
        Issue(Level.ERROR, "spec.ingress.host", message(Rule.DOMAIN_SUFFIX)),
    )
    assert host not in issues[0].message


def test_suffix_enforced_while_ingress_disabled() -> None:
    # K-19: the rule applies whenever the host is set.
    issues = _check(
        _spec(ingress={"enabled": False, "host": "badexample.com"}), ENFORCED
    )
    assert _paths(issues) == ["spec.ingress.host"]


def test_suffix_not_enforced_when_profile_says_false() -> None:
    spec = _spec(ingress={"enabled": True, "host": "badexample.com"})
    assert _check(spec) == ()


def test_suffix_skipped_when_profile_stages_fail() -> None:
    spec = _spec(ingress={"enabled": True, "host": "badexample.com"})
    assert _check(spec, ENFORCED, environment="missing") == ()


def test_suffix_uses_selected_environment() -> None:
    prod = {**ENVIRONMENT, "name": "production", "domain_suffix": "prod.example.net"}
    profile = _profile(enforce_domain_suffix=True, environments=[ENVIRONMENT, prod])
    spec = _spec(ingress={"enabled": True, "host": "pay.example.com"})
    assert _check(spec, profile, "staging") == ()
    assert _paths(_check(spec, profile, "production")) == ["spec.ingress.host"]


# --- overrides (Requirement 3.10, 3.11, 3.12, K-19) --------------------------


def test_forbidden_override_keys_are_rejected() -> None:
    spec = _spec(
        overrides={
            "helm": {"secrets": {"x": 1}, "replicaCount": 2},
            "argocd": {"project": "p", "destination": {"server": "s"}, "x": 1},
        }
    )
    issues = _check(spec)
    assert _paths(issues) == [
        "spec.overrides.argocd.destination",
        "spec.overrides.argocd.project",
        "spec.overrides.helm.secrets",
    ]
    assert issues[0].message == message(Rule.FORBIDDEN_OVERRIDE_KEY, section="argocd")
    assert issues[2].message == message(Rule.FORBIDDEN_OVERRIDE_KEY, section="helm")


def test_nested_or_other_section_keys_are_accepted() -> None:
    spec = _spec(
        overrides={
            "helm": {"a": {"secrets": 1}, "project": "p", "destination": None},
            "argocd": {"syncPolicy": {"project": 1, "destination": 2}, "secrets": []},
        }
    )
    assert _check(spec) == ()


def test_override_rule_skipped_when_section_failed() -> None:
    spec = _spec(overrides={"helm": {5: "x", "secrets": 1}})
    structure, _ = validate_spec_structure(spec)
    assert _paths(structure) == ["spec.overrides.helm"]
    assert _check(spec) == ()


# --- namespace_pattern (K-21) ------------------------------------------------


def _namespace_profile(pattern: str, index: int = 0) -> dict[str, Any]:
    other = {**ENVIRONMENT, "name": "dev"}
    target = {**ENVIRONMENT, "namespace_pattern": pattern}
    environments = [other, target] if index else [target]
    return _profile(environments=environments)


@pytest.mark.parametrize("pattern", ["{service}-{env}", "{service}", "team-{env}"])
def test_valid_namespace_is_accepted(pattern: str) -> None:
    assert _check(_spec(), _namespace_profile(pattern)) == ()


@pytest.mark.parametrize(
    "pattern",
    ["ns_{service}", "{service}-{env}-", "Team-{env}", "{service}-{env}-" + "x" * 44],
)
def test_invalid_namespace_is_rejected(pattern: str) -> None:
    issues = _check(_spec(), _namespace_profile(pattern, index=1))
    assert issues == (
        Issue(
            Level.ERROR,
            "profile.environments[1].namespace_pattern",
            message(Rule.NAMESPACE_NOT_DNS_LABEL, maximum=63),
        ),
    )


def test_namespace_of_63_characters_is_accepted() -> None:
    spec = _spec(name="a" * 40)
    profile = _profile(environments=[{**ENVIRONMENT, "name": "b" * 22}])
    assert _check(spec, profile, "b" * 22) == ()


def test_namespace_skipped_when_name_failed() -> None:
    spec = _spec(name="Bad_Name")
    assert _check(spec, _namespace_profile("ns_{service}")) == ()


# --- messages carry no input values (K-18) -----------------------------------


def test_messages_hold_no_input_values() -> None:
    spec = _spec(
        replicas={"min": 9, "max": 7},
        resources=_resources({"cpu": "777m"}, {"cpu": "555m"}),
        secrets=[CANARY, CANARY],
        env={CANARY: CANARY},
        ingress={"enabled": False, "host": "canaryx.example.org"},
        overrides={"helm": {"secrets": CANARY}},
    )
    issues = _check(spec, ENFORCED)
    assert len(issues) == 7
    for issue in issues:
        for value in (CANARY, "canaryx", "777m", "555m", "example.org"):
            assert value not in issue.message


def test_valid_spec_model_passes_through_with_default() -> None:
    _issues, spec = validate_spec_structure(_spec())
    assert isinstance(spec, ServiceSpec)
    assert with_replicas_default(spec).replicas.max == 1
