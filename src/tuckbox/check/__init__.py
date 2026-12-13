"""Validation checks for the database"""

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
