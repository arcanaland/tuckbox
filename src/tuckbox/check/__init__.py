"""The record checks: everything about the source tree that a pull request can get wrong.

`check_repository` returns one Failure per problem, sorted by path. It reads the source tree
only. Validating the built package against DECK.md §10.4 is `build_records`'s job, because a
source `deck.toml` has no `version`.

The checks run in three steps:

- `model.build` reads the tree into a `Database` and reports every shape problem, using
  pydantic models from `schema` for tuckbox's own formats;
- the `rules` judge the database and each well-formed record;
- `history.append_only` compares the two tables with `base` (default: the first of
  `records.BASE_REFS`).
"""

from pathlib import Path

from tuckbox.check.failure import Failure
from tuckbox.check.history import append_only
from tuckbox.check.model import build
from tuckbox.check.rules import DATABASE_RULES, RECORD_RULES

__all__ = ["Failure", "check_repository"]


def check_repository(root: str | Path, base: str | None = None) -> list[Failure]:
    database, failures = build(Path(root).resolve())
    for rule in DATABASE_RULES:
        failures += rule(database)
    for record in database.records.values():
        for record_rule in RECORD_RULES:
            failures += record_rule(record)
    failures += append_only(database, base)
    return sorted(failures)
