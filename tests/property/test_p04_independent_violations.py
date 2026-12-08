"""Property 4: independent violations are reported together.

Design engine-cli, Correctness Properties: for any valid input and any set of
k spec or Profile mutations on different paths that do not depend on each
other, one ``check`` call returns exactly k ``error`` Issues whose k distinct
paths equal the mutation paths.

**Validates: Requirements 5.2, 5.3**

Design does not spell out "do not depend on each other". This test uses the
following definition, decided per input before any validator runs:

- The *writes* of a mutation are the deepest locations where its output
  differs from the valid input (lists and maps with non-string keys count as
  one location).
- The *reads* of a mutation are its writes, its expected Issue path, and the
  extra locations in ``_SPEC_READS``/``_PROFILE_READS``: data the mutation
  reads to build its change and data the broken rule reads. A rule that needs
  a Profile without stage 1 and 2 errors reads the whole ``profile``.
- Two locations overlap when they are equal or one is an ancestor of the
  other.
- Mutations ``a`` and ``b`` are independent when their expected paths do not
  overlap, the writes of ``a`` overlap no read of ``b``, and the writes of
  ``b`` overlap no read of ``a``.

This covers the known suppression rules: one Issue per path (K-14), stage 5
rules skipped when a field they read failed stage 3, stage 2 and the
Profile-dependent stage 5 rules skipped when stage 1 fails, and one mutation
overwriting another's field.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from hypothesis import given, note
from hypothesis import strategies as st

from platypus_cd.core.engine import check
from platypus_cd.core.issues import Level, format_path
from strategies import Inputs, Mutation, profile_mutations, spec_mutations, valid_inputs

_MAX_MUTATIONS = 4

# Extra reads per mutation name, beyond what the mutation writes.
_SPEC_READS: dict[str, frozenset[str]] = {
    # ``_fresh_key`` looks at both ``env`` and ``secrets``.
    "env-value-type": frozenset({"spec.secrets"}),
    "env-too-many": frozenset({"spec.secrets"}),
    "secrets-duplicate": frozenset({"spec.env"}),
    # Rule 3.6 reads ``env`` and is skipped when ``env`` failed.
    "secrets-collide-env": frozenset({"spec.env", "spec.secrets"}),
    "replicas-max-below-min": frozenset({"spec.replicas.min", "spec.replicas.max"}),
    "resources-limit-below-request": frozenset(
        {"spec.resources.requests.cpu", "spec.resources.limits.cpu"}
    ),
    "ingress-host-required": frozenset({"spec.ingress.host", "spec.ingress.enabled"}),
    # The domain_suffix rule needs a Profile without stage 1 and 2 errors.
    "ingress-domain-suffix": frozenset({"spec.ingress.host", "profile"}),
    "overrides-helm-secrets": frozenset({"spec.overrides.helm"}),
    "overrides-argocd-project": frozenset({"spec.overrides.argocd"}),
    "overrides-argocd-destination": frozenset({"spec.overrides.argocd"}),
}
_PROFILE_READS: dict[str, frozenset[str]] = {
    # The substituted namespace rule (K-21) runs in stage 5: it needs a
    # Profile without stage 1 and 2 errors and a valid ``spec.name``.
    "environment-namespace-not-label": frozenset({"profile", "spec.name"}),
    "environment-namespace-too-long": frozenset({"profile", "spec.name"}),
}

_CATALOG: tuple[tuple[Mutation, frozenset[str]], ...] = (
    *((m, _SPEC_READS.get(m.name, frozenset())) for m in spec_mutations()),
    *((m, _PROFILE_READS.get(m.name, frozenset())) for m in profile_mutations()),
)


def _same(a: object, b: object) -> bool:
    """Equality that also compares types, so ``True`` differs from ``1``."""
    if type(a) is not type(b):
        return False
    if isinstance(a, list):
        return len(a) == len(b) and all(map(_same, a, b))  # type: ignore[arg-type]
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_same(a[k], b[k]) for k in a)  # type: ignore[index]
    return a == b


def _str_keyed(value: object) -> bool:
    return isinstance(value, Mapping) and all(isinstance(k, str) for k in value)


_MISSING = object()


def _writes(prefix: str, before: object, after: object) -> set[str]:
    """Deepest locations where ``after`` differs from ``before``."""
    out: set[str] = set()

    def walk(loc: tuple[str, ...], old: object, new: object) -> None:
        if _same(old, new):
            return
        if _str_keyed(old) and _str_keyed(new):
            for key in {*old, *new}:  # type: ignore[misc]
                walk(
                    (*loc, key),
                    old.get(key, _MISSING),  # type: ignore[union-attr]
                    new.get(key, _MISSING),  # type: ignore[union-attr]
                )
            return
        out.add(format_path(prefix, loc))

    walk((), before, after)
    return out


def _overlap(a: str, b: str) -> bool:
    def ancestor(x: str, y: str) -> bool:
        return y == x or y.startswith((x + ".", x + "["))

    return ancestor(a, b) or ancestor(b, a)


def _any_overlap(xs: Iterable[str], ys: Iterable[str]) -> bool:
    ys = tuple(ys)
    return any(_overlap(x, y) for x in xs for y in ys)


class _Footprint:
    def __init__(self, mutation: Mutation, extra_reads: frozenset[str], base: Inputs):
        new, path = mutation.apply(base)
        self.mutation = mutation
        self.path = path
        self.writes = _writes("spec", base.spec, new.spec) | _writes(
            "profile", base.profile, new.profile
        )
        self.reads = self.writes | extra_reads | {path}

    def independent_of(self, other: _Footprint) -> bool:
        return not (
            _overlap(self.path, other.path)
            or _any_overlap(self.writes, other.reads)
            or _any_overlap(other.writes, self.reads)
        )


@given(base=valid_inputs(), data=st.data())
def test_p04_independent_violations_reported_together(
    base: Inputs, data: st.DataObject
) -> None:
    # A mutation that changes nothing cannot break a rule; Property 2 and 3
    # cover the single mutations themselves.
    candidates = [
        fp for fp in (_Footprint(m, r, base) for m, r in _CATALOG) if fp.writes
    ]
    k = data.draw(st.integers(1, _MAX_MUTATIONS), label="k")
    chosen: list[_Footprint] = []
    for _ in range(k):
        pool = [c for c in candidates if all(c.independent_of(p) for p in chosen)]
        if not pool:
            break
        chosen.append(data.draw(st.sampled_from(pool), label="mutation"))
    note(f"mutations: {[fp.mutation.name for fp in chosen]}")

    inputs = base
    for fp in chosen:
        inputs, path = fp.mutation.apply(inputs)
        # Independence also means the earlier mutations do not move this one.
        assert path == fp.path

    result = check(inputs.spec, inputs.profile, inputs.environment, [])
    errors = [i.path for i in result.issues if i.level is Level.ERROR]
    expected = sorted(fp.path for fp in chosen)

    assert len(errors) == len(chosen)
    assert sorted(errors) == expected
    assert len(set(errors)) == len(chosen)
