"""Property 2: one spec field violation gives exactly one error at its path.

Every mutation in ``spec_mutations()`` is applied to every generated input.
Drawing one mutation per example with ``st.sampled_from`` reached only about
18 of the 62 entries in 100 derandomized examples, so the catalog is walked
in full instead and all failing mutations are reported together.
"""

from __future__ import annotations

from hypothesis import given

from platypus_cd.core.engine import check
from platypus_cd.core.issues import Level
from platypus_cd.core.schema import spec_validator
from platypus_cd.core.spec_validation import validate_spec_structure
from strategies import Inputs, Mutation, spec_mutations, valid_inputs


def _problems(mutation: Mutation, inputs: Inputs) -> list[str]:
    mutated, path = mutation.apply(inputs)
    if not path.startswith("spec."):
        return [f"path {path!r} lacks the spec. prefix"]

    result = check(mutated.spec, mutated.profile, mutated.environment, ())
    errors = [issue for issue in result.issues if issue.level is Level.ERROR]
    problems = []
    if [issue.path for issue in errors] != [path]:
        problems.append(f"errors at {[i.path for i in errors]}, expected [{path!r}]")
    if any(not issue.message for issue in errors):
        problems.append("error with an empty message")
    if not (result.spec is None and result.profile is None):
        problems.append("check returned validated inputs despite an error")
    if result.environment is not None:
        problems.append("check returned an Environment despite an error")

    # Requirement 7.8: a violation found by jsonschema yields exactly one
    # Issue in stage 3, merged with the ServiceSpec finding for that field.
    if any(True for _ in spec_validator().iter_errors(mutated.spec)):
        structure, spec = validate_spec_structure(mutated.spec)
        found = [(i.level, i.path) for i in structure]
        if spec is not None or found != [(Level.ERROR, path)]:
            problems.append(f"stage 3 gave {found}, expected one error at {path!r}")
    return problems


# Feature: engine-cli, Property 2: Satu pelanggaran field spec menghasilkan tepat satu error di path-nya
@given(valid_inputs())
def test_one_spec_violation_gives_one_error_at_its_path(inputs: Inputs) -> None:
    """**Validates: Requirements 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 2.8, 2.9, 2.10,
    2.11, 2.12, 2.13, 2.14, 2.15, 2.19, 2.20, 7.8, 20.1**
    """
    wrong = {}
    for mutation in spec_mutations():
        problems = _problems(mutation, inputs)
        if problems:
            wrong[mutation.name] = problems
    assert wrong == {}
