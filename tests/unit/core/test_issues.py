import dataclasses

import pytest

from platypus_cd.core.issues import (
    Issue,
    Level,
    format_path,
    natural_path_key,
    normalize_issues,
)


def err(path: str, message: str = "msg") -> Issue:
    return Issue(Level.ERROR, path, message)


def test_level_values():
    assert [lvl.value for lvl in Level] == ["error", "warning"]
    assert Level.ERROR == "error"


def test_issue_is_frozen():
    issue = err("spec.port")
    with pytest.raises(dataclasses.FrozenInstanceError):
        issue.path = "spec.name"  # type: ignore[misc]


@pytest.mark.parametrize(
    ("prefix", "parts", "expected"),
    [
        ("spec", ["secrets", 0], "spec.secrets[0]"),
        ("spec", ["env", "LOG_LEVEL"], "spec.env.LOG_LEVEL"),
        ("spec", ["replicas", "max"], "spec.replicas.max"),
        (
            "profile",
            ["environments", 0, "ingress_class"],
            "profile.environments[0].ingress_class",
        ),
        ("spec", [], "spec"),
    ],
)
def test_format_path(prefix, parts, expected):
    assert format_path(prefix, parts) == expected


def test_format_path_escapes_control_characters():
    path = format_path("spec", ["env", "A\x07B\nC\u2028D"])
    assert path == "spec.env.A\\x07B\\x0aC\\u2028D"
    assert path.isprintable()


def test_format_path_distinct_parts_give_distinct_paths():
    assert format_path("spec", ["secrets", 0]) != format_path("spec", ["secrets", 1])
    assert format_path("spec", ["env", "A"]) != format_path("spec", ["env", "B"])


def test_format_path_rejects_bad_parts():
    with pytest.raises(TypeError):
        format_path("spec", [True])
    with pytest.raises(ValueError):
        format_path("spec", [-1])
    with pytest.raises(TypeError):
        format_path("spec", [1.5])  # type: ignore[list-item]


def test_natural_order_index_2_before_10():
    assert natural_path_key("spec.secrets[2]") < natural_path_key("spec.secrets[10]")
    issues = [err("spec.secrets[10]"), err("spec.secrets[2]")]
    assert [i.path for i in normalize_issues(issues)] == [
        "spec.secrets[2]",
        "spec.secrets[10]",
    ]


def test_group_order():
    issues = [
        err("gitops-repo/argocd/payment-api-staging.yaml"),
        err("app-repo/.gitlab-ci.yml"),
        err("adapter.helm"),
        err("spec.port"),
        err("profile.environments"),
        err("profile.registry.host"),
        err("profile.environments[0].ingress_class"),
    ]
    assert [i.path for i in normalize_issues(issues)] == [
        "profile.environments[0].ingress_class",
        "profile.registry.host",
        "profile.environments",
        "spec.port",
        "adapter.helm",
        "app-repo/.gitlab-ci.yml",
        "gitops-repo/argocd/payment-api-staging.yaml",
    ]


def test_unknown_path_sorts_last():
    issues = [err("other"), err("gitops-repo/x.yaml"), err("spec")]
    assert [i.path for i in normalize_issues(issues)] == [
        "spec",
        "gitops-repo/x.yaml",
        "other",
    ]


def test_level_then_message_order_within_same_path():
    issues = [
        Issue(Level.WARNING, "spec.image.tag", "a"),
        err("spec.image.tag", "b"),
        err("spec.image.tag", "a"),
    ]
    assert normalize_issues(issues) == (
        err("spec.image.tag", "a"),
        err("spec.image.tag", "b"),
        Issue(Level.WARNING, "spec.image.tag", "a"),
    )


def test_duplicates_removed():
    issues = [err("spec.port"), err("spec.port"), err("spec.name"), err("spec.port")]
    assert normalize_issues(issues) == (err("spec.name"), err("spec.port"))


def test_normalize_is_order_independent():
    issues = [err("spec.port"), err("adapter.argocd"), err("profile.git.host_url")]
    assert normalize_issues(issues) == normalize_issues(reversed(issues))
