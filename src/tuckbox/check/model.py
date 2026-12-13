"""tuckbox's formats as models, and the snapshot of a tree that the rules judge.

Building the snapshot reports every shape problem. Whatever is ill-shaped is left out, so a rule
only ever sees well-formed values: fix the shape first, and the rules then run on it.

`[deck]` belongs to DECK.md, so `DeckFacts` reads only the fields tuckbox's own rules need and
leaves the rest of its shape to libarcana. `[app."land.arcana.decks"]`, `decks.toml` and
`merged.toml` are tuckbox's, and are modelled whole.
"""

import datetime
from collections.abc import Callable
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path, PurePosixPath
from typing import ClassVar, Literal

from pydantic import ConfigDict, Field

from tuckbox.check.failure import Failure
from tuckbox.check.schema import NonEmptyStr, Segment, Strict, UuidV4, parse
from tuckbox.check.tree import Toml, Tree
from tuckbox.records import REALM, SHARD_PATTERN, UUID_V4_PATTERN

type Numbered[T] = tuple[tuple[int, T], ...]
type TableReader[T] = Callable[[Toml, str], tuple[T | None, list[Failure]]]

# ---- deck.toml -------------------------------------------------------------------------------


class Relation(Strict):
    model_config = ConfigDict(extra="allow")
    rel: object = None
    target: object = None


class DeckFacts(Strict):
    """The [deck] fields tuckbox's rules read. DECK.md's full shape is libarcana's to check."""

    model_config = ConfigDict(extra="allow")
    identifier: object = None
    version: object = None  # only ever checked for absence
    rights_status: object = None
    product_ids: dict[str, object] = Field(default_factory=dict)
    related: list[Relation] = Field(default_factory=list)

    @property
    def surrogate_for(self) -> list[object]:
        return [r.target for r in self.related if r.rel == "surrogate_for"]


class Manifest(Strict):
    model_config = ConfigDict(extra="allow")
    deck: DeckFacts = DeckFacts()
    app: dict[str, object] = Field(default_factory=dict)


SwatchSource = Literal["packager-owned-copy", "rights-holder-published", "open-package", "none"]


class AppTable(Strict):
    """[app."land.arcana.decks"]: where the swatches came from, and the "no product ID" flag."""

    default_rule: ClassVar[str] = "app"
    field_rules: ClassVar[dict[str, str]] = {
        "swatch_source": "swatch-source",
        "swatch_source_url": "swatch-source",
        "product_ids_none": "product-ids",
    }
    swatch_source: SwatchSource | None = None
    swatch_source_url: str | None = None
    product_ids_none: Literal[True] | None = None


@dataclass(frozen=True)
class Surrogate:
    path: str
    has_thumbhash: bool
    has_palette: bool


@dataclass(frozen=True)
class Record:
    uid: str
    directory: str
    deck: DeckFacts
    app: AppTable | None  # None when the table is ill-shaped; the rules that read it wait
    surrogates: tuple[Surrogate, ...]

    @property
    def deck_path(self) -> str:
        return f"{self.directory}/deck.toml"

    def fail(self, rule: str, message: str) -> Failure:
        return Failure(self.deck_path, rule, message)


# ---- where records live ----------------------------------------------------------------------


@dataclass(frozen=True)
class RecordPath:
    """A path at least as deep as records/<shard>/<uuid>/<file>."""

    shard: str
    uid: str
    rest: tuple[str, ...]

    @property
    def directory(self) -> str:
        return f"records/{self.shard}/{self.uid}"

    @property
    def well_placed(self) -> bool:
        return bool(
            SHARD_PATTERN.fullmatch(self.shard)
            and UUID_V4_PATTERN.fullmatch(self.uid)
            and self.uid[:2] == self.shard
        )


def record_path(f: str) -> RecordPath | None:
    parts = PurePosixPath(f).parts
    if len(parts) < 4 or parts[0] != "records":
        return None
    return RecordPath(parts[1], parts[2], parts[3:])


def find_record_dirs(files: tuple[str, ...]) -> dict[str, str]:
    """Every well-placed record directory, by UUID. The shard makes each UUID's unique."""
    paths = (record_path(f) for f in files)
    return {p.uid: p.directory for p in paths if p is not None and p.well_placed}


# ---- the two tables --------------------------------------------------------------------------


class DeckEntry(Strict):
    name: Segment
    id: UuidV4
    added: datetime.date


class DecksFile(Strict):
    reserved: list[str] = Field(default_factory=list)
    # Each entry is parsed alone, so one bad entry hides no other.
    deck: list[object] = Field(default_factory=list)


class MergeEntry(Strict):
    from_: UuidV4 = Field(alias="from")
    into: UuidV4
    date: datetime.date
    reason: NonEmptyStr


class MergedFile(Strict):
    merge: list[object] = Field(default_factory=list)


