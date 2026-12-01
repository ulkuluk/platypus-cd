"""Unit tests for the Kontrak_Adapter (Requirement 8.3, 8.8, 8.9, 8.10, K-5, K-23, K-25)."""

from __future__ import annotations

import dataclasses

import pytest

from platypus_cd.core.artifacts import Artifact, Repo
from platypus_cd.core.contract import (
    CONTRACT_VERSION,
    SUPPORTED_CONTRACT_VERSIONS,
    Adapter,
    ApplyContext,
    Result,
)
from platypus_cd.core.issues import Issue, Level
from platypus_cd.core.profile import Profile, SelectedEnvironment
from platypus_cd.core.spec import ServiceSpec

SPEC = ServiceSpec.model_validate(
    {
        "version": 1,
        "name": "payment-api",
        "image": {"repository": "team/payment-api"},
        "port": 8080,
    }
)
PROFILE = Profile.model_validate(
    {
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
            }
        ],
    }
)
ENV = SelectedEnvironment(index=0, env=PROFILE.environments[0])


class FakeAdapter:
    """Adapter defined outside ``platypus_cd.core`` (Requirement 8.5)."""

    name = "fake"
    contract_version = "1"

    def validate(
        self, spec: ServiceSpec, profile: Profile, environment: SelectedEnvironment
    ) -> list[Issue]:
        return [
            Issue(
                Level.WARNING,
                f"profile.environments[{environment.index}].name",
                f"{spec.name} in {environment.env.name}",
            )
        ]

    def render(
        self, spec: ServiceSpec, profile: Profile, environment: SelectedEnvironment
    ) -> list[Artifact]:
        path = f"fake/{spec.name}-{environment.env.name}.yaml"
        return [Artifact(Repo.GITOPS, path, "a: 1\n", self.name)]

    def apply(
        self,
        spec: ServiceSpec,
        profile: Profile,
        environment: SelectedEnvironment,
        ctx: ApplyContext,
    ) -> Result:
        return Result(changed=False)


class MissingApply:
    name = "partial"
    contract_version = "1"

    def validate(self, spec, profile, environment):
        return []

    def render(self, spec, profile, environment):
        return []


class MissingName:
    contract_version = "1"

    def validate(self, spec, profile, environment):
        return []

    def render(self, spec, profile, environment):
        return []

    def apply(self, spec, profile, environment, ctx):
        return Result(changed=False)


def test_contract_version_constants():
    assert CONTRACT_VERSION == "1"
    assert SUPPORTED_CONTRACT_VERSIONS == {"1"}
    assert CONTRACT_VERSION in SUPPORTED_CONTRACT_VERSIONS


def test_fake_adapter_outside_core_satisfies_protocol():
    adapter = FakeAdapter()
    assert FakeAdapter.__module__.split(".")[0] != "platypus_cd"
    assert isinstance(adapter, Adapter)
    assert isinstance(adapter.name, str)
    assert adapter.contract_version in SUPPORTED_CONTRACT_VERSIONS


def test_fake_adapter_operations_use_selected_environment():
    adapter = FakeAdapter()
    assert adapter.validate(SPEC, PROFILE, ENV) == [
        Issue(Level.WARNING, "profile.environments[0].name", "payment-api in staging")
    ]
    (artifact,) = adapter.render(SPEC, PROFILE, ENV)
    assert artifact.path == "fake/payment-api-staging.yaml"
    assert adapter.apply(SPEC, PROFILE, ENV, ApplyContext()) == Result(changed=False)


@pytest.mark.parametrize("cls", [MissingApply, MissingName])
def test_incomplete_class_is_rejected(cls):
    assert not isinstance(cls(), Adapter)


def test_result_and_apply_context_are_frozen():
    result = Result(changed=True)
    assert result.changed is True
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.changed = False  # type: ignore[misc]
    assert dataclasses.fields(ApplyContext) == ()
    assert ApplyContext() == ApplyContext()
