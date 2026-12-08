import pytest

from platypus_cd.core.resolve import substitute, unknown_placeholders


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
