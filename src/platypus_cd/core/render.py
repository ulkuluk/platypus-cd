"""Renderer: turn one versioned Template into Artefak text.

Pipeline (design engine-cli, Core: Renderer, steps 1-8; Requirements 9.1,
9.2, 9.5-9.8, 9.11):

1. Jinja2 ``ImmutableSandboxedEnvironment`` with ``StrictUndefined``,
   ``autoescape=False``, ``trim_blocks``, ``lstrip_blocks``, and
   ``finalize=yaml_scalar``.
2. The Template is compiled from ``Template.source`` only. Values from spec
   and profile enter through ``context`` and are never compiled, so Jinja2
   syntax inside a value stays text.
3. ``yaml_scalar`` turns every ``{{ ... }}`` result into one YAML scalar.
   Only ``str``, ``int``, and ``bool`` are accepted.
4. The Jinja2 output is loaded with ruamel.yaml round-trip
   (``preserve_quotes=True``), so blank lines and quote styles survive.
5. ``overrides`` are deep-merged at ``merge_at``. Override strings (keys and
   values) that are not safe as plain scalars become quoted ruamel scalar
   strings, chosen by the same oracle as ``yaml_scalar``.
6. The document is dumped with ``yamlio.make_yaml`` settings and prefixed with
   the version header built from ``Template.adapter`` and
   ``Template.version``. The result uses LF only and ends with exactly one
   ``\\n``.

Every failure in steps 1-6 is raised as ``TemplateRenderError``. The error
holds only the adapter name, the Template version, and the class name of the
underlying exception, never exception text, because that text can contain
input values (design engine-cli, Aturan pesan; K-18). The cause chain is
suppressed for the same reason.

Templates arrive as strings; loading them is the Adapter's job. Output is
collected in memory, so Core stays free of I/O.
"""

from __future__ import annotations

from collections.abc import Mapping, MutableMapping
from dataclasses import dataclass, field
from types import MappingProxyType

from jinja2 import StrictUndefined, Undefined
from jinja2.sandbox import ImmutableSandboxedEnvironment
from ruamel.yaml.scalarstring import (
    DoubleQuotedScalarString,
    SingleQuotedScalarString,
)

from platypus_cd.core.merge import deep_merge
from platypus_cd.core.yamlio import format_scalar, make_yaml, scalar_style

__all__ = [
    "CONSTANTS_NAME",
    "Template",
    "TemplateRenderError",
    "header_line",
    "render_yaml",
    "yaml_scalar",
]

#: Name under which ``Template.constants`` is visible inside the Template,
#: for example ``{{ constants.kaniko_image }}``.
CONSTANTS_NAME = "constants"


@dataclass(frozen=True)
class Template:
    """A versioned Jinja2 Template owned by one Adapter.

    ``adapter`` is the Adapter ``name`` (for example ``"helm"``) and
    ``version`` the Template version (for example ``"1.0.0"``); both appear in
    the Artefak header. ``constants`` are fixed values that belong to this
    Template version, such as image tags; they are read-only after
    construction.
    """

    adapter: str
    version: str
    source: str
    constants: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for name in ("adapter", "version", "source"):
            if not isinstance(getattr(self, name), str):
                raise TypeError(f"Template.{name} must be str")
        if not self.adapter or not self.version:
            raise ValueError("Template.adapter and Template.version must not be empty")
        if not isinstance(self.constants, Mapping):
            raise TypeError("Template.constants must be a Mapping")
        constants = dict(self.constants)
        if not all(
            isinstance(k, str) and isinstance(v, str) for k, v in constants.items()
        ):
            raise TypeError("Template.constants must map str to str")
        object.__setattr__(self, "constants", MappingProxyType(constants))

    @property
    def ref(self) -> str:
        """Return ``<adapter>@<version>``."""
        return f"{self.adapter}@{self.version}"


class TemplateRenderError(Exception):
    """Rendering a Template failed (Requirement 9.11).

    Carries the Adapter name, the Template version, and the class name of the
    underlying failure. ``str()`` gives ``<adapter>@<version> (<reason>)`` and
    never includes input values.
    """

    def __init__(self, adapter: str, version: str, reason: str) -> None:
        self.adapter = adapter
        self.version = version
        self.reason = reason
        super().__init__(f"{adapter}@{version} ({reason})")


class _ScalarTypeError(TypeError):
    """A ``{{ ... }}`` expression produced a type ``yaml_scalar`` rejects."""


