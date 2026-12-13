"""Rules across decks.toml, merged.toml and the records they name."""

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
from tuckbox.check.model import Snapshot
from tuckbox.records import SEGMENT_PATTERN

DECKS = "decks.toml"
MERGED = "merged.toml"

# ---- decks.toml ------------------------------------------------------------------------------


def reserved_are_segments(snapshot: Snapshot) -> Iterator[Failure]:
    """Only a segment can be a URL name, so a reserved name that isn't one is a typo."""
    if snapshot.decks is None:
        return
    for name in sorted(snapshot.decks.reserved):
        if not SEGMENT_PATTERN.fullmatch(name):
            message = (
                f"reserved name {name!r} isn't a DECK.md §3.5 segment, so it reserves nothing"
            )
            yield Failure(DECKS, RESERVED_NOT_SEGMENT, message)


def names_not_reserved(snapshot: Snapshot) -> Iterator[Failure]:
    if snapshot.decks is None:
        return
    for i, e in snapshot.decks.entries:
        if e.name in snapshot.decks.reserved:
            yield Failure(DECKS, NAME_RESERVED, f"[[deck]] {i}: {e.name!r} is reserved")


def names_never_reassigned(snapshot: Snapshot) -> Iterator[Failure]:
    if snapshot.decks is None:
        return
    owner: dict[str, str] = {}
    for i, e in snapshot.decks.entries:
        if owner.setdefault(e.name, e.id) != e.id:
            message = (
                f"[[deck]] {i}: {e.name!r} already names {owner[e.name]} "
                "and a name is never reassigned"
            )
            yield Failure(DECKS, NAME_REASSIGNED, message)


def names_point_somewhere(snapshot: Snapshot) -> Iterator[Failure]:
    if snapshot.decks is None:
        return
    for i, e in snapshot.decks.entries:
        if e.id not in snapshot.record_dirs and e.id not in snapshot.merged_into:
            message = f"[[deck]] {i}: {e.id} is neither a record nor merged away"
            yield Failure(DECKS, NAME_DANGLING, message)


def records_are_named(snapshot: Snapshot) -> Iterator[Failure]:
    if snapshot.decks is None:
        return
    for uid, directory in sorted(snapshot.record_dirs.items()):
        if uid not in snapshot.decks.mentioned_ids:
            yield Failure(
                directory, RECORD_UNNAMED, "record has no [[deck]] entry in decks.toml"
            )


# ---- merged.toml -----------------------------------------------------------------------------


def no_self_merge(snapshot: Snapshot) -> Iterator[Failure]:
    if snapshot.merges is None:
        return
    for i, m in snapshot.merges.entries:
        if m.from_ == m.into:
            yield Failure(
                MERGED, SELF_MERGE, f"[[merge]] {i}: a record can't merge into itself"
            )


def merged_once(snapshot: Snapshot) -> Iterator[Failure]:
    if snapshot.merges is None:
        return
    first: dict[str, str] = {}
    for i, m in snapshot.merges.entries:
        if m.from_ == m.into:
            continue
        if m.from_ in first:
            message = f"[[merge]] {i}: {m.from_} was already merged into {first[m.from_]}"
            yield Failure(MERGED, MERGED_TWICE, message)
        first.setdefault(m.from_, m.into)


def merged_was_a_record(snapshot: Snapshot) -> Iterator[Failure]:
    """Every record was named, and names are never removed, so a `from` has a [[deck]] entry."""
    if snapshot.merges is None or snapshot.decks is None:
        return
    for i, m in snapshot.merges.entries:
        if m.from_ not in snapshot.decks.mentioned_ids:
            message = (
                f"[[merge]] {i}: {m.from_} has no [[deck]] entry, so it was never a record"
            )
            yield Failure(MERGED, MERGED_UNKNOWN, message)


def merged_directory_deleted(snapshot: Snapshot) -> Iterator[Failure]:
    for from_uid, into_uid in snapshot.merged_into.items():
        if (directory := snapshot.record_dirs.get(from_uid)) is not None:
            message = f"merged into {into_uid} by merged.toml, so its directory must be deleted"
            yield Failure(directory, MERGED_DIRECTORY_KEPT, message)


def merges_resolve(snapshot: Snapshot) -> Iterator[Failure]:
    """Every chain of merges ends at a live record, and none loops."""
    into = snapshot.merged_into
    for from_uid, into_uid in into.items():
        seen, current = [from_uid], into_uid
        while current in into and current not in seen:
            seen.append(current)
            current = into[current]
        if current in seen:
            yield Failure(MERGED, MERGE_CYCLE, f"cycle: {' -> '.join([*seen, current])}")
        elif current not in snapshot.record_dirs:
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