@dataclass(frozen=True)
class DecksTable:
    reserved: frozenset[str]
    entries: Numbered[DeckEntry]
    mentioned_ids: frozenset[str]  # every id an entry gives, well-formed or not


@dataclass(frozen=True)
class MergesTable:
    entries: Numbered[MergeEntry]

    @cached_property
    def merged_into(self) -> dict[str, str]:
        """from -> into, for each merge the rules accept: not a self-merge, not a repeat."""
        into: dict[str, str] = {}
        for _, m in self.entries:
            if m.from_ != m.into and m.from_ not in into:
                into[m.from_] = m.into
        return into


# ---- the snapshot ----------------------------------------------------------------------------


@dataclass(frozen=True)
class Snapshot:
    tree: Tree
    record_dirs: dict[str, str]
    records: dict[str, Record]  # those whose deck.toml is well formed
    decks: DecksTable | None
    merges: MergesTable | None
    raw_tables: dict[str, Toml]  # each table's TOML, for the append-only comparison

    @property
    def merged_into(self) -> dict[str, str]:
        return self.merges.merged_into if self.merges else {}


def build(root: Path) -> tuple[Snapshot, list[Failure]]:
    tree = Tree.read(root)
    record_dirs = find_record_dirs(tree.files)
    failures: list[Failure] = []
    records: dict[str, Record] = {}
    for uid, directory in sorted(record_dirs.items()):
        record, found = read_record(tree, uid, directory)
        failures += found
        if record is not None:
            records[uid] = record
    raw_tables: dict[str, Toml] = {}
    decks, found = read_table(tree, "decks.toml", raw_tables, read_decks)
    failures += found
    merges, found = read_table(tree, "merged.toml", raw_tables, read_merges)
    failures += found
    return Snapshot(tree, record_dirs, records, decks, merges, raw_tables), failures


def read_record(tree: Tree, uid: str, directory: str) -> tuple[Record | None, list[Failure]]:
    deck_path = f"{directory}/deck.toml"
    if deck_path not in tree:
        return None, []  # the layout rule says so
    data = tree.load(deck_path)
    if isinstance(data, Failure):
        return None, [data]
    manifest, failures = parse(Manifest, data, deck_path)
    if manifest is None:
        return None, failures
    app, found = parse(AppTable, manifest.app.get(REALM, {}), deck_path, f'[app."{REALM}"]')
    surrogates, found_in_files = read_surrogates(tree, directory)
    record = Record(uid, directory, manifest.deck, app, surrogates)
    return record, failures + found + found_in_files


def read_surrogates(tree: Tree, directory: str) -> tuple[tuple[Surrogate, ...], list[Failure]]:
    """The surrogate files, and a parse failure for any of those or of names/*.toml."""
    surrogates: list[Surrogate] = []
    failures: list[Failure] = []
    for f in tree.under(f"{directory}/surrogate/"):
        if not f.endswith(".toml"):
            continue  # the layout rule says so
        data = tree.load(f)
        if isinstance(data, Failure):
            failures.append(data)
        else:
            surrogates.append(Surrogate(f, "thumbhash" in data, bool(data.get("palette"))))
    for f in tree.under(f"{directory}/names/"):
        if isinstance(data := tree.load(f), Failure):
            failures.append(data)
    return tuple(surrogates), failures


def read_table[T](
    tree: Tree, rel: str, raw_tables: dict[str, Toml], read: TableReader[T]
) -> tuple[T | None, list[Failure]]:
    data = tree.load(rel)
    if isinstance(data, Failure):
        return None, [data]
    raw_tables[rel] = data
    return read(data, rel)


def read_entries[M: Strict](
    model: type[M], entries: list[object], rel: str, key: str
) -> tuple[Numbered[M], list[Failure]]:
    parsed: list[tuple[int, M]] = []
    failures: list[Failure] = []
    for i, entry in enumerate(entries, 1):
        value, found = parse(model, entry, rel, f"[[{key}]] {i}")
        failures += found
        if value is not None:
            parsed.append((i, value))
    return tuple(parsed), failures


def read_decks(data: Toml, rel: str) -> tuple[DecksTable | None, list[Failure]]:
    table, failures = parse(DecksFile, data, rel)
    if table is None:
        return None, failures
    entries, failures = read_entries(DeckEntry, table.deck, rel, "deck")
    ids = (e.get("id") for e in table.deck if isinstance(e, dict))
    mentioned = frozenset(i for i in ids if isinstance(i, str))
    return DecksTable(frozenset(table.reserved), entries, mentioned), failures


def read_merges(data: Toml, rel: str) -> tuple[MergesTable | None, list[Failure]]:
    table, failures = parse(MergedFile, data, rel)
    if table is None:
        return None, failures
    entries, failures = read_entries(MergeEntry, table.merge, rel, "merge")
    return MergesTable(entries), failures
