import dataclasses

import pytest

from platypus_cd.core.artifacts import Artifact, Repo


def make(path: str = "helm-values/payment-api/staging.yaml", content: str = "a: 1\n"):
    return Artifact(Repo.GITOPS, path, content, "helm")


def test_repo_values_match_expected_subfolders():
    # Golden expected/ uses exactly these subfolder names (structure.md).
    assert {r.value for r in Repo} == {"app-repo", "gitops-repo"}
    assert Repo.APP == "app-repo"
    assert Repo.GITOPS == "gitops-repo"
    art = Artifact(Repo.APP, ".gitlab-ci.yml", "x: 1\n", "gitlab-ci")
    assert f"{art.repo}/{art.path}" == "app-repo/.gitlab-ci.yml"


def test_artifact_is_frozen():
    art = make()
    with pytest.raises(dataclasses.FrozenInstanceError):
        art.path = "other.yaml"  # type: ignore[misc]


def test_repo_string_is_coerced_and_unknown_rejected():
    art = Artifact("gitops-repo", "a.yaml", "a\n", "helm")  # type: ignore[arg-type]
    assert art.repo is Repo.GITOPS
    with pytest.raises(ValueError):
        Artifact("other-repo", "a.yaml", "a\n", "helm")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "path",
    [
        ".gitlab-ci.yml",
        "helm-values/payment-api/staging.yaml",
        "argocd/payment-api-staging.yaml",
        "a..b/c..yaml",
    ],
)
def test_valid_paths_accepted(path):
    assert make(path=path).path == path


@pytest.mark.parametrize(
    "path",
    [
        "",
        "/etc/passwd",
        "..",
        "../x.yaml",
        "a/../../x.yaml",
        "a/..",
        "a//b.yaml",
        "a/b/",
        "./a.yaml",
        "a\\b.yaml",
        "..\\x.yaml",
        "C:/x.yaml",
        "a\x00b",
    ],
)
def test_invalid_paths_rejected(path):
    with pytest.raises(ValueError):
        make(path=path)


@pytest.mark.parametrize(
    "content",
    ["", "a: 1", "a: 1\n\n", "a: 1\r\n", "a: 1\rb: 2\n", "\n\n"],
)
def test_invalid_content_rejected(content):
    with pytest.raises(ValueError):
        make(content=content)


def test_valid_content_accepted():
    assert make(content="a: 1\nb: 2\n").content == "a: 1\nb: 2\n"
    assert make(content="\n").content == "\n"


def test_non_str_rejected():
    with pytest.raises(TypeError):
        make(path=1)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        make(content=b"a\n")  # type: ignore[arg-type]
