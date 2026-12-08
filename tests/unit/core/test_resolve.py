import copy
import posixpath

import pytest

from platypus_cd.core.profile import Profile
from platypus_cd.core.resolve import (
    app_path,
    effective_resources,
    gitops_repo_url,
    image_address,
    substitute,
    unknown_placeholders,
    value_file_ref,
    values_path,
)
from platypus_cd.core.spec import ServiceSpec

# Example profile from docs/Perencanaan.md section 4.9.
PROFILE_DATA = {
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
PROFILE = Profile.model_validate(PROFILE_DATA)
STAGING = PROFILE.environments[0]


def _spec(**fields):
    data = {
        "version": 1,
        "name": "payment-api",
        "image": {"repository": "team/payment-api"},
        "port": 8080,
        **fields,
    }
    return ServiceSpec.model_validate(data)


@pytest.mark.parametrize(
    ("pattern", "expected"),
    [
        ("helm-values/{service}/{env}.yaml", "helm-values/payment-api/staging.yaml"),
        ("{service}-{env}", "payment-api-staging"),
        ("argocd/{service}-{env}.yaml", "argocd/payment-api-staging.yaml"),
        ("apps/{service}/{env}", "apps/payment-api/staging"),
        ("{env}-{env}", "staging-staging"),
        ("static", "static"),
    ],
)
def test_substitute(pattern, expected):
    assert substitute(pattern, "payment-api", "staging") == expected


def test_substitute_is_single_pass():
    assert substitute("{service}/{env}", "{env}", "{service}") == "{env}/{service}"


def test_substitute_leaves_unknown_and_format_syntax_alone():
    assert substitute("{team}/{service.__class__}/{0}", "a", "b") == (
        "{team}/{service.__class__}/{0}"
    )


@pytest.mark.parametrize(
    ("pattern", "expected"),
    [
        ("helm-values/{service}/{env}.yaml", ()),
        ("{service}-{env}", ()),
        ("no-placeholders", ()),
        ("{team}", ("{team}",)),
        ("{team}/{service}/{team}/{x}", ("{team}", "{x}")),
        ("{}", ("{}",)),
        ("{Service}", ("{Service}",)),
        ("a{b", ("{",)),
        ("a}b", ("}",)),
        ("{{service}}", ("{", "}")),
    ],
)
def test_unknown_placeholders(pattern, expected):
    assert unknown_placeholders(pattern) == expected


@pytest.mark.parametrize(
    "call",
    [
        lambda: substitute(1, "a", "b"),
        lambda: substitute("p", None, "b"),
        lambda: substitute("p", "a", b"b"),
        lambda: unknown_placeholders(None),
    ],
)
def test_non_str_rejected(call):
    with pytest.raises(TypeError):
        call()


# --- image_address -------------------------------------------------------------


@pytest.mark.parametrize(
    ("repository", "expected"),
    [
        ("team/payment-api", "registry.example.com/team/payment-api"),
        ("payment-api", "registry.example.com/payment-api"),
        ("registry:5000/app", "registry:5000/app"),
        ("localhost/app", "localhost/app"),
        ("ghcr.io/acme/app", "ghcr.io/acme/app"),
        ("library.d/app", "library.d/app"),
        ("localhostx/app", "registry.example.com/localhostx/app"),
    ],
)
def test_image_address(repository, expected):
    assert image_address(repository, "registry.example.com") == expected


# --- effective_resources -------------------------------------------------------


def test_effective_resources_all_from_profile():
    resources = effective_resources(_spec(), PROFILE)
    assert resources.model_dump() == {
        "requests": {"cpu": "100m", "memory": "128Mi"},
        "limits": {"cpu": "500m", "memory": "512Mi"},
    }


def test_effective_resources_per_field():
    spec = _spec(resources={"requests": {"memory": "256Mi"}, "limits": {"cpu": "1"}})
    before = spec.model_dump()
    resources = effective_resources(spec, PROFILE)
    assert resources.model_dump() == {
        "requests": {"cpu": "100m", "memory": "256Mi"},
        "limits": {"cpu": "1", "memory": "512Mi"},
    }
    assert spec.model_dump() == before


def test_effective_resources_all_from_spec():
    full = {
        "requests": {"cpu": "200m", "memory": "64Mi"},
        "limits": {"cpu": "2", "memory": "1Gi"},
    }
    spec = _spec(resources=copy.deepcopy(full))
    assert effective_resources(spec, PROFILE).model_dump() == full


# --- paths -----------------------------------------------------------------------


def test_values_path_and_app_path():
    spec = _spec()
    assert values_path(spec, PROFILE, STAGING) == "helm-values/payment-api/staging.yaml"
    assert app_path(spec, PROFILE, STAGING) == "argocd/payment-api-staging.yaml"


@pytest.mark.parametrize(
    ("chart_path", "values", "expected"),
    [
        (
            "charts/generic-service",
            "helm-values/payment-api/staging.yaml",
            "../../helm-values/payment-api/staging.yaml",
        ),
        (
            "charts/generic-service",
            "charts/generic-service/values/staging.yaml",
            "values/staging.yaml",
        ),
        (
            "infra/charts/generic-service",
            "infra/values/payment-api.yaml",
            "../../values/payment-api.yaml",
        ),
        ("generic-service", "staging.yaml", "../staging.yaml"),
    ],
)
def test_value_file_ref(chart_path, values, expected):
    result = value_file_ref(values, chart_path)
    assert result == expected
    assert result == posixpath.relpath(values, chart_path)
    assert posixpath.normpath(posixpath.join(chart_path, result)) == values


def test_value_file_ref_same_path_is_dot():
    assert value_file_ref("a/b", "a/b") == "." == posixpath.relpath("a/b", "a/b")


def test_gitops_repo_url_example_4_9():
    assert gitops_repo_url(PROFILE) == "https://git.example.com/group/infra.git"
