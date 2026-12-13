"""Rules across decks.toml, merged.toml and the records they name."""

from collections.abc import Iterator

from tuckbox.check.failure import Failure
from tuckbox.check.model import Snapshot

DECKS = "decks.toml"
MERGED = "merged.toml"

# ---- decks.toml ------------------------------------------------------------------------------


def names_not_reserved(snapshot: Snapshot) -> Iterator[Failure]:
    if snapshot.decks is None:
        return
    for i, e in snapshot.decks.entries:
        if e.name in snapshot.decks.reserved:
            yield Failure(DECKS, "name", f"[[deck]] {i}: {e.name!r} is reserved")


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
            yield Failure(DECKS, "name", message)


def names_point_somewhere(snapshot: Snapshot) -> Iterator[Failure]:
    if snapshot.decks is None:
        return
    for i, e in snapshot.decks.entries:
        if e.id not in snapshot.record_dirs and e.id not in snapshot.merged_into:
            message = f"[[deck]] {i}: {e.id} is neither a record nor merged away"
            yield Failure(DECKS, "name", message)


def records_are_named(snapshot: Snapshot) -> Iterator[Failure]:
    if snapshot.decks is None:
        return
    for uid, directory in sorted(snapshot.record_dirs.items()):
        if uid not in snapshot.decks.mentioned_ids:
            yield Failure(directory, "name", "record has no [[deck]] entry in decks.toml")


# ---- merged.toml -----------------------------------------------------------------------------


def no_self_merge(snapshot: Snapshot) -> Iterator[Failure]:
    if snapshot.merges is None:
        return
    for i, m in snapshot.merges.entries:
        if m.from_ == m.into:
            yield Failure(MERGED, "merge", f"[[merge]] {i}: a record can't merge into itself")


def merged_once(snapshot: Snapshot) -> Iterator[Failure]:
    if snapshot.merges is None:
        return
    first: dict[str, str] = {}
    for i, m in snapshot.merges.entries:
        if m.from_ == m.into:
            continue
        if m.from_ in first:
            message = f"[[merge]] {i}: {m.from_} was already merged into {first[m.from_]}"
            yield Failure(MERGED, "merge", message)
        first.setdefault(m.from_, m.into)


def merged_directory_deleted(snapshot: Snapshot) -> Iterator[Failure]:
    for from_uid, into_uid in snapshot.merged_into.items():
        if (directory := snapshot.record_dirs.get(from_uid)) is not None:
            message = f"merged into {into_uid} by merged.toml, so its directory must be deleted"
            yield Failure(directory, "merge", message)


def merges_resolve(snapshot: Snapshot) -> Iterator[Failure]:
    """Every chain of merges ends at a live record, and none loops."""
    into = snapshot.merged_into
    for from_uid, into_uid in into.items():
        seen, current = [from_uid], into_uid
        while current in into and current not in seen:
            seen.append(current)
            current = into[current]
        if current in seen:
            yield Failure(MERGED, "merge", f"cycle: {' -> '.join([*seen, current])}")
        elif current not in snapshot.record_dirs:
            message = f"{from_uid} resolves to {current}, which isn't a live record"
            yield Failure(MERGED, "merge", message)


RULES = (
    names_not_reserved,
    names_never_reassigned,
    names_point_somewhere,
    records_are_named,
    no_self_merge,
    merged_once,
    merged_directory_deleted,
    merges_resolve,
)
