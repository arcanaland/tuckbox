"""The database model"""

import datetime
import tomllib
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path, PurePosixPath
from typing import Literal

from pydantic import ConfigDict, Field

from tuckbox.check.failure import INVALID_TOML, MISSING_TABLE, Failure
from tuckbox.check.schema import NonEmptyStr, Segment, Strict, UuidV4, parse
from tuckbox.check.source_tree import SourceTree, Toml
from tuckbox.records import REALM, SHARD_PATTERN, UUID_V4_PATTERN

type Numbered[T] = tuple[tuple[int, T], ...]

# ---- deck.toml -------------------------------------------------------------------------------


class Relation(Strict):
    model_config = ConfigDict(extra="allow")
    rel: object = None
    target: object = None


class Link(Strict):
    model_config = ConfigDict(extra="allow")
    rel: object = None


class DeckFacts(Strict):
    """The [deck] fields tuckbox's rules read."""

    model_config = ConfigDict(extra="allow")
    identifier: object = None
    version: object = None  # only ever checked for absence
    rights_status: object = None
    published_date: object = None
    related: list[Relation] = Field(default_factory=list)
    links: list[Link] = Field(default_factory=list)

    @property
    def surrogate_for(self) -> list[object]:
        return [r.target for r in self.related if r.rel == "surrogate_for"]

    @property
    def has_pattern(self) -> bool:
        return any(r.rel == "pattern" for r in self.related)


class Manifest(Strict):
    model_config = ConfigDict(extra="allow")
    deck: DeckFacts = DeckFacts()
    app: dict[str, object] = Field(default_factory=dict)


SwatchSource = Literal["packager-owned-copy", "rights-holder-published", "open-package", "none"]
CardListSource = Literal["flip-through", "packager-owned-copy", "open-package"]
PostedBy = Literal["publisher", "artist", "creator"]
VideoKind = Literal["flip-through", "trailer", "partial"]


class Video(Strict):
    url: str
    posted_by: PostedBy
    kind: VideoKind


class AppTable(Strict):
    """Our [app."land.arcana.decks"] table."""

    swatch_source: SwatchSource | None = None
    swatch_source_url: str | None = None
    card_list_source: CardListSource | None = None
    videos: list[Video] = Field(default_factory=list)


@dataclass(frozen=True)
class Surrogate:
    path: str
    has_palette: bool


@dataclass(frozen=True)
class Record:
    uid: str
    directory: str
    deck: DeckFacts
    app: AppTable | None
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
    """Every well-placed record directory."""
    paths = (record_path(f) for f in files)
    return {p.uid: p.directory for p in paths if p is not None and p.well_placed}


# ---- the two tables --------------------------------------------------------------------------


class DeckEntry(Strict):
    name: Segment
    id: UuidV4
    added: datetime.date


class DecksFile(Strict):
    reserved: list[str] = Field(default_factory=list)
    # Each entry is parsed independently so one that a bad entry doesn't shadow
    deck: list[object] = Field(default_factory=list)


def mentioned_id(entry: object) -> str | None:
    """The id a [[deck]] entry gives, even if the entry is otherwise ill-formed."""
    match entry:
        case {"id": str(uid)}:
            return uid
    return None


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
    mentioned_ids: frozenset[str]  # every id an entry gives regardless if well-formed


@dataclass(frozen=True)
class MergesTable:
    entries: Numbered[MergeEntry]

    @cached_property
    def merged_into(self) -> dict[str, str]:
        """from -> into."""
        into: dict[str, str] = {}
        for _, m in self.entries:
            if m.from_ != m.into and m.from_ not in into:
                into[m.from_] = m.into

        return into


# ---- the database ----------------------------------------------------------------------------


@dataclass(frozen=True)
class Database:
    tree: SourceTree
    record_dirs: dict[str, str]
    records: dict[str, Record]
    decks: DecksTable | None
    merges: MergesTable | None
    raw_tables: dict[str, Toml]  # each table's TOML

    @property
    def merged_into(self) -> dict[str, str]:
        return self.merges.merged_into if self.merges else {}


