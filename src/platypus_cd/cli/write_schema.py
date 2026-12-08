"""Write Skema_Spec to a file; used by the ``make schema`` target.

Usage: ``python -m platypus_cd.cli.write_schema schemas/service-v1.json``

The bytes come from ``spec_json_schema_bytes()`` and are written with
``Path.write_bytes``, so no shell redirect can change the encoding or the
line endings (design engine-cli, Makefile target ``schema``). A relative
path is resolved against the current directory, which is the repo root when
run through ``make``.
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path

from platypus_cd.core.schema import spec_json_schema_bytes

__all__ = ["main", "write_schema"]

_USAGE = "usage: python -m platypus_cd.cli.write_schema <output-path>"


def write_schema(path: Path) -> None:
    """Write Skema_Spec bytes to ``path``, creating parent folders as needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(spec_json_schema_bytes())


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1:
        print(_USAGE, file=sys.stderr)
        return 2
    write_schema(Path(args[0]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
