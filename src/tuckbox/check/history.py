"""The append-only rule: the two tables only ever grow at the end, compared with a base ref.

This is the one rule that reads git history rather than the tree. Where there's no base ref,
or the base has no such file or can't parse it, the rule passes: the base's breakage isn't the
change's to fix.
"""

import tomllib
from collections.abc import Iterator

from tuckbox.check.failure import ENTRY_CHANGED, RESERVED_REMOVED, Failure
from tuckbox.check.model import Database, DecksFile, MergedFile
from tuckbox.check.schema import Strict, parse
from tuckbox.check.source_tree import Toml
from tuckbox.records import resolve_base_ref, run_git


def append_only(database: Database, base: str | None) -> Iterator[Failure]:
    ref = resolve_base_ref(database.tree.root, base)
    if ref is None:
        return
    if decks := _then_and_now(database, ref, "decks.toml", DecksFile):
        old, new = decks
        yield from _entries_kept("decks.toml", "deck", ref, old.deck, new.deck)
        yield from _reserved_kept("decks.toml", old.reserved, new.reserved)
    if merges := _then_and_now(database, ref, "merged.toml", MergedFile):
        old, new = merges
        yield from _entries_kept("merged.toml", "merge", ref, old.merge, new.merge)


def _then_and_now[F: Strict](
    database: Database, ref: str, rel: str, model: type[F]
) -> tuple[F, F] | None:
    """The table at `ref` and in the tree, or None if either is missing or ill-shaped.

    An ill-shaped table in the tree has already been reported by building the database.
    """
    old = _at_ref(database, ref, rel)
    new = database.raw_tables.get(rel)
    if old is None or new is None:
        return None
    old_table, _ = parse(model, old, rel)
    new_table, _ = parse(model, new, rel)
    if old_table is None or new_table is None:
        return None
    return old_table, new_table


def _at_ref(database: Database, ref: str, rel: str) -> Toml | None:
    shown = run_git(database.tree.root, "show", f"{ref}:{rel}")
    if shown.returncode != 0:
        return None
    try:
        return tomllib.loads(shown.stdout)
    except tomllib.TOMLDecodeError:
        return None


def _entries_kept(
    rel: str, key: str, ref: str, old: list[object], new: list[object]
) -> Iterator[Failure]:
    if new[: len(old)] == old:
        return
    i = next((i for i, (a, b) in enumerate(zip(old, new, strict=False)) if a != b), len(new))
    message = (
        f"[[{key}]] entry {i + 1} differs from {ref}'s or was removed; "
        "entries may only be added at the end"
    )
    yield Failure(rel, ENTRY_CHANGED, message)


def _reserved_kept(rel: str, old: list[str], new: list[str]) -> Iterator[Failure]:
    if gone := set(old) - set(new):
        yield Failure(rel, RESERVED_REMOVED, f"reserved names removed: {sorted(gone)}")
