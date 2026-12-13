"""The rules, by what they read: the whole snapshot, or one record."""

from collections.abc import Callable, Iterable

from tuckbox.check.failure import Failure
from tuckbox.check.model import Record, Snapshot
from tuckbox.check.rules import files, record, tables

type SnapshotRule = Callable[[Snapshot], Iterable[Failure]]
type RecordRule = Callable[[Record], Iterable[Failure]]

SNAPSHOT_RULES: tuple[SnapshotRule, ...] = (*files.RULES, *tables.RULES)
RECORD_RULES: tuple[RecordRule, ...] = record.RULES