def yaml_scalar(value: object) -> str:
    """Return ``value`` as the text of one YAML scalar.

    ``str`` uses the style from ``yamlio.scalar_style``; ``bool`` becomes
    ``true`` or ``false``; ``int`` becomes decimal. ``bool`` is checked before
    ``int`` because it is an ``int`` subclass. An undefined value raises the
    Jinja2 ``UndefinedError``; any other type raises ``TypeError``.
    """
    if isinstance(value, Undefined):
        # StrictUndefined raises UndefinedError on str().
        str(value)
        raise _ScalarTypeError("undefined value")  # pragma: no cover
    if isinstance(value, str):
        # str.__str__ drops subclass behaviour (e.g. StrEnum) and keeps text.
        return format_scalar(str.__str__(value))
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return int.__repr__(value)
    raise _ScalarTypeError("template expression must be str, int, or bool")


_ENV = ImmutableSandboxedEnvironment(
    undefined=StrictUndefined,
    autoescape=False,
    trim_blocks=True,
    lstrip_blocks=True,
    finalize=yaml_scalar,
    keep_trailing_newline=True,
)


def header_line(template: Template) -> str:
    """Return the version header line (without the line break)."""
    return (
        f"# Dihasilkan oleh template {template.adapter}@{template.version}. "
        "Ubah lewat spec, bukan manual."
    )


class _Collector:
    """Minimal write-only stream for ruamel.yaml dump."""

    def __init__(self) -> None:
        self._parts: list[bytes | str] = []

    def write(self, data: bytes | str) -> None:
        self._parts.append(data)

    def text(self) -> str:
        return "".join(
            p.decode("utf-8") if isinstance(p, bytes) else p for p in self._parts
        )


def _quote_strings(value: object) -> object:
    """Wrap override strings that are not safe as plain in quoted scalars."""
    if isinstance(value, str):
        text = str.__str__(value)
        style = scalar_style(text)
        if style == "single":
            return SingleQuotedScalarString(text)
        if style == "double":
            return DoubleQuotedScalarString(text)
        return text
    if isinstance(value, Mapping):
        return {_quote_strings(k): _quote_strings(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_quote_strings(v) for v in value]
    return value


def _merge_overrides(
    document: object, overrides: Mapping[str, object], merge_at: tuple[str, ...]
) -> MutableMapping[str, object]:
    if not isinstance(document, MutableMapping):
        raise _ScalarTypeError("template output must be a mapping")
    quoted = _quote_strings(overrides)
    assert isinstance(quoted, Mapping)
    if not merge_at:
        return deep_merge(document, quoted)
    parent: MutableMapping[str, object] = document
    for key in merge_at[:-1]:
        child = parent.get(key)
        if not isinstance(child, MutableMapping):
            raise KeyError("merge_at path not found in template output")
        parent = child
    target = parent.get(merge_at[-1])
    if not isinstance(target, MutableMapping):
        raise KeyError("merge_at path not found in template output")
    parent[merge_at[-1]] = deep_merge(target, quoted)
    return document


def _render(
    template: Template,
    context: Mapping[str, object],
    overrides: Mapping[str, object] | None,
    merge_at: tuple[str, ...],
) -> str:
    variables = dict(context)
    variables[CONSTANTS_NAME] = template.constants
    text = _ENV.from_string(template.source).render(variables)

    yaml = make_yaml()
    document = yaml.load(text)
    if overrides:
        document = _merge_overrides(document, overrides, merge_at)

    stream = _Collector()
    yaml.dump(document, stream)
    body = stream.text().rstrip("\n")
    if "\r" in body:
        raise ValueError("rendered text contains CR")
    return f"{header_line(template)}\n{body}\n"


def render_yaml(
    template: Template,
    context: Mapping[str, object],
    overrides: Mapping[str, object] | None = None,
    merge_at: tuple[str, ...] = (),
) -> str:
    """Render ``template`` with ``context`` into Artefak text.

    ``context`` values may be ``str``, ``int``, ``bool``, and nested mappings
    or lists of those; only ``str``, ``int``, and ``bool`` may reach a
    ``{{ ... }}`` output. The name ``constants`` is reserved for
    ``Template.constants``. ``overrides`` (for example ``spec.overrides.helm``)
    are deep-merged at ``merge_at``: ``()`` for the document root,
    ``("spec",)`` for an Argo ``Application``.

    Raises ``TemplateRenderError`` when evaluating, parsing, merging, or
    dumping fails, and ``ValueError`` when ``context`` uses the reserved name.
    """
    if CONSTANTS_NAME in context:
        raise ValueError(f"context must not define {CONSTANTS_NAME!r}")
    try:
        return _render(template, context, overrides, tuple(merge_at))
    except Exception as exc:  # noqa: BLE001 - every failure maps to one error
        raise TemplateRenderError(
            template.adapter, template.version, type(exc).__name__
        ) from None
