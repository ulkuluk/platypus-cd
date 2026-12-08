import json

import pytest
from jsonschema import Draft202012Validator

from platypus_cd.core.schema import (
    SPEC_SCHEMA_DIALECT,
    SPEC_SCHEMA_ID,
    spec_json_schema,
    spec_json_schema_bytes,
    spec_validator,
)

STRICT_OBJECTS = [
    "",
    "image",
    "replicas",
    "resources",
    "resources.requests",
    "resources.limits",
    "ingress",
    "probes",
    "ci",
    "ci.test",
    "overrides",
]

MINIMAL_SPEC = {
    "version": 1,
    "name": "orders",
    "image": {"repository": "registry.example.com/team/orders"},
    "port": 8080,
}


def _resolve(schema: dict, node: dict) -> dict:
    ref = node.get("$ref")
    if ref is None:
        return node
    assert ref.startswith("#/$defs/")
    return schema["$defs"][ref.removeprefix("#/$defs/")]


def _object_at(schema: dict, dotted: str) -> dict:
    node = schema
    for part in filter(None, dotted.split(".")):
        node = _resolve(schema, node["properties"][part])
    return _resolve(schema, node)


def _walk(node: object):
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from _walk(value)
    elif isinstance(node, list):
        for value in node:
            yield from _walk(value)


def test_schema_is_valid_against_draft_2020_12_meta_schema():
    schema = spec_json_schema()
    assert schema["$schema"] == SPEC_SCHEMA_DIALECT
    assert schema["$id"] == SPEC_SCHEMA_ID == "urn:platypus-cd:schema:service:v1"
    Draft202012Validator.check_schema(schema)


@pytest.mark.parametrize("dotted", STRICT_OBJECTS)
def test_strict_objects_forbid_additional_properties(dotted):
    schema = spec_json_schema()
    assert _object_at(schema, dotted)["additionalProperties"] is False


@pytest.mark.parametrize("dotted", STRICT_OBJECTS)
def test_validator_rejects_unknown_key_in_strict_objects(dotted):
    data = json.loads(json.dumps(MINIMAL_SPEC))
    node = data
    for part in filter(None, dotted.split(".")):
        node = node.setdefault(part, {})
    node["unknownField"] = "x"
    errors = list(spec_validator().iter_errors(data))
    assert [e.validator for e in errors] == ["additionalProperties"]


@pytest.mark.parametrize("key", ["helm", "argocd"])
def test_overrides_accept_any_nested_keys(key):
    schema = spec_json_schema()
    free = _object_at(schema, f"overrides.{key}")
    assert free.get("additionalProperties", True) is True
    assert "properties" not in free
    data = dict(
        MINIMAL_SPEC,
        overrides={
            key: {
                "anyKey": {"deeper": {"Any-Key_1": [1, {"x": None}], "y": True}},
                "secrets": {"nested": {"z": "value"}},
            }
        },
    )
    assert list(spec_validator().iter_errors(data)) == []


def test_no_resources_default_and_no_null_default():
    schema = spec_json_schema()
    for dotted in ["resources", "resources.requests", "resources.limits"]:
        assert "default" not in _object_at(schema, dotted)
    assert "default" not in schema["properties"]["resources"]
    for field in ["cpu", "memory"]:
        assert (
            "default"
            not in _object_at(schema, "resources.requests")["properties"][field]
        )
    assert "default" not in _object_at(schema, "replicas")["properties"]["max"]
    assert "default" not in _object_at(schema, "ingress")["properties"]["host"]
    assert all(node.get("default", 0) is not None for node in _walk(schema))


def test_static_defaults_are_kept():
    schema = spec_json_schema()
    assert _object_at(schema, "image")["properties"]["tag"]["default"] == "latest"
    assert _object_at(schema, "replicas")["properties"]["min"]["default"] == 1


def test_env_uses_property_names():
    env = spec_json_schema()["properties"]["env"]
    assert "patternProperties" not in env
    assert env["propertyNames"] == {"pattern": "^[A-Z_][A-Z0-9_]*$"}
    assert env["additionalProperties"] == {"type": "string"}


def test_bytes_are_deterministic_and_formatted():
    first = spec_json_schema_bytes()
    assert first == spec_json_schema_bytes()
    assert first.endswith(b"}\n")
    expected = json.dumps(
        spec_json_schema(), indent=2, sort_keys=True, ensure_ascii=False
    )
    assert first == (expected + "\n").encode("utf-8")
    assert json.loads(first) == spec_json_schema()


def test_validator_is_cached_and_accepts_minimal_spec():
    validator = spec_validator()
    assert validator is spec_validator()
    assert isinstance(validator, Draft202012Validator)
    assert list(validator.iter_errors(MINIMAL_SPEC)) == []


def test_spec_json_schema_returns_fresh_dict():
    first = spec_json_schema()
    first["$id"] = "changed"
    assert spec_json_schema()["$id"] == SPEC_SCHEMA_ID