def build(root: Path) -> tuple[Database, list[Failure]]:
    """Create a database model from the files at the provided root"""
    reader = Reader(SourceTree.read(root))
    record_dirs = find_record_dirs(reader.tree.files)

    records = {
        uid: record
        for uid, directory in sorted(record_dirs.items())
        if (record := reader.record(uid, directory)) is not None
    }

    decks = reader.decks()
    merges = reader.merges()

    database = Database(reader.tree, record_dirs, records, decks, merges, reader.raw_tables)

    return database, reader.failures


class Reader:
    """Reads a directory tree's files into models"""

    def __init__(self, tree: SourceTree) -> None:
        self.tree = tree
        self.failures: list[Failure] = []
        self.raw_tables: dict[str, Toml] = {}  # each table's TOML, for the append-only check

    # ---- the steps every file goes through ----

    def load(self, rel: str) -> Toml | None:
        try:
            return self.tree.load(rel)
        except FileNotFoundError:
            self.failures.append(Failure(rel, MISSING_TABLE, "file not found"))
        except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
            self.failures.append(Failure(rel, INVALID_TOML, str(e)))
        return None

    def parse[M: Strict](
        self, model: type[M], data: object, rel: str, label: str = ""
    ) -> M | None:
        value, found = parse(model, data, rel, label)
        self.failures += found
        return value

    # ---- records ----

    def record(self, uid: str, directory: str) -> Record | None:
        deck_path = f"{directory}/deck.toml"
        if deck_path not in self.tree:
            return None  # the layout rule checks this

        data = self.load(deck_path)
        if data is None:
            return None

        manifest = self.parse(Manifest, data, deck_path)
        if manifest is None:
            return None

        app = self.parse(AppTable, manifest.app.get(REALM, {}), deck_path, f'[app."{REALM}"]')

        surrogates = self.surrogates(directory)

        self.check_names(directory)

        return Record(uid, directory, manifest.deck, app, surrogates)

    def surrogates(self, directory: str) -> tuple[Surrogate, ...]:
        surrogates: list[Surrogate] = []
        for f in self.tree.under(f"{directory}/surrogate/"):
            if not f.endswith(".toml"):
                continue  # the layout rule checks this

            if (data := self.load(f)) is not None:
                surrogates.append(Surrogate(f, bool(data.get("palette"))))

        return tuple(surrogates)

    def check_names(self, directory: str) -> None:
        for f in self.tree.under(f"{directory}/names/"):
            self.load(f)

    # ---- the main db table and merge table ----

    def table(self, rel: str) -> Toml | None:
        data = self.load(rel)

        if data is not None:
            self.raw_tables[rel] = data

        return data

    def entries[M: Strict](
        self, model: type[M], entries: list[object], rel: str, key: str
    ) -> Numbered[M]:
        parsed = (
            (i, self.parse(model, entry, rel, f"[[{key}]] {i}"))
            for i, entry in enumerate(entries, 1)
        )

        return tuple((i, value) for i, value in parsed if value is not None)

    def decks(self, rel: str = "decks.toml") -> DecksTable | None:
        data = self.table(rel)
        table = None if data is None else self.parse(DecksFile, data, rel)
        if table is None:
            return None

        entries = self.entries(DeckEntry, table.deck, rel, "deck")
        mentioned = frozenset(uid for e in table.deck if (uid := mentioned_id(e)) is not None)

        return DecksTable(frozenset(table.reserved), entries, mentioned)

    def merges(self, rel: str = "merged.toml") -> MergesTable | None:
        data = self.table(rel)
        table = None if data is None else self.parse(MergedFile, data, rel)

        if table is None:
            return None

        return MergesTable(self.entries(MergeEntry, table.merge, rel, "merge"))
