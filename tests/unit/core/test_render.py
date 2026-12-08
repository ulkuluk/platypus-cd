import pytest
from ruamel.yaml import YAML

from platypus_cd.core.artifacts import Artifact, Repo
from platypus_cd.core.render import (
    Template,
    TemplateRenderError,
    render_yaml,
    yaml_scalar,
)

HEADER = "# Dihasilkan oleh template {}@{}. Ubah lewat spec, bukan manual."


def _load(text: str):
    return YAML(typ="safe", pure=True).load(text)


def _tpl(source: str, **kwargs) -> Template:
    return Template(adapter="helm", version="1.0.0", source=source, **kwargs)


def test_header_uses_template_adapter_and_version():
    out = render_yaml(
        Template(adapter="argocd", version="9.8.7", source="a: {{ x }}\n"),
        {"x": "b"},
    )
    assert out == HEADER.format("argocd", "9.8.7") + "\na: b\n"


def test_output_ends_with_one_lf_and_is_valid_artifact_content():
    out = render_yaml(_tpl("a: {{ x }}\r\n\r\n\r\n"), {"x": 1})
    assert out.endswith("\n") and not out.endswith("\n\n")
    assert "\r" not in out
    Artifact(repo=Repo.GITOPS, path="v.yaml", content=out, adapter="helm")


def test_rendering_is_deterministic():
    tpl = _tpl("a: {{ x }}\nb:\n  - {{ y }}\n  - {{ z }}\n")
    ctx = {"x": "yes", "y": 8, "z": True}
    first = render_yaml(tpl, ctx, {"c": {"d": "on"}})
    assert all(render_yaml(tpl, ctx, {"c": {"d": "on"}}) == first for _ in range(3))


@pytest.mark.parametrize(
    ("value", "text"),
    [
        ("plain", "plain"),
        ("yes", "'yes'"),
        ("08", "'08'"),
        (True, "true"),
        (False, "false"),
        (42, "42"),
        ("a\nb", '"a\\nb"'),
    ],
)
def test_yaml_scalar_accepts_str_int_bool(value, text):
    assert yaml_scalar(value) == text


def test_scalar_values_round_trip_as_same_type():
    ctx = {"s": "true", "n": "08", "i": 8, "b": False, "m": "a: #b\nc"}
    out = render_yaml(
        _tpl("s: {{ s }}\nn: {{ n }}\ni: {{ i }}\nb: {{ b }}\nm: {{ m }}\n"), ctx
    )
    assert _load(out) == ctx


@pytest.mark.parametrize("value", [1.5, [1], None, {"a": 1}])
def test_other_types_in_expression_are_rejected(value):
    with pytest.raises(TemplateRenderError) as info:
        render_yaml(_tpl("a: {{ x }}\n"), {"x": value})
    assert info.value.adapter == "helm" and info.value.version == "1.0.0"


def test_missing_variable_is_render_error():
    with pytest.raises(TemplateRenderError) as info:
        render_yaml(_tpl("a: {{ missing }}\n"), {})
    assert info.value.reason == "UndefinedError"
    assert str(info.value) == "helm@1.0.0 (UndefinedError)"


def test_missing_variable_in_condition_is_render_error():
    with pytest.raises(TemplateRenderError):
        render_yaml(_tpl("{% if missing %}a: 1\n{% endif %}b: 2\n"), {})


@pytest.mark.parametrize(
    "source",
    [
        "a: {{ x.__class__.__mro__ }}\n",
        "a: {{ x.append(1) }}\n",
        "{% set _ = x.append(2) %}a: 1\n",
        "a: {{ d.update({'k': 'v'}) }}\n",
    ],
)
def test_sandbox_rejected_operations_are_render_error(source):
    ctx = {"x": [1], "d": {"k": "secret-value"}}
    with pytest.raises(TemplateRenderError) as info:
        render_yaml(_tpl(source), ctx)
    assert info.value.reason == "SecurityError"
    assert ctx == {"x": [1], "d": {"k": "secret-value"}}


def test_error_text_never_contains_input_values():
    canary = "canary-7f3a"
    for source, ctx in [
        ("a: {{ x }}\n", {"x": 1.25}),
        ("a: {{ x.y }}\n", {"x": {canary: 1}}),
        ("a: {{ x }}\nb: [\n", {"x": canary}),
        ("a: {{ x }}\na: 2\n", {"x": canary}),
    ]:
        with pytest.raises(TemplateRenderError) as info:
            render_yaml(_tpl(source), ctx)
        assert canary not in str(info.value)
        assert info.value.__cause__ is None and info.value.__suppress_context__


def test_template_syntax_error_and_yaml_parse_error_are_render_errors():
    with pytest.raises(TemplateRenderError):
        render_yaml(_tpl("a: {{ x \n"), {"x": 1})
    with pytest.raises(TemplateRenderError):
        render_yaml(_tpl("a: {{ x }}\n- b\n"), {"x": "c"})


@pytest.mark.parametrize("value", ["{{ 7*7 }}", "{% if true %}x{% endif %}", "{# c #}"])
def test_jinja_syntax_in_context_stays_literal(value):
    out = render_yaml(_tpl("a: {{ x }}\nb:\n  - {{ x }}\n"), {"x": value})
    assert _load(out) == {"a": value, "b": [value]}
    assert "49" not in out


