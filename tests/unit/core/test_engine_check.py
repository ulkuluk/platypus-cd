"""Unit tests for ``engine.check`` with fake Adapters (Requirement 5.6, 8.5, 8.7)."""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any

import pytest

from platypus_cd import core
from platypus_cd.core.contract import Adapter, ApplyContext, Result
from platypus_cd.core.engine import CheckResult, check
from platypus_cd.core.issues import Issue, Level
from platypus_cd.core.messages import Rule, message
from platypus_cd.core.profile import Profile, SelectedEnvironment
from platypus_cd.core.spec import ServiceSpec

CANARY = "CANARYX-exception-text"

# Example spec and profile from docs/Perencanaan.md section 4.9.
EXAMPLE_SPEC: dict[str, Any] = {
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

EXAMPLE_PROFILE: dict[str, Any] = {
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


def _spec(**fields: Any) -> dict[str, Any]:
    data = copy.deepcopy(EXAMPLE_SPEC)
    data.update(copy.deepcopy(fields))
    return data


def _tagged_spec() -> dict[str, Any]:
    return _spec(image={"repository": "team/payment-api", "tag": "1.4.2"})


@dataclass
class FakeAdapter:
    """Adapter defined outside ``platypus_cd.core`` (Requirement 8.5)."""

    name: str = "fake"
    contract_version: str = "1"
    issues: list[Issue] = field(default_factory=list)
    error: Exception | None = None
    returns: object = None
    calls: list[tuple[ServiceSpec, Profile, SelectedEnvironment]] = field(
        default_factory=list
    )
    rendered: int = 0
    applied: int = 0

    def validate(
        self, spec: ServiceSpec, profile: Profile, environment: SelectedEnvironment
    ) -> list[Issue]:
        self.calls.append((spec, profile, environment))
        if self.error is not None:
            raise self.error
        if self.returns is not None:
            return self.returns  # type: ignore[return-value]
        return list(self.issues)

    def render(self, *_args: object) -> list[Any]:
        self.rendered += 1
        return []

    def apply(self, *_args: object, ctx: ApplyContext | None = None) -> Result:
        self.applied += 1
        return Result(changed=False)


def _run(spec: dict[str, Any], *adapters: FakeAdapter) -> CheckResult:
    return check(spec, EXAMPLE_PROFILE, "staging", list(adapters))


def test_fake_adapter_satisfies_protocol() -> None:
    assert isinstance(FakeAdapter(), Adapter)


def test_example_49_has_no_error() -> None:
    adapter = FakeAdapter()
    result = _run(EXAMPLE_SPEC, adapter)
    assert not result.has_errors
    assert [(i.level, i.path) for i in result.issues] == [
        (Level.WARNING, "spec.image.tag")
    ]
    assert len(adapter.calls) == 1


def test_clean_input_with_explicit_tag_gives_empty_list() -> None:
    result = _run(_tagged_spec(), FakeAdapter())
    assert result.issues == ()
    assert result.spec is not None
    assert result.profile is not None
    assert result.environment is not None
    assert result.environment.index == 0
    assert result.environment.env.name == "staging"


def test_adapter_gets_spec_with_dynamic_max_default() -> None:
    adapter = FakeAdapter()
    spec = _tagged_spec()
    spec["replicas"] = {"min": 3}
    result = _run(spec, adapter)
    assert result.issues == ()
    seen_spec, _profile, seen_env = adapter.calls[0]
    assert seen_spec.replicas.max == 3
    assert seen_env.env.name == "staging"
    assert result.spec is seen_spec


def test_unsupported_contract_version_is_rejected_without_call() -> None:
    old = FakeAdapter(name="old", contract_version="2")
    good = FakeAdapter(name="good")
    result = _run(_tagged_spec(), old, good)
    assert result.issues == (
        Issue(
            Level.ERROR,
            "adapter.old",
            message(Rule.UNSUPPORTED_CONTRACT_VERSION, adapter="old"),
        ),
    )
    assert old.calls == []
    assert len(good.calls) == 1
    assert result.spec is None and result.profile is None
    assert result.environment is None


@pytest.mark.parametrize("exc", [RuntimeError(CANARY), KeyError(CANARY), ValueError()])
def test_exception_in_validate_is_not_propagated(exc: Exception) -> None:
    broken = FakeAdapter(name="broken", error=exc)
    after = FakeAdapter(name="after")
    result = _run(_tagged_spec(), broken, after)
    assert len(result.issues) == 1
    issue = result.issues[0]
    assert issue.level is Level.ERROR
    assert issue.path == "adapter.broken"
    assert "broken" in issue.message
    assert "validate" in issue.message
    assert type(exc).__name__ in issue.message
    assert CANARY not in issue.message
    assert len(after.calls) == 1


@pytest.mark.parametrize(
    "returns",
    [
        "not a list",
        [object()],
        [Issue(Level.ERROR, "elsewhere", "message")],
        [Issue(Level.ERROR, "adapter.x", "")],
    ],
)
def test_invalid_return_value_becomes_adapter_issue(returns: object) -> None:
    result = _run(_tagged_spec(), FakeAdapter(name="odd", returns=returns))
    assert result.issues == (
        Issue(
            Level.ERROR,
            "adapter.odd",
            message(
                Rule.ADAPTER_FAILED,
                adapter="odd",
                operation="validate",
                exception_class="TypeError",
            ),
        ),
    )


def test_adapter_issues_are_merged_and_sorted() -> None:
    adapter = FakeAdapter(
        name="helm",
        issues=[
            Issue(Level.WARNING, "adapter.helm", "note"),
            Issue(Level.ERROR, "profile.secrets.kind", "required field is missing"),
            Issue(Level.WARNING, "adapter.helm", "note"),
        ],
    )
    result = _run(_tagged_spec(), adapter)
    assert [i.path for i in result.issues] == ["profile.secrets.kind", "adapter.helm"]
    assert result.has_errors
    assert result.spec is None


def test_adapter_warnings_keep_validated_inputs() -> None:
    adapter = FakeAdapter(issues=[Issue(Level.WARNING, "adapter.fake", "note")])
    result = _run(_tagged_spec(), adapter)
    assert not result.has_errors
    assert result.spec is not None


def test_adapters_not_called_when_validator_spec_has_error() -> None:
    adapter = FakeAdapter()
    result = _run(_spec(port=0, replicas={"min": 3, "max": 1}), adapter)
    assert adapter.calls == []
    assert [i.path for i in result.issues] == [
        "spec.image.tag",
        "spec.port",
        "spec.replicas.max",
    ]
    assert result.spec is None and result.profile is None


def test_all_stages_report_together() -> None:
    profile = copy.deepcopy(EXAMPLE_PROFILE)
    profile["git"]["token"] = CANARY
    spec = _spec(port=70000, replicas={"min": 3, "max": 1})
    result = check(spec, profile, "staging", [])
    assert [(i.level, i.path) for i in result.issues] == [
        (Level.ERROR, "profile.git.token"),
        (Level.WARNING, "spec.image.tag"),
        (Level.ERROR, "spec.port"),
        (Level.ERROR, "spec.replicas.max"),
    ]
    assert all(CANARY not in i.message for i in result.issues)


def test_missing_environment_is_reported() -> None:
    result = check(_tagged_spec(), EXAMPLE_PROFILE, "prod", [FakeAdapter()])
    assert [i.path for i in result.issues] == ["profile.environments"]


def test_render_and_apply_are_never_called() -> None:
    adapter = FakeAdapter()
    _run(_tagged_spec(), adapter)
    assert adapter.rendered == 0
    assert adapter.applied == 0


def test_check_is_deterministic() -> None:
    spec = _spec(port=0)
    assert _run(spec).issues == _run(spec).issues


def test_public_api() -> None:
    assert core.check is check
    assert "check" in core.__all__
    assert "spec_json_schema" in core.__all__
    assert isinstance(core.spec_json_schema(), dict)
