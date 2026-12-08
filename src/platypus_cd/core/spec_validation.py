"""Validator_Spec: checks a spec and a Profile before anything is rendered.

Design engine-cli (Core: Validator_Spec) splits validation into five stages.
This module holds stage 1 (Profile), stage 2 (Environment selection),
stage 3 (spec structure), stage 4 (``latest`` tag warning) and stage 5
(cross-field rules).

Stage 1, ``validate_profile``, always runs and reports every violation in one
pass (Requirement 5.3):

- the strict Pydantic model ``Profile`` (types without coercion, required
  fields, unknown fields, enum, pattern, length, entry count);
- Placeholder_Pola: ``gitops.values_path``, ``gitops.app_path``,
  ``environments[].namespace_pattern`` and
  ``environments[].secret_path_pattern`` may only use ``{service}`` and
  ``{env}`` (Requirement 6.14);
- unique ``environments[].name`` values, compared exactly (K-21).

Stage 2, ``select_environment``, runs only when stage 1 has no ``error``. A
missing Environment gives one Issue at ``profile.environments`` whose message
names the requested Environment and every name in the Profile (Requirement
6.3).

The substituted ``namespace_pattern`` must be a DNS-1123 label, but that needs
the service name from the spec, so it belongs to stage 5.

Pydantic errors are mapped from ``loc`` and ``type`` to a rule code; the
message comes from ``messages.py`` with parameters from the model (bounds,
pattern, allowed values). Pydantic's ``msg``, ``input`` and ``ctx['expected']``
are never used, because they can hold input values (K-18). Mapping:

==========================================  ====================================
Pydantic ``type``                           Rule
==========================================  ====================================
``string_type``, ``bool_type``,             ``TYPE`` with the JSON type name
``int_type``, ``float_type``,
``list_type``, ``model_type``,
``dict_type``, ``model_attributes_type``
``missing``                                 ``REQUIRED``
``extra_forbidden``                         ``UNKNOWN_FIELD``
``invalid_key``                             ``NON_STRING_KEY`` at the mapping
``literal_error``                           ``ENUM`` with the ``Literal`` values
``string_pattern_mismatch``                 ``PATTERN``
``string_too_short``, ``string_too_long``   ``LENGTH`` with the field bounds
``too_short``, ``too_long``                 ``ENTRY_COUNT`` with the bounds
``greater_than_equal``, ``less_than_equal`` ``RANGE`` with the field bounds
anything else                               ``INVALID_VALUE``
==========================================  ====================================

Two ``loc`` shapes are relocated against the model and the raw data. A dict
key error has ``loc`` ``(..., key, '[key]')`` and is reported at the key
(``spec.env.log_level``). A ``loc`` step that is not a string inside a
mapping (YAML ``5:``, ``true:``) becomes ``NON_STRING_KEY`` at the mapping,
because such a key has no path notation.

Each path gets at most one Issue. When several rules hit one path, the order
of K-14 decides: type, then required or unknown (or non-string key), then
enum, then pattern, then length, range or entry count, then the fallback. The
placeholder and uniqueness checks skip any field whose path, or an ancestor
path, already has a Pydantic error, so each bad field yields one Issue.

Stage 3, ``validate_spec_structure``, always runs. It collects every
jsonschema error from ``spec_validator().iter_errors`` and every Pydantic
error from ``ServiceSpec``, normalises both to ``(loc, rule, message)`` and
merges them with the same one-Issue-per-path rule (Requirement 7.3, 7.8).
jsonschema errors are mapped from ``validator``, the error path, and the
failing subschema (bounds, pattern, ``const``, ``type``); ``error.message``
and ``error.instance`` values never reach a message. Keywords that report on
the parent object are spread out (design, Validator_Spec point 4):

- ``required``: one ``loc`` per missing field;
- ``additionalProperties: false``: one ``loc`` per unknown key;
- ``propertyNames``: one ``loc`` per ``env`` key that breaks the pattern.

A missing required field whose type is a model with required fields is
reported at those fields instead, so a missing ``image`` yields
``spec.image.repository`` (Requirement 2.19). This applies to both sources.

Stage 5, ``validate_cross_field``, holds the rules of Requirement 3 plus the
substituted ``namespace_pattern`` (K-3). It works on the raw spec data and
the stage 3 Issues, because stage 3 returns no ``ServiceSpec`` once any field
fails. A rule is skipped when one of the fields it reads, or an ancestor of
such a field, already has a stage 3 ``error`` (K-14), so each bad field still
yields one Issue. Rules that need the Profile run only when stages 1 and 2
passed (a ``Profile`` and a ``SelectedEnvironment`` are given):

==============================  ==================================  ============
Rule                            Issue path                          Profile
==============================  ==================================  ============
``replicas.max >= min``         ``spec.replicas.max``               no
``limits >= requests``          ``spec.resources.limits.<field>``   for defaults
unique ``secrets``              ``spec.secrets`` (once)             no
``secrets`` not in ``env``      ``spec.secrets[i]``                 no
``ingress.host`` when enabled   ``spec.ingress.host``               no
``domain_suffix``               ``spec.ingress.host``               yes
forbidden ``overrides`` keys    ``spec.overrides.<section>.<key>``  no
namespace is a DNS-1123 label   ``profile.environments[i]           yes
                                .namespace_pattern``
==============================  ==================================  ============

``limits >= requests`` compares quantity magnitudes per field after taking
the missing side from ``Profile.defaults.resources`` (Requirement 3.2-3.4).
When both sides are set in the spec the Profile is not needed. The path stays
``spec.resources.limits.<field>`` and the message says which side came from
the Profile (K-17). A quantity whose exponent is outside the exact
``Decimal`` range (``parse_quantity`` raises ``ValueError``) is not compared,
so that field gets no Issue from this rule.

``with_replicas_default`` applies the dynamic default ``replicas.max = min``
(Requirement 2.18, 3.13). ``resources`` defaults are not written into the
spec; ``resolve.effective_resources`` computes them for the adapters.

``validate_inputs`` runs all five stages and merges their Issues; it is the
Validator_Spec entry point used by ``engine.check``.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from typing import Annotated, Literal, get_args, get_origin

from jsonschema.exceptions import ValidationError as SchemaError
from pydantic import BaseModel, ValidationError
from pydantic.fields import FieldInfo

from platypus_cd.core.issues import Issue, Level, format_path, normalize_issues
from platypus_cd.core.messages import Rule, message
from platypus_cd.core.profile import Profile, SelectedEnvironment
from platypus_cd.core.quantity import parse_quantity
from platypus_cd.core.resolve import substitute, unknown_placeholders
from platypus_cd.core.schema import spec_validator
from platypus_cd.core.spec import NAME_PATTERN, Ingress, Replicas, ServiceSpec

__all__ = [
    "NAMESPACE_MAX_LENGTH",
    "PROFILE_PATTERN_FIELDS",
    "run_profile_stages",
    "select_environment",
    "validate_cross_field",
    "validate_inputs",
    "validate_profile",
    "validate_spec_structure",
    "validate_spec_warnings",
    "with_replicas_default",
]

_PREFIX = "profile"
_SPEC_PREFIX = "spec"
_KEY_MARKER = "[key]"
_LATEST_TAG = "latest"

Loc = tuple[str | int, ...]

#: Profile fields that may hold Placeholder_Pola, as ``loc`` relative to the
#: Profile root (top-level) or to one ``environments`` entry (per entry).
PROFILE_PATTERN_FIELDS: tuple[tuple[str, ...], ...] = (
    ("gitops", "values_path"),
    ("gitops", "app_path"),
)
_ENVIRONMENT_PATTERN_FIELDS = ("namespace_pattern", "secret_path_pattern")

_JSON_TYPE_BY_ERROR = {
    "string_type": "string",
    "bool_type": "boolean",
    "int_type": "integer",
    "float_type": "number",
    "list_type": "array",
    "model_type": "object",
    "dict_type": "object",
    "model_attributes_type": "object",
}

# Lower number wins (K-14).
_PRIORITY = {
    Rule.TYPE: 0,
    Rule.REQUIRED: 1,
    Rule.UNKNOWN_FIELD: 1,
    Rule.NON_STRING_KEY: 1,
    Rule.ENUM: 2,
    Rule.PATTERN: 3,
    Rule.LENGTH: 4,
    Rule.RANGE: 4,
    Rule.ENTRY_COUNT: 4,
    Rule.UNKNOWN_PLACEHOLDER: 5,
    Rule.DUPLICATE_ENVIRONMENT: 5,
    Rule.INVALID_VALUE: 6,
}


def _error(path: str, text: str) -> Issue:
    return Issue(level=Level.ERROR, path=path, message=text)


# --- Model metadata ----------------------------------------------------------


def _is_model(annotation: object) -> bool:
    return isinstance(annotation, type) and issubclass(annotation, BaseModel)


def _unwrap(annotation: object) -> object:
    while get_origin(annotation) is Annotated:
        annotation = get_args(annotation)[0]
    return annotation


def _model_field(model: type[BaseModel], key: str) -> FieldInfo | None:
    """Look up a field by the key used in the input (alias, else name)."""
    for name, info in model.model_fields.items():
        if (info.alias if info.alias is not None else name) == key:
            return info
    return None


def _input_key(model: type[BaseModel], name: str) -> str:
    info = model.model_fields[name]
    return info.alias if info.alias is not None else name


def _field_info(loc: Loc, root: type[BaseModel] = Profile) -> FieldInfo | None:
    """Return the ``FieldInfo`` of the field of ``root`` at ``loc``, if any.

    ``loc`` must end at a model field; list indices step into the item type.
    """
    current: object = root
    info: FieldInfo | None = None
    for part in loc:
        current = _unwrap(current)
        if isinstance(part, str):
            if not _is_model(current):
                return None
            info = _model_field(current, part)  # type: ignore[arg-type]
            if info is None:
                return None
            current = info.annotation
        else:
            if get_origin(current) is not list:
                return None
            (current,) = get_args(current)
            info = None
    return info


def _annotation_at(loc: Loc, root: type[BaseModel]) -> object:
    """Return the type at ``loc`` below ``root``, stepping into models,
    dict values and list items; ``None`` when ``loc`` leaves the model."""
    current: object = root
    for part in loc:
        current = _unwrap(current)
        origin = get_origin(current)
        if _is_model(current):
            if not isinstance(part, str):
                return None
            info = _model_field(current, part)  # type: ignore[arg-type]
            if info is None:
                return None
            current = info.annotation
        elif origin is dict:
            current = get_args(current)[1]
        elif origin is list and isinstance(part, int):
            current = get_args(current)[0]
        else:
            return None
    return _unwrap(current)


def _constraint(info: FieldInfo | None, name: str) -> object:
    if info is None:
        return None
    for item in info.metadata:
        value = getattr(item, name, None)
        if value is not None:
            return value
    return None


def _int_or_none(value: object) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return None


def _bounds(info: FieldInfo | None, ctx: Mapping[str, object]) -> dict[str, int]:
    minimum = _int_or_none(_constraint(info, "min_length"))
    maximum = _int_or_none(_constraint(info, "max_length"))
    if minimum is None:
        minimum = _int_or_none(ctx.get("min_length"))
    if maximum is None:
        maximum = _int_or_none(ctx.get("max_length"))
    bounds: dict[str, int] = {}
    if minimum is not None:
        bounds["minimum"] = minimum
    if maximum is not None:
        bounds["maximum"] = maximum
    return bounds


def _range_bounds(info: FieldInfo | None, ctx: Mapping[str, object]) -> dict[str, int]:
    bounds: dict[str, int] = {}
    for key, name in (("minimum", "ge"), ("maximum", "le")):
        value = _int_or_none(_constraint(info, name))
        if value is None:
            value = _int_or_none(ctx.get(name))
        if value is not None:
            bounds[key] = value
    return bounds


# --- Pydantic error mapping --------------------------------------------------


def _map_error(
    error: Mapping[str, object], root: type[BaseModel] = Profile
) -> tuple[Loc, Rule, str]:
    """Map one Pydantic error of model ``root`` to ``(loc, rule, message)``.

    Only ``type``, ``loc`` and model metadata are read. ``ctx`` is read only
    for numeric bounds and the pattern, which come from the model.
    """
    kind = str(error.get("type", ""))
    raw_loc = error.get("loc", ())
    loc: Loc = tuple(raw_loc) if isinstance(raw_loc, tuple) else ()
    raw_ctx = error.get("ctx")
    ctx: Mapping[str, object] = raw_ctx if isinstance(raw_ctx, Mapping) else {}

    if kind in _JSON_TYPE_BY_ERROR:
        expected = _JSON_TYPE_BY_ERROR[kind]
        return loc, Rule.TYPE, message(Rule.TYPE, expected_type=expected)
    if kind == "missing":
        return loc, Rule.REQUIRED, message(Rule.REQUIRED)
    if kind == "extra_forbidden":
        return loc, Rule.UNKNOWN_FIELD, message(Rule.UNKNOWN_FIELD)
    if kind == "invalid_key":
        # The key itself is not a string, so the Issue points at the mapping.
        return loc[:-1], Rule.NON_STRING_KEY, message(Rule.NON_STRING_KEY)

    info = _field_info(loc, root)
    annotation = _unwrap(info.annotation) if info is not None else None
    if kind == "literal_error" and get_origin(annotation) is Literal:
        allowed = tuple(get_args(annotation))
        return loc, Rule.ENUM, message(Rule.ENUM, allowed=allowed)
    if kind == "string_pattern_mismatch":
        pattern = _constraint(info, "pattern")
        if not isinstance(pattern, str):
            pattern = ctx.get("pattern")
        if isinstance(pattern, str) and pattern:
            return loc, Rule.PATTERN, message(Rule.PATTERN, pattern=pattern)
    if kind in ("string_too_short", "string_too_long"):
        bounds = _bounds(info, ctx)
        if bounds:
            return loc, Rule.LENGTH, message(Rule.LENGTH, **bounds)
    if kind in ("too_short", "too_long"):
        bounds = _bounds(info, ctx)
        if bounds:
            return loc, Rule.ENTRY_COUNT, message(Rule.ENTRY_COUNT, **bounds)
    if kind in ("greater_than_equal", "less_than_equal"):
        bounds = _range_bounds(info, ctx)
        if bounds:
            return loc, Rule.RANGE, message(Rule.RANGE, **bounds)
    return loc, Rule.INVALID_VALUE, message(Rule.INVALID_VALUE)


def _relocate(
    found: tuple[Loc, Rule, str], root: type[BaseModel], data: object
) -> tuple[Loc, Rule, str]:
    """Fix the ``loc`` of a mapped error against the model and the raw data.

    - ``(..., key, '[key]')`` below a ``dict`` field is a key error and is
      reported at the key; a type error on the key itself is a non-string
      key and is reported at the mapping.
    - A ``loc`` step that is not a string inside a mapping is a non-string
      key; the Issue moves to the mapping with ``NON_STRING_KEY``.
    """
    loc, rule, text = found
    if (
        len(loc) >= 2
        and loc[-1] == _KEY_MARKER
        and get_origin(_annotation_at(loc[:-2], root)) is dict
    ):
        if rule is Rule.TYPE:
            # The key is not a string; Pydantic may show it as text (``None``).
            return loc[:-2], Rule.NON_STRING_KEY, message(Rule.NON_STRING_KEY)
        loc = loc[:-1]
    current = data
    for depth, part in enumerate(loc):
        if isinstance(current, Mapping):
            if not isinstance(part, str):
                return loc[:depth], Rule.NON_STRING_KEY, message(Rule.NON_STRING_KEY)
            if part not in current:
                if get_origin(_annotation_at(loc[:depth], root)) is dict:
                    # A dict key Pydantic turned into text (``None``, ``1.5``).
                    return (
                        loc[:depth],
                        Rule.NON_STRING_KEY,
                        message(Rule.NON_STRING_KEY),
                    )
                break
            current = current[part]
        elif (
            isinstance(current, list)
            and isinstance(part, int)
            and 0 <= part < len(current)
        ):
            current = current[part]
        else:
            break
    return loc, rule, text


def _required_locs(loc: Loc, root: type[BaseModel]) -> list[Loc]:
    """Spread a missing field over the required fields of its model type.

    A missing ``image`` becomes ``('image', 'repository')`` (Requirement
    2.19). Types without required fields keep ``loc``.
    """
    annotation = _annotation_at(loc, root)
    if not _is_model(annotation):
        return [loc]
    nested = [
        loc + (_input_key(annotation, name),)  # type: ignore[arg-type]
        for name, info in annotation.model_fields.items()  # type: ignore[union-attr]
        if info.is_required()
    ]
    if not nested:
        return [loc]
    return [out for child in nested for out in _required_locs(child, root)]


def _spread_required(
    found: Iterable[tuple[Loc, Rule, str]], root: type[BaseModel]
) -> list[tuple[Loc, Rule, str]]:
    out: list[tuple[Loc, Rule, str]] = []
    for loc, rule, text in found:
        if rule is Rule.REQUIRED:
            out.extend((child, rule, text) for child in _required_locs(loc, root))
        else:
            out.append((loc, rule, text))
    return out


def _model_errors[M: BaseModel](
    data: object, root: type[M] = Profile
) -> tuple[M | None, list[tuple[Loc, Rule, str]], set[Loc]]:
    """Validate ``root``; return the model object or the mapped errors.

    The third value holds every raw Pydantic ``loc``, used to skip fields
    that already failed.
    """
    try:
        return root.model_validate(data), [], set()
    except ValidationError as exc:
        errors = exc.errors(include_url=False, include_input=False)
    mapped = [_map_error(err, root) for err in errors]  # type: ignore[arg-type]
    failed = {tuple(err["loc"]) for err in errors}
    return None, mapped, failed


# --- jsonschema error mapping ------------------------------------------------

#: Bound keywords: ``keyword -> (rule, lower keyword, upper keyword)``.
_SCHEMA_BOUNDS = {
    "minLength": (Rule.LENGTH, "minLength", "maxLength"),
    "maxLength": (Rule.LENGTH, "minLength", "maxLength"),
    "minimum": (Rule.RANGE, "minimum", "maximum"),
    "maximum": (Rule.RANGE, "minimum", "maximum"),
    "minItems": (Rule.ENTRY_COUNT, "minItems", "maxItems"),
    "maxItems": (Rule.ENTRY_COUNT, "minItems", "maxItems"),
    "minProperties": (Rule.ENTRY_COUNT, "minProperties", "maxProperties"),
    "maxProperties": (Rule.ENTRY_COUNT, "minProperties", "maxProperties"),
}

_JSON_TYPE_NAMES = frozenset(_JSON_TYPE_BY_ERROR.values()) | {"null"}


def _allowed(values: object) -> tuple[str | int, ...] | None:
    if isinstance(values, str | bytes) or not isinstance(values, Sequence):
        return None
    items = tuple(values)
    if not items or any(
        isinstance(v, bool) or not isinstance(v, str | int) for v in items
    ):
        return None
    return items


def _schema_rule(keyword: str, schema: Mapping[str, object]) -> tuple[Rule, str]:
    """Rule and message for one jsonschema keyword, from the subschema only."""
    if keyword == "type":
        expected = schema.get("type")
        if isinstance(expected, str) and expected in _JSON_TYPE_NAMES:
            return Rule.TYPE, message(Rule.TYPE, expected_type=expected)
    elif keyword in ("const", "enum"):
        raw = (schema.get("const"),) if keyword == "const" else schema.get("enum")
        allowed = _allowed(raw)
        if allowed is not None:
            return Rule.ENUM, message(Rule.ENUM, allowed=allowed)
    elif keyword == "pattern":
        pattern = schema.get("pattern")
        if isinstance(pattern, str) and pattern:
            return Rule.PATTERN, message(Rule.PATTERN, pattern=pattern)
    elif keyword in _SCHEMA_BOUNDS:
        rule, low, high = _SCHEMA_BOUNDS[keyword]
        bounds: dict[str, int] = {}
        for key, name in (("minimum", low), ("maximum", high)):
            value = _int_or_none(schema.get(name))
            if value is not None:
                bounds[key] = value
        if bounds:
            return rule, message(rule, **bounds)
    return Rule.INVALID_VALUE, message(Rule.INVALID_VALUE)


_MISSING = object()


def _value_at(data: object, loc: Loc) -> object:
    """Return the raw value at ``loc``, or a sentinel when it is not there."""
    current = data
    for part in loc:
        in_mapping = isinstance(current, Mapping) and part in current
        in_list = (
            isinstance(current, list)
            and isinstance(part, int)
            and 0 <= part < len(current)
        )
        if not (in_mapping or in_list):
            return _MISSING
        current = current[part]  # type: ignore[index]
    return current


def _map_schema_error(error: SchemaError, data: object) -> list[tuple[Loc, Rule, str]]:
    """Map one jsonschema error on ``data`` to ``(loc, rule, message)`` entries.

    Reads ``validator``, ``validator_value``, the error path, the schema
    path and the failing subschema. ``instance`` is read only to find the
    missing, unknown or offending keys; ``error.message`` is never read.
    """
    loc: Loc = tuple(error.absolute_path)
    keyword = str(error.validator)
    schema = error.schema if isinstance(error.schema, Mapping) else {}
    instance = error.instance
    schema_path = tuple(error.absolute_schema_path)
    non_string = (loc, Rule.NON_STRING_KEY, message(Rule.NON_STRING_KEY))

    if len(schema_path) >= 2 and schema_path[-2] == "propertyNames":
        # Reported on the mapping with the key as instance: move to the key.
        if not isinstance(instance, str):
            return [non_string]
        loc = (*loc, instance)
    elif _value_at(data, loc) is not instance:
        # jsonschema does not extend the path for a ``None`` key, so the
        # error lands on the mapping that holds that key.
        return [non_string]
    elif keyword == "required":
        if not isinstance(instance, Mapping):
            return []
        names = error.validator_value if isinstance(error.validator_value, list) else []
        missing = [n for n in names if isinstance(n, str) and n not in instance]
        text = message(Rule.REQUIRED)
        return [((*loc, name), Rule.REQUIRED, text) for name in missing]
    elif keyword == "additionalProperties" and error.validator_value is False:
        if not isinstance(instance, Mapping):
            return []
        known = schema.get("properties")
        known = known if isinstance(known, Mapping) else {}
        text = message(Rule.UNKNOWN_FIELD)
        out: list[tuple[Loc, Rule, str]] = []
        for key in instance:
            if not isinstance(key, str):
                out.append(non_string)
            elif key not in known:
                out.append(((*loc, key), Rule.UNKNOWN_FIELD, text))
        return out
    rule, text = _schema_rule(keyword, schema)
    return [(loc, rule, text)]


# --- Raw-data checks ---------------------------------------------------------


def _has_failed(loc: Loc, failed: set[Loc]) -> bool:
    """True when ``loc`` or one of its ancestors has a Pydantic error."""
    return any(loc[:n] in failed for n in range(len(loc) + 1))


def _environment_entries(data: Mapping[str, object]) -> list[tuple[int, Mapping]]:
    environments = data.get("environments")
    if not isinstance(environments, list):
        return []
    return [(i, e) for i, e in enumerate(environments) if isinstance(e, Mapping)]


def _pattern_candidates(data: Mapping[str, object]) -> list[tuple[Loc, object]]:
    found: list[tuple[Loc, object]] = []
    for section, key in PROFILE_PATTERN_FIELDS:
        block = data.get(section)
        if isinstance(block, Mapping) and key in block:
            found.append(((section, key), block[key]))
    for index, entry in _environment_entries(data):
        for key in _ENVIRONMENT_PATTERN_FIELDS:
            if key in entry:
                found.append((("environments", index, key), entry[key]))
    return found


def _placeholder_errors(
    data: Mapping[str, object], failed: set[Loc]
) -> list[tuple[Loc, Rule, str]]:
    out: list[tuple[Loc, Rule, str]] = []
    for loc, value in _pattern_candidates(data):
        if not isinstance(value, str) or _has_failed(loc, failed):
            continue
        if unknown_placeholders(value):
            out.append(
                (loc, Rule.UNKNOWN_PLACEHOLDER, message(Rule.UNKNOWN_PLACEHOLDER))
            )
    return out


def _duplicate_environment_errors(
    data: Mapping[str, object], failed: set[Loc]
) -> list[tuple[Loc, Rule, str]]:
    """One Issue at ``profile.environments`` however often a name repeats.

    Same rule as duplicate ``secrets`` names (K-14): one Issue at the list.
    """
    list_loc: Loc = ("environments",)
    if _has_failed(list_loc, failed):
        return []
    seen: set[str] = set()
    for index, entry in _environment_entries(data):
        name = entry.get("name")
        if not isinstance(name, str) or _has_failed(
            ("environments", index, "name"), failed
        ):
            continue
        if name in seen:
            text = message(Rule.DUPLICATE_ENVIRONMENT)
            return [(list_loc, Rule.DUPLICATE_ENVIRONMENT, text)]
        seen.add(name)
    return []


def _one_per_path(
    found: Sequence[tuple[Loc, Rule, str]], prefix: str = _PREFIX
) -> list[Issue]:
    best: dict[str, tuple[int, str]] = {}
    for loc, rule, text in found:
        path = format_path(prefix, loc)
        candidate = (_PRIORITY[rule], text)
        if path not in best or candidate < best[path]:
            best[path] = candidate
    return [_error(path, text) for path, (_prio, text) in best.items()]


# --- Public stages -----------------------------------------------------------


def validate_profile(
    profile_data: Mapping[str, object],
) -> tuple[tuple[Issue, ...], Profile | None]:
    """Stage 1: validate the Profile.

    Returns the sorted Issues and the ``Profile``. The ``Profile`` is ``None``
    whenever there is an Issue ``error``, so later stages that need the
    Profile do not run on a Profile that broke a stage 1 rule.
    """
    profile, found, failed = _model_errors(profile_data)
    if isinstance(profile_data, Mapping):
        found.extend(_placeholder_errors(profile_data, failed))
        found.extend(_duplicate_environment_errors(profile_data, failed))
    issues = normalize_issues(_one_per_path(found))
    if issues:
        return issues, None
    return issues, profile


def select_environment(
    profile: Profile, environment: str
) -> tuple[tuple[Issue, ...], SelectedEnvironment | None]:
    """Stage 2: find ``environment`` in ``profile.environments`` (exact match).

    Call only with a Profile from a stage 1 run without errors. A missing
    name yields one Issue at ``profile.environments`` whose message names the
    requested Environment and every Environment in the Profile, in Profile
    order (Requirement 6.3).
    """
    if not isinstance(environment, str):
        raise TypeError("environment must be str")
    for index, env in enumerate(profile.environments):
        if env.name == environment:
            return (), SelectedEnvironment(index=index, env=env)
    text = message(
        Rule.ENVIRONMENT_NOT_FOUND,
        environment=environment,
        environments=tuple(env.name for env in profile.environments),
    )
    return (_error(format_path(_PREFIX, ("environments",)), text),), None


def run_profile_stages(
    profile_data: Mapping[str, object], environment: str
) -> tuple[tuple[Issue, ...], Profile | None, SelectedEnvironment | None]:
    """Run stage 1, then stage 2 only when stage 1 has no ``error``."""
    issues, profile = validate_profile(profile_data)
    if profile is None:
        return issues, None, None
    env_issues, selected = select_environment(profile, environment)
    if selected is None:
        return normalize_issues((*issues, *env_issues)), None, None
    return issues, profile, selected


def validate_spec_structure(
    spec_data: Mapping[str, object],
) -> tuple[tuple[Issue, ...], ServiceSpec | None]:
    """Stage 3: validate the spec against Skema_Spec and ``ServiceSpec``.

    Both validators always run on the same raw data. Their errors are merged
    so each path has at most one Issue, chosen by the K-14 order. Messages
    come only from ``messages.py``; no input value is copied into them
    (Requirement 20.4, K-18).

    Returns the sorted Issues and the ``ServiceSpec``. The ``ServiceSpec`` is
    ``None`` whenever there is an Issue ``error``.
    """
    found = [
        _relocate(entry, ServiceSpec, spec_data)
        for error in spec_validator().iter_errors(spec_data)
        for entry in _map_schema_error(error, spec_data)
    ]
    spec, model_found, _failed = _model_errors(spec_data, ServiceSpec)
    found.extend(_relocate(entry, ServiceSpec, spec_data) for entry in model_found)
    found = _spread_required(found, ServiceSpec)
    issues = normalize_issues(_one_per_path(found, _SPEC_PREFIX))
    if issues:
        return issues, None
    return issues, spec


def validate_spec_warnings(spec_data: object) -> tuple[Issue, ...]:
    """Stage 4: warn about the mutable image tag ``latest`` (K-20).

    Works on the raw spec data, so the warning is reported even when stage 3
    has ``error`` Issues. It runs only when the spec root and ``image`` are
    mappings and ``image.tag`` is absent or a string. An absent tag takes the
    default ``latest`` (Requirement 4.2). The match is exact and
    case-sensitive, because Docker tags are: ``Latest`` is another tag
    (Requirement 4.3).

    The warning and a stage 3 ``error`` never share ``spec.image.tag``: the
    only string that warns, ``latest``, matches the tag pattern, and an
    absent tag is not required.
    """
    if not isinstance(spec_data, Mapping):
        return ()
    image = spec_data.get("image")
    if not isinstance(image, Mapping):
        return ()
    tag = image.get("tag", _MISSING)
    if tag is not _MISSING and not (isinstance(tag, str) and tag == _LATEST_TAG):
        return ()
    issue = Issue(
        level=Level.WARNING,
        path=format_path(_SPEC_PREFIX, ("image", "tag")),
        message=message(Rule.LATEST_TAG),
    )
    return (issue,)


# --- Stage 5: cross-field rules ----------------------------------------------

#: Kubernetes namespace names are DNS-1123 labels of at most 63 characters
#: (K-21).
NAMESPACE_MAX_LENGTH = 63
_DNS_LABEL_RE = re.compile(NAME_PATTERN)

#: Top-level keys rejected in each ``overrides`` section (Requirement 3.10 to
#: 3.12). Nested keys with these names are allowed (K-19).
_FORBIDDEN_OVERRIDE_KEYS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("helm", ("secrets",)),
    ("argocd", ("project", "destination")),
)
_RESOURCE_FIELDS = ("cpu", "memory")

_DEFAULT_REPLICAS_MIN: int = Replicas.model_fields["min"].default
_DEFAULT_INGRESS_ENABLED: bool = Ingress.model_fields["enabled"].default


class _Failed:
    """Paths with a stage 3 ``error``, used to skip rules (K-14)."""

    def __init__(self, issues: Iterable[Issue]) -> None:
        self._paths = frozenset(i.path for i in issues if i.level is Level.ERROR)

    def hit(self, *locs: Loc) -> bool:
        """True when a ``loc`` below ``spec``, or an ancestor, has failed."""
        return any(
            format_path(_SPEC_PREFIX, loc[:n]) in self._paths
            for loc in locs
            for n in range(len(loc) + 1)
        )


def _spec_error(loc: Loc, text: str) -> Issue:
    return _error(format_path(_SPEC_PREFIX, loc), text)


def _plain_int(value: object) -> bool:
    return type(value) is int


def _replicas_issues(data: Mapping[str, object], failed: _Failed) -> list[Issue]:
    """``replicas.max >= replicas.min`` after the defaults (Requirement 3.1)."""
    min_loc: Loc = ("replicas", "min")
    max_loc: Loc = ("replicas", "max")
    if failed.hit(min_loc, max_loc):
        return []
    maximum = _value_at(data, max_loc)
    if maximum is _MISSING:
        # The dynamic default equals ``min`` (Requirement 3.13).
        return []
    minimum = _value_at(data, min_loc)
    if minimum is _MISSING:
        minimum = _DEFAULT_REPLICAS_MIN
    if not (_plain_int(minimum) and _plain_int(maximum)):
        return []
    if maximum < minimum:  # type: ignore[operator]
        return [_spec_error(max_loc, message(Rule.REPLICAS_MAX_BELOW_MIN))]
    return []


def _effective_quantity(
    data: Mapping[str, object], section: str, field: str, profile: Profile | None
) -> tuple[str | None, bool]:
    """Return ``(quantity, from_profile)``; ``None`` when it is unknown."""
    value = _value_at(data, ("resources", section, field))
    if isinstance(value, str):
        return value, False
    if value is _MISSING and profile is not None:
        values = getattr(profile.defaults.resources, section)
        return getattr(values, field), True
    return None, False


def _resource_issues(
    data: Mapping[str, object], failed: _Failed, profile: Profile | None
) -> list[Issue]:
    """``limits >= requests`` per field by magnitude (Requirement 3.2-3.4)."""
    out: list[Issue] = []
    for field in _RESOURCE_FIELDS:
        limit_loc: Loc = ("resources", "limits", field)
        if failed.hit(("resources", "requests", field), limit_loc):
            continue
        request, request_from_profile = _effective_quantity(
            data, "requests", field, profile
        )
        limit, limit_from_profile = _effective_quantity(data, "limits", field, profile)
        if request is None or limit is None:
            continue
        try:
            below = parse_quantity(limit) < parse_quantity(request)
        except ValueError:
            # Exponent outside the exact Decimal range: not compared.
            continue
        if below:
            text = message(
                Rule.LIMIT_BELOW_REQUEST,
                limit_from_profile=limit_from_profile,
                request_from_profile=request_from_profile,
            )
            out.append(_spec_error(limit_loc, text))
    return out


def _secret_issues(data: Mapping[str, object], failed: _Failed) -> list[Issue]:
    """Unique ``secrets`` and no ``secrets`` name in ``env`` (Req 3.5, 3.6)."""
    secrets = _value_at(data, ("secrets",))
    if failed.hit(("secrets",)) or not isinstance(secrets, list):
        return []
    names = [
        (index, name)
        for index, name in enumerate(secrets)
        if isinstance(name, str) and not failed.hit(("secrets", index))
    ]
    out: list[Issue] = []
    if len({name for _index, name in names}) < len(names):
        # One Issue however often a name repeats (K-14).
        out.append(_spec_error(("secrets",), message(Rule.DUPLICATE_SECRET)))
    env = _value_at(data, ("env",))
    if isinstance(env, Mapping) and not failed.hit(("env",)):
        text = message(Rule.SECRET_COLLIDES_ENV)
        out.extend(
            _spec_error(("secrets", index), text)
            for index, name in names
            if name in env and not failed.hit(("env", name))
        )
    return out


def _ingress_issues(
    data: Mapping[str, object],
    failed: _Failed,
    profile: Profile | None,
    environment: SelectedEnvironment | None,
) -> list[Issue]:
    """Host required when enabled (3.7); ``domain_suffix`` (3.8, 3.9, K-19)."""
    host_loc: Loc = ("ingress", "host")
    enabled_loc: Loc = ("ingress", "enabled")
    if failed.hit(host_loc):
        return []
    host = _value_at(data, host_loc)
    if host is _MISSING or host == "":
        if failed.hit(enabled_loc):
            return []
        enabled = _value_at(data, enabled_loc)
        if enabled is _MISSING:
            enabled = _DEFAULT_INGRESS_ENABLED
        if enabled is True:
            return [_spec_error(host_loc, message(Rule.INGRESS_HOST_REQUIRED))]
        return []
    if profile is None or environment is None or not profile.enforce_domain_suffix:
        return []
    if not isinstance(host, str):
        return []
    suffix = environment.env.domain_suffix
    if host == suffix or host.endswith("." + suffix):
        return []
    return [_spec_error(host_loc, message(Rule.DOMAIN_SUFFIX))]


def _override_issues(data: Mapping[str, object], failed: _Failed) -> list[Issue]:
    """Forbidden top-level keys in ``overrides`` (Requirement 3.10-3.12)."""
    out: list[Issue] = []
    for section, keys in _FORBIDDEN_OVERRIDE_KEYS:
        block = _value_at(data, ("overrides", section))
        if failed.hit(("overrides", section)) or not isinstance(block, Mapping):
            continue
        text = message(Rule.FORBIDDEN_OVERRIDE_KEY, section=section)
        out.extend(
            _spec_error(("overrides", section, key), text)
            for key in keys
            if key in block
        )
    return out


def _namespace_issues(
    data: Mapping[str, object],
    failed: _Failed,
    environment: SelectedEnvironment | None,
) -> list[Issue]:
    """Substituted ``namespace_pattern`` is a DNS-1123 label (K-21)."""
    name = _value_at(data, ("name",))
    if environment is None or failed.hit(("name",)) or not isinstance(name, str):
        return []
    env = environment.env
    namespace = substitute(env.namespace_pattern, name, env.name)
    if len(namespace) <= NAMESPACE_MAX_LENGTH and _DNS_LABEL_RE.fullmatch(namespace):
        return []
    loc: Loc = ("environments", environment.index, "namespace_pattern")
    text = message(Rule.NAMESPACE_NOT_DNS_LABEL, maximum=NAMESPACE_MAX_LENGTH)
    return [_error(format_path(_PREFIX, loc), text)]


def validate_cross_field(
    spec_data: object,
    structure_issues: Iterable[Issue],
    profile: Profile | None = None,
    environment: SelectedEnvironment | None = None,
) -> tuple[Issue, ...]:
    """Stage 5: cross-field rules and rules that need the Profile.

    ``structure_issues`` are the Issues of stage 3 for the same
    ``spec_data``; a rule is skipped when a field it reads, or an ancestor,
    has an ``error`` there (K-14). ``profile`` and ``environment`` come from
    ``run_profile_stages``; pass ``None`` when stage 1 or 2 failed, and the
    rules that need the Profile are skipped. Messages come only from
    ``messages.py`` and never hold input values (K-18).

    Returns the sorted ``error`` Issues.
    """
    if not isinstance(spec_data, Mapping):
        return ()
    if profile is None or environment is None:
        profile, environment = None, None
    failed = _Failed(structure_issues)
    issues = [
        *_replicas_issues(spec_data, failed),
        *_resource_issues(spec_data, failed, profile),
        *_secret_issues(spec_data, failed),
        *_ingress_issues(spec_data, failed, profile, environment),
        *_override_issues(spec_data, failed),
        *_namespace_issues(spec_data, failed, environment),
    ]
    return normalize_issues(issues)


def with_replicas_default(spec: ServiceSpec) -> ServiceSpec:
    """Return ``spec`` with ``replicas.max`` set to ``replicas.min`` if unset.

    Applies the dynamic default of Requirement 2.18 and 3.13 after
    validation. ``spec`` itself is not changed.
    """
    if spec.replicas.max is not None:
        return spec
    replicas = spec.replicas.model_copy(update={"max": spec.replicas.min})
    return spec.model_copy(update={"replicas": replicas})


# --- All five stages ---------------------------------------------------------


def validate_inputs(
    spec_data: Mapping[str, object],
    profile_data: Mapping[str, object],
    environment: str,
) -> tuple[
    tuple[Issue, ...],
    ServiceSpec | None,
    Profile | None,
    SelectedEnvironment | None,
]:
    """Run the five Validator_Spec stages and merge their Issues.

    Every stage runs as far as its own run condition allows, so one call
    reports every violation (Requirement 5.3). Stages 1 and 2 are chained by
    ``run_profile_stages``; stages 3 and 4 always run; stage 5 skips rules
    whose fields failed stage 3 and rules that need a Profile when stage 1
    or 2 failed.

    Returns the sorted Issues, then the ``ServiceSpec`` with the dynamic
    ``replicas.max`` default applied, the ``Profile`` and the
    ``SelectedEnvironment``. The three objects are all ``None`` whenever any
    Issue is an ``error``, so no caller can render from inputs that broke a
    rule.
    """
    profile_issues, profile, selected = run_profile_stages(profile_data, environment)
    structure_issues, spec = validate_spec_structure(spec_data)
    warning_issues = validate_spec_warnings(spec_data)
    cross_issues = validate_cross_field(spec_data, structure_issues, profile, selected)
    issues = normalize_issues(
        (*profile_issues, *structure_issues, *warning_issues, *cross_issues)
    )
    if (
        spec is None
        or profile is None
        or selected is None
        or any(i.level is Level.ERROR for i in issues)
    ):
        return issues, None, None, None
    return issues, with_replicas_default(spec), profile, selected