def test_constants_are_available_and_read_only():
    tpl = _tpl("image: {{ constants.img }}\n", constants={"img": "alpine:3.24"})
    assert _load(render_yaml(tpl, {})) == {"image": "alpine:3.24"}
    with pytest.raises(TypeError):
        tpl.constants["img"] = "x"  # type: ignore[index]
    with pytest.raises(ValueError):
        render_yaml(tpl, {"constants": {}})


HELM_SOURCE = """\
nameOverride: {{ name }}
image:
  repository: {{ repo }}
  tag: {{ tag }}
env:
  - name: A
    value: {{ a }}
"""


def test_overrides_merge_at_root():
    out = render_yaml(
        _tpl(HELM_SOURCE),
        {"name": "svc", "repo": "r/svc", "tag": "v1", "a": "x"},
        overrides={
            "image": {"tag": "v2", "pullPolicy": "yes"},
            "env": [],
            "extra": None,
        },
    )
    assert _load(out) == {
        "nameOverride": "svc",
        "image": {"repository": "r/svc", "tag": "v2", "pullPolicy": "yes"},
        "env": [],
        "extra": None,
    }
    assert "pullPolicy: 'yes'" in out


ARGO_SOURCE = """\
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: {{ name }}
spec:
  project: {{ project }}
  syncPolicy:
    automated:
      prune: true
"""


def test_overrides_merge_at_spec_only():
    out = render_yaml(
        Template(adapter="argocd", version="1.0.0", source=ARGO_SOURCE),
        {"name": "svc-staging", "project": "default"},
        overrides={"syncPolicy": {"automated": {"prune": False}}, "kind": "on"},
        merge_at=("spec",),
    )
    data = _load(out)
    assert data["kind"] == "Application"
    assert data["metadata"] == {"name": "svc-staging"}
    assert data["spec"] == {
        "project": "default",
        "syncPolicy": {"automated": {"prune": False}},
        "kind": "on",
    }
    assert "kind: 'on'" in out


def test_override_strings_quoted_recursively_including_keys():
    weird = {"yes": ["08", {"k": "a\nb"}], "plain": "ok", "n": 1, "f": 1.5}
    out = render_yaml(_tpl("a: {{ x }}\n"), {"x": 1}, overrides={"o": weird})
    assert _load(out)["o"] == weird
    for version in ("1.1", "1.2"):
        loader = YAML(typ="safe", pure=True)
        loader.version = version
        assert loader.load(out)["o"] == weird


def test_merge_at_missing_path_is_render_error():
    with pytest.raises(TemplateRenderError):
        render_yaml(_tpl("a: 1\n"), {}, overrides={"b": 1}, merge_at=("spec",))
    with pytest.raises(TemplateRenderError):
        render_yaml(_tpl("- 1\n"), {}, overrides={"b": 1})


CI_SOURCE = """\
stages:
{% if test %}
  - test
{% endif %}
  - build

variables:
  IMAGE: {{ image }}

{% if test %}
test:
  stage: test
  script:
    - {{ test }}

{% endif %}
build:
  stage: build
  image:
    name: {{ constants.kaniko }}
    entrypoint: ['']
  script:
    - {{ "/kaniko/executor --destination " ~ image ~ ":$CI_COMMIT_SHORT_SHA" }}
  rules:
    - if: $CI_COMMIT_BRANCH == 'main'
"""


def test_blank_lines_between_jobs_are_kept():
    tpl = Template(
        adapter="gitlab-ci",
        version="1.0.0",
        source=CI_SOURCE,
        constants={"kaniko": "ghcr.io/k:v1"},
    )
    out = render_yaml(tpl, {"test": "make test", "image": "reg/svc"})
    assert out == (
        HEADER.format("gitlab-ci", "1.0.0") + "\n"
        "stages:\n"
        "  - test\n"
        "  - build\n"
        "\n"
        "variables:\n"
        "  IMAGE: reg/svc\n"
        "\n"
        "test:\n"
        "  stage: test\n"
        "  script:\n"
        "    - make test\n"
        "\n"
        "build:\n"
        "  stage: build\n"
        "  image:\n"
        "    name: ghcr.io/k:v1\n"
        "    entrypoint: ['']\n"
        "  script:\n"
        "    - /kaniko/executor --destination reg/svc:$CI_COMMIT_SHORT_SHA\n"
        "  rules:\n"
        "    - if: $CI_COMMIT_BRANCH == 'main'\n"
    )
    no_test = render_yaml(tpl, {"test": "", "image": "reg/svc"})
    assert "test" not in no_test.split("variables:")[0].replace("stages:", "")
    assert "\n\nvariables:\n  IMAGE: reg/svc\n\nbuild:\n" in no_test


def test_template_rejects_bad_fields():
    with pytest.raises(TypeError):
        Template(adapter="helm", version=1, source="")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        Template(adapter="", version="1.0.0", source="")
    with pytest.raises(TypeError):
        Template(adapter="h", version="1", source="", constants={"a": 1})  # type: ignore[dict-item]
    with pytest.raises(TypeError):
        Template(adapter="h", version="1", source="", constants=[])  # type: ignore[arg-type]
    assert Template(adapter="h", version="1", source="").ref == "h@1"
