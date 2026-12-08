"""Property 12 of design engine-cli: the ``latest`` tag warning.

For any valid input with a random or absent ``image.tag``, ``check`` returns
exactly one ``warning`` Issue at ``spec.image.tag`` when the tag is absent or
exactly ``latest``, and no ``warning`` at that path for any other tag.

The second test checks the same rule when one unrelated ``error`` is present,
because stage 4 reports the warning even when other errors exist (K-20).
"""

from __future__ import annotations

from hypothesis import given, note
from hypothesis import strategies as st

from platypus_cd.core.engine import check
from platypus_cd.core.issues import Issue, Level
from platypus_cd.core.spec import IMAGE_TAG_PATTERN
from strategies import Inputs, Mutation, profile_mutations, spec_mutations, valid_inputs

_PATH = "spec.image.tag"
_ABSENT = object()

# Valid tags close to ``latest``: Docker tags are case-sensitive, so none warn.
_NEAR_LATEST = (
    "Latest",
    "LATEST",
    "latesT",
    "latest-1",
    "latest.",
    "latest_",
    "latest0",
    "_latest",
    "latestlatest",
)
_TAG = st.one_of(
    st.just(_ABSENT),
    st.just("latest"),
    st.sampled_from(_NEAR_LATEST),
    st.from_regex(IMAGE_TAG_PATTERN, fullmatch=True),
)

# Mutations that leave ``image`` and ``image.tag`` alone, so the tag drawn by
# the test is the one stage 4 sees.
_UNRELATED: tuple[Mutation, ...] = (
    *(m for m in spec_mutations() if not m.name.startswith("image-")),
    *profile_mutations(),
)


def _with_tag(inputs: Inputs, tag: object) -> Inputs:
    image = dict(inputs.spec["image"])
    image.pop("tag", None)
    if tag is not _ABSENT:
        image["tag"] = tag
    spec = {**inputs.spec, "image": image}
    return Inputs(spec=spec, profile=inputs.profile, environment=inputs.environment)


def _warns(tag: object) -> bool:
    return tag is _ABSENT or tag == "latest"


def _tag_warnings(issues: tuple[Issue, ...]) -> list[Issue]:
    return [i for i in issues if i.level is Level.WARNING and i.path == _PATH]


def _assert_rule(issues: tuple[Issue, ...], tag: object) -> None:
    warnings = _tag_warnings(issues)
    if _warns(tag):
        assert len(warnings) == 1
        assert "latest" in warnings[0].message
        # ``latest`` is a valid tag: no error shares the warning's path.
        assert not [i for i in issues if i.level is Level.ERROR and i.path == _PATH]
    else:
        assert warnings == []


# Feature: engine-cli, Property 12: Peringatan tag `latest`
@given(base=valid_inputs(), tag=_TAG)
def test_p12_latest_warning(base: Inputs, tag: object) -> None:
    """**Validates: Requirements 4.1, 4.2, 4.3**"""
    inputs = _with_tag(base, tag)
    result = check(inputs.spec, inputs.profile, inputs.environment, [])

    assert [i for i in result.issues if i.level is Level.ERROR] == []
    _assert_rule(result.issues, tag)


# Feature: engine-cli, Property 12: Peringatan tag `latest`
@given(base=valid_inputs(), tag=_TAG, mutation=st.sampled_from(_UNRELATED))
def test_p12_latest_warning_alongside_errors(
    base: Inputs, tag: object, mutation: Mutation
) -> None:
    """**Validates: Requirements 4.1, 4.2, 4.3**"""
    inputs, path = mutation.apply(_with_tag(base, tag))
    note(f"mutation: {mutation.name} at {path}")
    result = check(inputs.spec, inputs.profile, inputs.environment, [])

    assert any(i.level is Level.ERROR for i in result.issues)
    _assert_rule(result.issues, tag)
