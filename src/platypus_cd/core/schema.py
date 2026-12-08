"""Skema_Spec: JSON Schema of service spec v1, generated in memory.

The schema is generated from ``ServiceSpec`` (design engine-cli, Core:
Skema_Spec) with a small custom generator that

- declares draft 2020-12 in ``$schema`` and the constant ``SPEC_SCHEMA_ID``
  in ``$id`` (K-12), and
- writes no ``default`` for fields whose default is dynamic
  (``replicas.max``, ``resources.*.cpu``, ``resources.*.memory``,
  ``ingress.host``). The model stores these as ``None`` until the default is
  applied, but ``null`` is not a valid input, so ``default: null`` would be
  wrong. Defaults for ``resources`` come from the Profile, never from the
  schema (K-28, invariant 5).

``spec_json_schema_bytes`` serialises the schema with sorted keys and a fixed
layout, so the bytes do not depend on OS, time zone, or locale
(Requirement 7.7). Validator_Spec uses ``spec_validator``, built once from
the in-memory schema; nothing here reads ``schemas/service-v1.json``.
"""

from __future__ import annotations

import functools
import json
from typing import Any

from jsonschema import Draft202012Validator
from pydantic.json_schema import GenerateJsonSchema, JsonSchemaMode, JsonSchemaValue
from pydantic_core import CoreSchema, core_schema

from platypus_cd.core.spec import ServiceSpec

__all__ = [
    "SPEC_SCHEMA_DIALECT",
    "SPEC_SCHEMA_ID",
    "spec_json_schema",
    "spec_json_schema_bytes",
    "spec_validator",
]

#: Meta-schema declared in ``$schema`` (K-12).
SPEC_SCHEMA_DIALECT = "https://json-schema.org/draft/2020-12/schema"

#: Constant ``$id`` of Skema_Spec v1.
SPEC_SCHEMA_ID = "urn:platypus-cd:schema:service:v1"


class _SpecSchemaGenerator(GenerateJsonSchema):
    def generate(
        self, schema: CoreSchema, mode: JsonSchemaMode = "validation"
    ) -> JsonSchemaValue:
        json_schema = super().generate(schema, mode=mode)
        json_schema["$schema"] = SPEC_SCHEMA_DIALECT
        json_schema["$id"] = SPEC_SCHEMA_ID
        return json_schema

    def default_schema(self, schema: core_schema.WithDefaultSchema) -> JsonSchemaValue:
        # A ``None`` default marks a dynamic default; ``null`` itself is never
        # valid input, so no default is written.
        if self.get_default_value(schema) is None:
            return self.generate_inner(schema["schema"])
        return super().default_schema(schema)


def spec_json_schema() -> dict[str, Any]:
    """Return a fresh Skema_Spec dict generated from ``ServiceSpec``."""
    return ServiceSpec.model_json_schema(
        by_alias=True, schema_generator=_SpecSchemaGenerator
    )


def spec_json_schema_bytes() -> bytes:
    """Return Skema_Spec as UTF-8 bytes in the committed file layout."""
    text = json.dumps(spec_json_schema(), indent=2, sort_keys=True, ensure_ascii=False)
    return (text + "\n").encode("utf-8")


@functools.cache
def spec_validator() -> Draft202012Validator:
    """Return the draft 2020-12 validator for Skema_Spec, built once in memory."""
    return Draft202012Validator(spec_json_schema())
