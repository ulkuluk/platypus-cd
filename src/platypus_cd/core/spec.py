"""Service spec v1: Pydantic models with every per-field rule.

Per-field rules (type, required, unknown field, pattern, length, range, entry
count) live only here and flow into Skema_Spec through
``ServiceSpec.model_json_schema(by_alias=True)`` (design engine-cli K-3).
Cross-field rules and rules that need the Profile (``replicas.max >= min``,
``limits >= requests``, unique ``secrets``, ``secrets`` versus ``env``,
``ingress.host`` required when enabled, ``domain_suffix``, forbidden keys in
``overrides``) are plain functions in ``spec_validation``, not in this module.

Every model uses ``ConfigDict(strict=True, extra="forbid")``: no type
coercion, unknown keys are rejected, and an explicit ``null`` is a type error.
"Not set" means the key is absent (K-15).

Fields with a dynamic default (``replicas.max``, ``resources.*.cpu``,
``resources.*.memory``, ``ingress.host``) are stored as ``None`` until the
default is applied elsewhere. Their annotation is the non-null type, so an
explicit ``null`` in the input is still rejected. ``to_data`` drops these
``None`` values so the data validates again to an equal object
(Requirement 2.17).

``secrets`` holds key names only, never secret values (invariant 6,
Requirement 20.1).

Patterns are anchored with ``^...$`` and avoid lookaround, ``.`` and
shorthand classes whose meaning differs between Python ``re``, the Rust regex
engine used by pydantic-core, and ECMA-262. Pydantic-core matches the whole
string, so a trailing ``\\n`` is rejected by the model.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field
from pydantic_core import PydanticKnownError

from platypus_cd.core.quantity import QUANTITY_PATTERN

__all__ = [
    "CI_DOCKERFILE_PATTERN",
    "CI_TEST_COMMAND_PATTERN",
    "CPU_TARGET_MAX",
    "CPU_TARGET_MIN",
    "DEPLOY_BRANCH_PATTERN",
    "DESCRIPTION_MAX_LENGTH",
    "ENV_KEY_PATTERN",
    "HOST_MAX_LENGTH",
    "HOST_PATTERN",
    "HTTP_PATH_PATTERN",
    "IMAGE_REPOSITORY_PATTERN",
    "IMAGE_TAG_PATTERN",
    "MAX_ENV_ENTRIES",
    "NAME_MAX_LENGTH",
    "NAME_PATTERN",
    "PORT_MAX",
    "PORT_MIN",
    "REPLICAS_MAX",
    "Ci",
    "CiTest",
    "Image",
    "Ingress",
    "Overrides",
    "Probes",
    "Replicas",
    "ResourceValues",
    "Resources",
    "ServiceSpec",
    "to_data",
]

# --- Patterns and limits -----------------------------------------------------

#: DNS-1123 label (Requirement 2.3).
NAME_PATTERN = r"^[a-z0-9]([-a-z0-9]*[a-z0-9])?$"
NAME_MAX_LENGTH = 40

DESCRIPTION_MAX_LENGTH = 200

# Docker reference name without tag and digest (K-16, Bagian 6 poin 14). The
# first component is a registry host only when it contains "." or ":" (with a
# port) or is "localhost". Host components may use upper case; path
# components are lower case with "." "_" "__" or "-"+ as separators.
_DOMAIN_COMPONENT = r"[a-zA-Z0-9]([a-zA-Z0-9-]*[a-zA-Z0-9])?"
_DOMAIN = (
    rf"({_DOMAIN_COMPONENT}(\.{_DOMAIN_COMPONENT})+(:[0-9]+)?"
    rf"|{_DOMAIN_COMPONENT}(\.{_DOMAIN_COMPONENT})*:[0-9]+"
    r"|localhost)"
)
_PATH_COMPONENT = r"[a-z0-9]+((\.|_|__|-+)[a-z0-9]+)*"
IMAGE_REPOSITORY_PATTERN = rf"^({_DOMAIN}/)?{_PATH_COMPONENT}(/{_PATH_COMPONENT})*$"

#: Docker tag (K-16).
IMAGE_TAG_PATTERN = r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$"

PORT_MIN = 1
PORT_MAX = 65535

#: Upper bound for replica counts: int32 (K-16).
REPLICAS_MAX = 2147483647
CPU_TARGET_MIN = 10
CPU_TARGET_MAX = 95

#: Key pattern shared by ``env`` keys and ``secrets`` elements.
ENV_KEY_PATTERN = r"^[A-Z_][A-Z0-9_]*$"
MAX_ENV_ENTRIES = 50

# DNS-1123 subdomain in lower case. The last label starts with a letter so an
# IPv4 address is rejected. No wildcard, no trailing dot (K-13).
_HOST_LABEL = r"[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?"
_HOST_LAST_LABEL = r"[a-z]([-a-z0-9]{0,61}[a-z0-9])?"
HOST_PATTERN = rf"^({_HOST_LABEL}\.)*{_HOST_LAST_LABEL}$"
HOST_MAX_LENGTH = 253

# "/" followed by non-whitespace (design: ``^/\S*$``). The whitespace set is
# spelled out so Python ``re`` (which also treats U+001C-U+001F as space),
# the Rust engine, and ECMA-262 (which also treats U+FEFF as space) agree.
HTTP_PATH_PATTERN = r"^/[^\s\x1c-\x1f\uFEFF]*$"

# Relative path from ``[A-Za-z0-9._/-]``: one or more non-empty segments
# separated by "/", no segment equal to "..", no leading "/" (K-16).
_PATH_SEGMENT = r"(\.|\.\.[A-Za-z0-9._-]+|\.?[A-Za-z0-9_-][A-Za-z0-9._-]*)"
CI_DOCKERFILE_PATTERN = rf"^{_PATH_SEGMENT}(/{_PATH_SEGMENT})*$"

# Branch from ``[A-Za-z0-9._/-]`` without "..", not starting with "-" or "/"
# (K-16). Every "." is followed by a non-dot character or ends the string.
DEPLOY_BRANCH_PATTERN = r"^([A-Za-z0-9_]|\.[A-Za-z0-9_/-])(\.?[A-Za-z0-9_/-])*\.?$"

# One line without control characters (C0, DEL, C1, U+2028, U+2029) and
# without whitespace at either end. The empty string means "no test stage"
# (K-15, K-16).
_COMMAND_CHAR = r"[^\x00-\x1f\x7f-\x9f\u2028\u2029]"
_COMMAND_EDGE = r"[^\s\x00-\x1f\x7f-\x9f\u2028\u2029\uFEFF]"
CI_TEST_COMMAND_PATTERN = rf"^({_COMMAND_EDGE}({_COMMAND_CHAR}*{_COMMAND_EDGE})?)?$"


# --- Building blocks ---------------------------------------------------------


def _require_int(value: object) -> object:
    # ``Literal[1]`` alone accepts ``True`` and ``1.0`` even in strict mode.
    if type(value) is not int:
        raise PydanticKnownError("int_type")
    return value


def _env_json_schema(schema: dict[str, Any]) -> None:
    # Pydantic writes the key pattern as ``patternProperties``, which lets
    # non-matching keys through. ``propertyNames`` rejects them (design,
    # Core: Skema_Spec).
    schema.pop("patternProperties", None)
    schema["propertyNames"] = {"pattern": ENV_KEY_PATTERN}
    schema["additionalProperties"] = {"type": "string"}


_EnvKey = Annotated[str, Field(pattern=ENV_KEY_PATTERN)]
_Quantity = Annotated[str, Field(pattern=QUANTITY_PATTERN)]
_HttpPath = Annotated[str, Field(pattern=HTTP_PATH_PATTERN)]
_Replicas = Annotated[int, Field(ge=1, le=REPLICAS_MAX)]


class _StrictModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


# --- Models ------------------------------------------------------------------


class Image(_StrictModel):
    repository: Annotated[str, Field(pattern=IMAGE_REPOSITORY_PATTERN)]
    tag: Annotated[str, Field(pattern=IMAGE_TAG_PATTERN)] = "latest"


class Replicas(_StrictModel):
    min: _Replicas = 1
    # Dynamic default: equals ``min``, applied after validation.
    max: _Replicas = None
    cpu_target: Annotated[
        int, Field(alias="cpuTarget", ge=CPU_TARGET_MIN, le=CPU_TARGET_MAX)
    ] = 80


class ResourceValues(_StrictModel):
    # Dynamic defaults from ``Profile.defaults.resources``.
    cpu: _Quantity = None
    memory: _Quantity = None


class Resources(_StrictModel):
    requests: ResourceValues = Field(default_factory=ResourceValues)
    limits: ResourceValues = Field(default_factory=ResourceValues)


class Ingress(_StrictModel):
    enabled: bool = False
    # Optional; required when ``enabled`` (cross-field rule).
    host: Annotated[str, Field(pattern=HOST_PATTERN, max_length=HOST_MAX_LENGTH)] = None
    tls: bool = True
    path: _HttpPath = "/"


class Probes(_StrictModel):
    path: _HttpPath = "/healthz"


class CiTest(_StrictModel):
    command: Annotated[str, Field(pattern=CI_TEST_COMMAND_PATTERN)] = ""


class Ci(_StrictModel):
    dockerfile: Annotated[str, Field(pattern=CI_DOCKERFILE_PATTERN)] = "Dockerfile"
    test: CiTest = Field(default_factory=CiTest)
    deploy_branch: Annotated[
        str, Field(alias="deployBranch", pattern=DEPLOY_BRANCH_PATTERN)
    ] = "main"


class Overrides(_StrictModel):
    # Free-form objects with string keys at the top level. Forbidden keys
    # (``secrets``, ``project``, ``destination``) are cross-field rules.
    helm: dict[str, Any] = Field(default_factory=dict)
    argocd: dict[str, Any] = Field(default_factory=dict)


class ServiceSpec(_StrictModel):
    version: Annotated[Literal[1], BeforeValidator(_require_int)]
    name: Annotated[
        str, Field(pattern=NAME_PATTERN, min_length=1, max_length=NAME_MAX_LENGTH)
    ]
    description: Annotated[str, Field(max_length=DESCRIPTION_MAX_LENGTH)] = ""
    image: Image
    port: Annotated[int, Field(ge=PORT_MIN, le=PORT_MAX)]
    replicas: Replicas = Field(default_factory=Replicas)
    resources: Resources = Field(default_factory=Resources)
    env: Annotated[
        dict[_EnvKey, str],
        Field(max_length=MAX_ENV_ENTRIES, json_schema_extra=_env_json_schema),
    ] = Field(default_factory=dict)
    # Key names only, never values (invariant 6, Requirement 20.1).
    secrets: list[_EnvKey] = Field(default_factory=list)
    ingress: Ingress = Field(default_factory=Ingress)
    probes: Probes = Field(default_factory=Probes)
    ci: Ci = Field(default_factory=Ci)
    overrides: Overrides = Field(default_factory=Overrides)


def to_data(spec: ServiceSpec) -> dict[str, Any]:
    """Return ``spec`` as plain data that validates again to an equal object.

    Dynamic defaults still stored as ``None`` are left out (Requirement 2.17).
    ``exclude_none`` does not reach into the free-form ``overrides`` objects,
    so ``null`` values there are kept.
    """
    return spec.model_dump(by_alias=True, exclude_none=True)
