import io

import pytest
import yaml as pyyaml
from ruamel.yaml import YAML

from platypus_cd.core.yamlio import format_scalar, make_yaml, scalar_style

TRICKY = [
    "yes",
    "no",
    "on",
    "off",
    "y",
    "true",
    "08",
    "010",
    "0x1F",
    "1e3",
    "1:20",
    "null",
    "~",
    "2024-01-01",
    "a: b",
    "a #b",
    "- x",
    "=",
    "<<",
    "*a",
    "&a",
    "!x",
    "%x",
    "@x",
    "{a}",
    "[a]",
    "{{ 7*7 }}",
    "it's",
    '"quoted"',
    "'single'",
    "back\\slash",
    "line1\nline2",
    "trailing\n",
    "a\tb",
    "\x00\x1b\x7f",
    "a\u2028b\x85c",
    "",
    " lead",
    "trail ",
    "café ☕ 日本語 \U0001f600",
    "\ufeffbom",
]


def _load_ruamel(text, version):
    loader = YAML(typ="safe", pure=True)
    loader.version = version
    return loader.load(text)


def _loads(text):
    return [
        _load_ruamel(text, (1, 2)),
        _load_ruamel(text, (1, 1)),
        pyyaml.safe_load(text),  # independent YAML 1.1 consumer
    ]


@pytest.mark.parametrize("s", TRICKY)
def test_value_stays_same_str_in_yaml_1_2_and_1_1(s):
    text = format_scalar(s)
    for loaded in _loads(f"k: {text}\n"):
        assert type(loaded["k"]) is str
        assert loaded["k"] == s
    for loaded in _loads(f"- {text}\n"):
        assert type(loaded[0]) is str
        assert loaded[0] == s


@pytest.mark.parametrize(
    "s",
    [
        "git clone --branch main https://gitlab.example.com/platform/gitops.git",
        "git diff --quiet || git commit -am 'update payment-api to $CI_COMMIT_SHORT_SHA'",
        "payment-api",
        "staging",
        "platypus/payment-api-staging",
        "café",
    ],
)
def test_safe_strings_are_plain(s):
    assert scalar_style(s) == "plain"
    assert format_scalar(s) == s


@pytest.mark.parametrize(
    ("s", "style"),
    [
        ("yes", "single"),
        ("on", "single"),
        ("08", "single"),
        ("0x1F", "single"),
        ("1e3", "single"),
        ("null", "single"),
        ("~", "single"),
        ("2024-01-01", "single"),
        ("a: b", "single"),
        ("a #b", "single"),
        ("- x", "single"),
        ("", "single"),
        (" lead", "single"),
        ("it's", "plain"),
        ("'x", "single"),
        ("line1\nline2", "double"),
        ("a\tb", "double"),
        ("\x00", "double"),
        ("a\u2028b", "double"),
    ],
)
def test_style_choice(s, style):
    assert scalar_style(s) == style


def test_quoting_text():
    assert format_scalar("'it's'") == "'''it''s'''"
    assert format_scalar('a"b\\c\nd\te') == '"a\\"b\\\\c\\nd\\te"'
    assert format_scalar("\x01\u2029\U0010ffff\ufeff") == '"\\x01\\P\U0010ffff\\uFEFF"'


def test_style_is_deterministic():
    assert [scalar_style(s) for s in TRICKY] == [scalar_style(s) for s in TRICKY]


@pytest.mark.parametrize("value", [1, True, None, b"yes", ["a"]])
def test_non_str_rejected(value):
    with pytest.raises(TypeError):
        scalar_style(value)
    with pytest.raises(TypeError):
        format_scalar(value)


def _dump(data):
    stream = io.StringIO()
    make_yaml().dump(data, stream)
    return stream.getvalue()


def test_make_yaml_dump_layout():
    long_value = "x" * 300 + " " + "y" * 300
    source = f"a:\n  b: 1\n  c:\n  - d\n  - e: f\ng: {long_value}\nh: 'yes'\ni: café\n"
    expected = (
        f"a:\n  b: 1\n  c:\n    - d\n    - e: f\ng: {long_value}\nh: 'yes'\ni: café\n"
    )
    assert _dump(make_yaml().load(source)) == expected


def test_make_yaml_returns_new_object():
    assert make_yaml() is not make_yaml()
