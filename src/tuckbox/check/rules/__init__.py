"""Validation rules for the database."""

from collections.abc import Callable, Iterable

from tuckbox.check.failure import Failure
from tuckbox.check.model import Database, Record
from tuckbox.check.rules import files, record, tables

type DatabaseRule = Callable[[Database], Iterable[Failure]]
type RecordRule = Callable[[Record], Iterable[Failure]]

DATABASE_RULES: tuple[DatabaseRule, ...] = (*files.RULES, *tables.RULES)
RECORD_RULES: tuple[RecordRule, ...] = record.RULES
