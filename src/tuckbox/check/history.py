"""The append-only rule: the two tables only ever grow at the end, compared with a base ref.

This is the one rule that reads git history rather than the tree. Where there's no base ref,
or the base has no such file or can't parse it, the rule passes: the base's breakage isn't the
change's to fix.
"""

import tomllib
from collections.abc import Iterator
from typing import Any

from tuckbox.check.failure import ENTRY_CHANGED, RESERVED_REMOVED, Failure
from tuckbox.check.model import Snapshot
from tuckbox.check.tree import Toml
from tuckbox.records import resolve_base_ref, run_git

TABLE_KEYS = {"decks.toml": "deck", "merged.toml": "merge"}


def append_only(snapshot: Snapshot, base: str | None) -> Iterator[Failure]:
    root = snapshot.tree.root
    ref = resolve_base_ref(root, base)
    if ref is None:
        return
    for rel, key in TABLE_KEYS.items():
        new = snapshot.raw_tables.get(rel)
        old = _at_ref(snapshot, ref, rel)
        if new is None or old is None:
            continue
        yield from _entries_kept(rel, key, ref, _array(old, key), _array(new, key))
        if rel == "decks.toml":
            yield from _reserved_kept(rel, _array(old, "reserved"), _array(new, "reserved"))


def _at_ref(snapshot: Snapshot, ref: str, rel: str) -> Toml | None:
    shown = run_git(snapshot.tree.root, "show", f"{ref}:{rel}")
    if shown.returncode != 0:
        return None
    try:
        return tomllib.loads(shown.stdout)
    except tomllib.TOMLDecodeError:
        return None


def _array(data: Toml, key: str) -> list[Any]:
    """The array under `key`, or none if it isn't one: building the snapshot reported that."""
    value = data.get(key, [])
    return value if isinstance(value, list) else []


def _entries_kept(
    rel: str, key: str, ref: str, old: list[Any], new: list[Any]
) -> Iterator[Failure]:
    if new[: len(old)] == old:
        return
    i = next((i for i, (a, b) in enumerate(zip(old, new, strict=False)) if a != b), len(new))
    message = (
        f"[[{key}]] entry {i + 1} differs from {ref}'s or was removed; "
        "entries may only be added at the end"
    )
    yield Failure(rel, ENTRY_CHANGED, message)


def _reserved_kept(rel: str, old: list[Any], new: list[Any]) -> Iterator[Failure]:
    gone = {r for r in old if isinstance(r, str)} - {r for r in new if isinstance(r, str)}
    if gone:
        yield Failure(rel, RESERVED_REMOVED, f"reserved names removed: {sorted(gone)}")
