"""Validation rules for decks.toml and merged.toml"""

from collections.abc import Iterator

from tuckbox.check.failure import (
    MERGE_CYCLE,
    MERGE_DANGLING,
    MERGED_DIRECTORY_KEPT,
    MERGED_TWICE,
    MERGED_UNKNOWN,
    NAME_DANGLING,
    NAME_REASSIGNED,
    NAME_RESERVED,
    RECORD_UNNAMED,
    RESERVED_NOT_SEGMENT,
    SELF_MERGE,
    Failure,
)
from tuckbox.check.model import Database
from tuckbox.records import SEGMENT_PATTERN

DECKS = "decks.toml"
MERGED = "merged.toml"

# ---- decks.toml ------------------------------------------------------------------------------


def reserved_are_segments(database: Database) -> Iterator[Failure]:
    """Only a segment can be a URL name."""
    if database.decks is None:
        return

    for name in sorted(database.decks.reserved):
        if not SEGMENT_PATTERN.fullmatch(name):
            message = (
                f"reserved name {name!r} isn't a valid segment"
            )
            yield Failure(DECKS, RESERVED_NOT_SEGMENT, message)


def names_not_reserved(database: Database) -> Iterator[Failure]:
    if database.decks is None:
        return

    for i, e in database.decks.entries:
        if e.name in database.decks.reserved:
            yield Failure(DECKS, NAME_RESERVED, f"[[deck]] {i}: {e.name!r} is reserved")


def names_never_reassigned(database: Database) -> Iterator[Failure]:
    if database.decks is None:
        return

    owner: dict[str, str] = {}

    for i, e in database.decks.entries:
        if owner.setdefault(e.name, e.id) != e.id:
                f"[[deck]] {i}: {e.name!r} already claimed the name {owner[e.name]}"
            yield Failure(DECKS, NAME_REASSIGNED, message)


def names_point_somewhere(database: Database) -> Iterator[Failure]:
    if database.decks is None:
        return

    for i, e in database.decks.entries:
        if e.id not in database.record_dirs and e.id not in database.merged_into:
            message = f"[[deck]] {i}: {e.id} is neither a record nor merged away"
            yield Failure(DECKS, NAME_DANGLING, message)


def records_are_named(database: Database) -> Iterator[Failure]:
    if database.decks is None:
        return

    for uid, directory in sorted(database.record_dirs.items()):
        if uid not in database.decks.mentioned_ids:
            yield Failure(
                directory, RECORD_UNNAMED, "record has no [[deck]] entry in decks.toml"
            )


# ---- merged.toml -----------------------------------------------------------------------------


def no_self_merge(database: Database) -> Iterator[Failure]:
    if database.merges is None:
        return

    for i, m in database.merges.entries:
        if m.from_ == m.into:
            yield Failure(
                MERGED, SELF_MERGE, f"[[merge]] {i}: a record can't merge into itself"
            )


def merged_once(database: Database) -> Iterator[Failure]:
    if database.merges is None:
        return

    first: dict[str, str] = {}
    for i, m in database.merges.entries:
        if m.from_ == m.into:
            continue

        if m.from_ in first:
            message = f"[[merge]] {i}: {m.from_} was already merged into {first[m.from_]}"
            yield Failure(MERGED, MERGED_TWICE, message)
        first.setdefault(m.from_, m.into)


def merged_was_a_record(database: Database) -> Iterator[Failure]:
    if database.merges is None or database.decks is None:
        return

    for i, m in database.merges.entries:
        if m.from_ not in database.decks.mentioned_ids:
            message = f"[[merge]] {i}: {m.from_} has no [[deck]] entry"
            yield Failure(MERGED, MERGED_UNKNOWN, message)


def merged_directory_deleted(database: Database) -> Iterator[Failure]:
    for from_uid, into_uid in database.merged_into.items():
        if (directory := database.record_dirs.get(from_uid)) is not None:
            message = f"merged into {into_uid} by merged.toml, so its directory must be deleted"
            yield Failure(directory, MERGED_DIRECTORY_KEPT, message)


def merges_resolve(database: Database) -> Iterator[Failure]:
    """Every chain of merges ends at a live record, and none loops."""
    into = database.merged_into

    for from_uid, into_uid in into.items():
        seen, current = [from_uid], into_uid

        while current in into and current not in seen:
            seen.append(current)
            current = into[current]

        if current in seen:
            yield Failure(MERGED, MERGE_CYCLE, f"cycle: {' -> '.join([*seen, current])}")
        elif current not in database.record_dirs:
            message = f"{from_uid} resolves to {current}, which isn't a live record"
            yield Failure(MERGED, MERGE_DANGLING, message)


RULES = (
    reserved_are_segments,
    names_not_reserved,
    names_never_reassigned,
    names_point_somewhere,
    records_are_named,
    no_self_merge,
    merged_once,
    merged_directory_deleted,
    merges_resolve,
    merged_was_a_record,
)
