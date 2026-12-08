"""Deep merge for ``overrides.helm`` and ``overrides.argocd``.

Semantics follow design engine-cli K-2 and K-30 (Requirements 10.16, 11.11):

- When both values at the same path are maps, they are merged key by key,
  recursively.
- Otherwise the override value replaces the base value. This includes lists
  (replaced wholesale, never concatenated or merged by element) and ``None``
  (which becomes ``null``; it does not delete the key).
- Keys missing from the base are appended at the end of the map on their
  level, in override order. Existing keys keep their position.

A "map" is any ``collections.abc.Mapping``. The result keeps the mapping type
of the base: a ruamel.yaml ``CommentedMap`` stays a ``CommentedMap`` with its
key order and comments, so the renderer can merge into a round-trip document.
Neither input is mutated, and the result shares no mutable sub-object with
either input.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping, MutableMapping

__all__ = ["deep_merge"]


def deep_merge(
    base: Mapping[str, object], override: Mapping[str, object]
) -> MutableMapping[str, object]:
    """Return ``base`` deep-merged with ``override``.

    Raises ``TypeError`` if ``base`` or ``override`` is not a ``Mapping``.
    """
    if not isinstance(base, Mapping):
        raise TypeError("base must be a Mapping")
    if not isinstance(override, Mapping):
        raise TypeError("override must be a Mapping")
    result = _mutable(copy.deepcopy(base))
    _merge_into(result, override)
    return result


def _mutable(value: Mapping[str, object]) -> MutableMapping[str, object]:
    # A read-only Mapping cannot take new keys, so it becomes a dict with the
    # same key order.
    if isinstance(value, MutableMapping):
        return value
    return dict(value)


def _merge_into(
    target: MutableMapping[str, object], override: Mapping[str, object]
) -> None:
    # ``target`` is already a private deep copy, so it is updated in place.
    for key, value in override.items():
        current = target.get(key)
        if isinstance(current, Mapping) and isinstance(value, Mapping):
            merged = _mutable(current)
            _merge_into(merged, value)
            if merged is not current:
                target[key] = merged
        else:
            target[key] = copy.deepcopy(value)
