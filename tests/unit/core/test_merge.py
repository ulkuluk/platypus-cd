import copy

import pytest
from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap

from platypus_cd.core.merge import deep_merge


def test_nested_maps_merge_recursively():
    base = {"a": {"b": 1, "c": {"d": 2, "e": 3}}, "f": 4}
    override = {"a": {"c": {"e": 30, "g": 5}}}
    assert deep_merge(base, override) == {
        "a": {"b": 1, "c": {"d": 2, "e": 30, "g": 5}},
        "f": 4,
    }


def test_list_replaces_wholesale():
    base = {"args": ["--a", "--b"], "nested": {"items": [{"x": 1}, {"y": 2}]}}
    override = {"args": ["--c"], "nested": {"items": [{"z": 3}]}}
    assert deep_merge(base, override) == {
        "args": ["--c"],
        "nested": {"items": [{"z": 3}]},
    }


def test_null_replaces_and_keeps_key():
    base = {"a": {"b": 1}, "c": 2}
    result = deep_merge(base, {"a": None, "c": None})
    assert result == {"a": None, "c": None}
    assert list(result) == ["a", "c"]


@pytest.mark.parametrize(
    ("base_value", "override_value"),
    [({"x": 1}, "scalar"), ({"x": 1}, [1, 2]), ("scalar", {"x": 1}), ([1], {"x": 1})],
)
def test_map_and_non_map_replace_each_other(base_value, override_value):
    assert deep_merge({"k": base_value}, {"k": override_value}) == {"k": override_value}


def test_new_keys_appended_in_override_order():
    base = {"b": 1, "a": {"y": 1, "x": 2}}
    override = {"z": 1, "a": {"w": 3, "y": 10, "v": 4}, "c": 2}
    result = deep_merge(base, override)
    assert list(result) == ["b", "a", "z", "c"]
    assert list(result["a"]) == ["y", "x", "w", "v"]
    assert result["a"]["y"] == 10


def test_inputs_not_mutated_and_result_not_shared():
    base = {"a": {"b": [1]}, "keep": {"k": 1}}
    override = {"a": {"c": {"d": [2]}}, "new": {"n": [3]}}
    base_before = copy.deepcopy(base)
    override_before = copy.deepcopy(override)

    result = deep_merge(base, override)
    assert base == base_before
    assert override == override_before

    result["a"]["b"].append(9)
    result["a"]["c"]["d"].append(9)
    result["new"]["n"].append(9)
    result["keep"]["k"] = 2
    assert base == base_before
    assert override == override_before


def test_empty_override_returns_equal_copy():
    base = {"a": {"b": 1}}
    result = deep_merge(base, {})
    assert result == base
    assert result is not base
    assert result["a"] is not base["a"]


def test_commented_map_base_keeps_type_order_and_comments():
    yaml = YAML()
    base = yaml.load("b: 1  # keep b\na:\n  y: 1\n  x: 2\n")
    result = deep_merge(base, {"a": {"x": 20, "w": 3}, "c": 4})
    assert isinstance(result, CommentedMap)
    assert isinstance(result["a"], CommentedMap)
    assert list(result) == ["b", "a", "c"]
    assert list(result["a"]) == ["y", "x", "w"]
    assert "b" in result.ca.items
    assert list(base["a"]) == ["y", "x"]
    assert base["a"]["x"] == 2


@pytest.mark.parametrize(("base", "override"), [([], {}), ({}, []), ({}, None)])
def test_non_mapping_top_level_rejected(base, override):
    with pytest.raises(TypeError):
        deep_merge(base, override)
