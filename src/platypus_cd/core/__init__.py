"""Core engine: spec, profile, renderer, and adapter contract. No I/O.

Public API (design, Tata letak modul): ``check``, ``evaluate`` and
``spec_json_schema``. Importing this package only defines objects; it does no
I/O.
"""

from platypus_cd.core.engine import check
from platypus_cd.core.schema import spec_json_schema

# ``evaluate`` is added to this list when task 5.1 implements it in
# ``core/engine.py``.
__all__: list[str] = ["check", "spec_json_schema"]
