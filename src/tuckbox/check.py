"""The record checks: everything about the source tree that a pull request can get wrong.

`check_repository` returns one Failure per problem. It reads the source tree only. Validating
the built package against DECK.md §10.4 is `build_records`'s job, because a source `deck.toml`
has no `version`.

The two tables must only append to `base` (default: the first of `records.BASE_REFS`). Where
there's no such ref, or the file isn't in it, the append-only check passes.
"""

import datetime
import os
import re
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, override

from tuckbox.records import (
    REALM,
    SEGMENT_PATTERN,
    SHARD_PATTERN,
    UUID_V4_PATTERN,
    deck_identifier,
    resolve_base_ref,
    run_git,
)

type Toml = dict[str, Any]

# No artwork at any size. Extensions are matched case-insensitively.
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif", ".svg", ".ansi"}
# DECK.md §6.7.1's image roots other than surrogate/, matched as any path segment.
IMAGE_ROOT_PATTERN = re.compile(r"scalable|h[0-9]+|ansi[0-9]+")
# Walked when the root isn't a git work tree (the tests); in a work tree, .gitignore decides.
SKIPPED_DIRECTORIES = {
    ".git",
    "WIP",
    "vendor",
    "build",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
}

SWATCH_SOURCES = {"packager-owned-copy", "rights-holder-published", "open-package", "none"}
APP_TABLE_KEYS = {"swatch_source", "swatch_source_url", "product_ids_none"}
DECK_ENTRY_KEYS = {"name", "id", "added"}
MERGE_ENTRY_KEYS = {"from", "into", "date", "reason"}
TABLE_ARRAY_KEYS = {"decks.toml": "deck", "merged.toml": "merge"}


@dataclass(frozen=True)
class Failure:
    path: str
    rule: str
    message: str

    @override
    def __str__(self) -> str:
        return f"{self.path}: {self.rule}: {self.message}"


class RecordChecker:
    def __init__(self, root: str | Path, base: str | None = None) -> None:
        self.root = Path(root).resolve()
        self.base = base
        self.failures: list[Failure] = []

    def add_failure(self, path: str | Path, rule: str, message: str) -> None:
        self.failures.append(Failure(str(path), rule, message))

    def load_toml(self, rel: str) -> Toml | None:
        """Parse a TOML file under the root, or record a parse failure and return None."""
        try:
            with open(self.root / rel, "rb") as f:
                return tomllib.load(f)
        except FileNotFoundError:
            self.add_failure(rel, "missing", "file not found")
        except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
            self.add_failure(rel, "toml", str(e))
        return None

    # ---- the file list -------------------------------------------------------------------

    def list_files(self) -> list[str]:
        """Every file a commit could contain: tracked plus untracked-but-not-ignored."""
        ls_files = run_git(
            self.root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"
        )
        if ls_files.returncode == 0:
            # A file deleted from the work tree but still in the index isn't there to check.
            return sorted(
                p for p in ls_files.stdout.split("\0") if p and (self.root / p).exists()
            )
        found: list[str] = []
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = [d for d in dirnames if d not in SKIPPED_DIRECTORIES]
            rel = Path(dirpath).relative_to(self.root)
            found += [(rel / f).as_posix() for f in filenames]
        return sorted(found)

    # ---- no images ----------------------------------------------------------------------

    def check_no_images(self, files: Iterable[str]) -> None:
        for f in files:
            p = Path(f)
            if p.suffix.lower() in IMAGE_EXTENSIONS:
                self.add_failure(
                    f, "image", f"image file ({p.suffix}) in the tree; records carry no artwork"
                )
            elif any(IMAGE_ROOT_PATTERN.fullmatch(part) for part in p.parts[:-1]):
                image_root = next(
                    part for part in p.parts[:-1] if IMAGE_ROOT_PATTERN.fullmatch(part)
                )
                self.add_failure(
                    f,
                    "image",
                    f"inside an image root '{image_root}/' (DECK.md §6.7.1); "
                    "records carry no artwork",
                )

    # ---- records/ ----------------------------------------------------------------------------

    def collect_records(self, files: Iterable[str]) -> dict[str, str]:
        """Map uuid -> record dir (relative), failing every path that isn't a record's own."""
        records: dict[str, str] = {}
        for f in files:
            parts = Path(f).parts
            if parts[0] != "records":
                continue
            if len(parts) < 4:
                self.add_failure(
                    f, "layout", "a file under records/ must be in records/<xx>/<uuid>/"
                )
                continue
            shard, uid = parts[1], parts[2]
            if (
                not SHARD_PATTERN.fullmatch(shard)
                or not UUID_V4_PATTERN.fullmatch(uid)
                or uid[:2] != shard
            ):
                self.add_failure(
                    f,
                    "layout",
                    f"records/{shard}/{uid}/ isn't "
                    "records/<first two hex digits>/<lowercase UUID v4>/",
                )
                continue
            rest = parts[3:]
            ok = (
                rest == ("deck.toml",)
                or (len(rest) == 2 and rest[0] == "names" and rest[1].endswith(".toml"))
                or (len(rest) >= 2 and rest[0] == "surrogate" and rest[-1].endswith(".toml"))
            )
            if not ok:
                self.add_failure(
                    f,
                    "layout",
                    "a record holds only deck.toml, names/*.toml and surrogate/**/*.toml",
                )
            # The shard is the UUID's prefix, so a UUID can only ever have one directory.
            records.setdefault(uid, f"records/{shard}/{uid}")
        return records

    def check_record(self, uid: str, record_dir: str, files: set[str]) -> None:
        deck_path = f"{record_dir}/deck.toml"
        if deck_path not in files:
            self.add_failure(record_dir, "layout", "record has no deck.toml")
            return
        manifest = self.load_toml(deck_path)
        if manifest is None:
            return
        deck = manifest.get("deck", {})

        declared_identifier = deck.get("identifier")
        if declared_identifier != deck_identifier(uid):
            self.add_failure(
                deck_path,
                "identifier",
                f"identifier is {declared_identifier!r}, expected '{deck_identifier(uid)}' "
                "(the directory)",
            )
        if "version" in deck:
            self.add_failure(
                deck_path,
                "version",
                "[deck].version is stamped by `just build` and must not be in the source",
            )

        # Surrogate files: parse, no thumbhash, note palettes.
        has_palette = False
        for f in files:
            if not f.startswith(f"{record_dir}/surrogate/") or not f.endswith(".toml"):
                continue
            surrogate = self.load_toml(f)
            if surrogate is None:
                continue
            if "thumbhash" in surrogate:
                self.add_failure(f, "thumbhash", "no thumbhash in a record")
            if surrogate.get("palette"):
                has_palette = True
        for f in files:
            if f.startswith(f"{record_dir}/names/"):
                self.load_toml(f)

        app_table = manifest.get("app", {}).get(REALM, {})
        if not isinstance(app_table, dict):
            self.add_failure(deck_path, "app", f'[app."{REALM}"] must be a table')
            app_table = {}
        for k in sorted(set(app_table) - APP_TABLE_KEYS):
            self.add_failure(deck_path, "app", f'unknown key {k!r} in [app."{REALM}"]')

        related = deck.get("related", [])
        surrogate_for = [
            r.get("target")
            for r in related
            if isinstance(r, dict) and r.get("rel") == "surrogate_for"
        ]

        source = app_table.get("swatch_source")
        if source is not None and source not in SWATCH_SOURCES:
            self.add_failure(
                deck_path,
                "swatch-source",
                f"swatch_source {source!r} isn't one of {sorted(SWATCH_SOURCES)}",
            )
        if has_palette and source in (None, "none"):
            self.add_failure(
                deck_path,
                "swatch-source",
                f'a surrogate file has a palette, so [app."{REALM}"].swatch_source must say '
                "where it came from",
            )
        if source == "rights-holder-published":
            url = app_table.get("swatch_source_url")
            if not (isinstance(url, str) and url.startswith("https://")):
                self.add_failure(
                    deck_path,
                    "swatch-source",
                    "swatch_source = 'rights-holder-published' needs an https "
                    "swatch_source_url",
                )
        elif "swatch_source_url" in app_table:
            self.add_failure(
                deck_path,
                "swatch-source",
                "swatch_source_url only goes with swatch_source = 'rights-holder-published'",
            )
        if source == "open-package" and not surrogate_for:
            self.add_failure(
                deck_path,
                "swatch-source",
                "swatch_source = 'open-package' needs a surrogate_for relation "
                "naming the package",
            )

        if "rights_status" not in deck:
            self.add_failure(
                deck_path,
                "rights-status",
                "a record states [deck].rights_status for the artwork (DECK.md §6.9, §8.4)",
            )

        product_ids_none = app_table.get("product_ids_none")
        if product_ids_none is not None and product_ids_none is not True:
            self.add_failure(
                deck_path, "product-ids", "product_ids_none is either true or absent"
            )
        product_ids = deck.get("product_ids") or {}
        if product_ids_none is True and product_ids:
            self.add_failure(
                deck_path,
                "product-ids",
                "product_ids_none = true contradicts [deck.product_ids]",
            )
        if not (product_ids or product_ids_none is True or surrogate_for):
            self.add_failure(
                deck_path,
                "correspondence",
                "a record needs [deck.product_ids], product_ids_none = true, or a "
                "surrogate_for relation (DECK.md §6.9)",
            )

    # ---- the two tables ----------------------------------------------------------------------

    def read_table_entries(self, rel: str, data: Toml) -> list[Any]:
        key = TABLE_ARRAY_KEYS[rel]
        entries = data.get(key, [])
        if not isinstance(entries, list):
            self.add_failure(rel, "schema", f"'{key}' must be an array of tables ([[{key}]])")
            return []
        return entries

    def check_append_only(self, rel: str, data: Toml) -> None:
        ref = resolve_base_ref(self.root, self.base)
        if ref is None:
            return
        base_file = run_git(self.root, "show", f"{ref}:{rel}")
        if base_file.returncode != 0:
            return  # the base has no such file yet
        try:
            old = tomllib.loads(base_file.stdout)
        except tomllib.TOMLDecodeError:
            return  # the base's own breakage isn't this PR's to fix
        key = TABLE_ARRAY_KEYS[rel]
        old_entries, new_entries = old.get(key, []), data.get(key, [])
        if new_entries[: len(old_entries)] != old_entries:
            i = next(
                (
                    i
                    for i, (a, b) in enumerate(zip(old_entries, new_entries, strict=False))
                    if a != b
                ),
                len(new_entries),
            )
            self.add_failure(
                rel,
                "append-only",
                f"[[{key}]] entry {i + 1} differs from {ref}'s or was removed; "
                "entries may only be added at the end",
            )
        if rel == "decks.toml":
            gone = set(old.get("reserved", [])) - set(data.get("reserved", []))
            if gone:
                self.add_failure(rel, "append-only", f"reserved names removed: {sorted(gone)}")

    def check_decks_table(
        self, data: Toml, records: dict[str, str], merged_from: dict[str, str]
    ) -> None:
        rel = "decks.toml"
        for k in sorted(set(data) - {"reserved", "deck"}):
            self.add_failure(rel, "schema", f"unknown top-level key {k!r}")
        reserved = data.get("reserved", [])
        if not (isinstance(reserved, list) and all(isinstance(r, str) for r in reserved)):
            self.add_failure(rel, "schema", "reserved must be an array of strings")
            reserved = []
        owner: dict[str, Any] = {}
        named: set[Any] = set()
        for i, e in enumerate(self.read_table_entries(rel, data), 1):
            if not isinstance(e, dict) or set(e) != DECK_ENTRY_KEYS:
                self.add_failure(
                    rel, "schema", f"[[deck]] {i} must have exactly name, id and added"
                )
                continue
            name, uid, added = e["name"], e["id"], e["added"]
            if not isinstance(name, str) or not SEGMENT_PATTERN.fullmatch(name):
                self.add_failure(
                    rel,
                    "name",
                    f"[[deck]] {i}: {name!r} isn't a DECK.md §3.5 segment "
                    "(lowercase letters, digits, inner '-')",
                )
            elif name in reserved:
                self.add_failure(rel, "name", f"[[deck]] {i}: {name!r} is reserved")
            if not isinstance(uid, str) or not UUID_V4_PATTERN.fullmatch(uid):
                self.add_failure(
                    rel, "schema", f"[[deck]] {i}: id {uid!r} isn't a lowercase UUID v4"
                )
            if type(added) is not datetime.date:
                self.add_failure(
                    rel, "schema", f"[[deck]] {i}: added must be a TOML local date"
                )
            if isinstance(name, str):
                if name in owner and owner[name] != uid:
                    self.add_failure(
                        rel,
                        "name",
                        f"[[deck]] {i}: {name!r} already names {owner[name]} "
                        "and a name is never reassigned",
                    )
                owner.setdefault(name, uid)
            if isinstance(uid, str) and uid not in records and uid not in merged_from:
                self.add_failure(
                    rel, "name", f"[[deck]] {i}: {uid} is neither a record nor merged away"
                )
            named.add(uid)
        for uid, record_dir in sorted(records.items()):
            if uid not in named:
                self.add_failure(
                    record_dir, "name", "record has no [[deck]] entry in decks.toml"
                )

    def check_merged_table(self, data: Toml, records: dict[str, str]) -> dict[str, str]:
        rel = "merged.toml"
        for k in sorted(set(data) - {"merge"}):
            self.add_failure(rel, "schema", f"unknown top-level key {k!r}")
        into: dict[str, str] = {}
        for i, e in enumerate(self.read_table_entries(rel, data), 1):
            if not isinstance(e, dict) or set(e) != MERGE_ENTRY_KEYS:
                self.add_failure(
                    rel,
                    "schema",
                    f"[[merge]] {i} must have exactly from, into, date and reason",
                )
                continue
            from_uid, into_uid = e["from"], e["into"]
            if not all(
                isinstance(x, str) and UUID_V4_PATTERN.fullmatch(x)
                for x in (from_uid, into_uid)
            ):
                self.add_failure(
                    rel, "schema", f"[[merge]] {i}: from and into must be lowercase UUID v4s"
                )
                continue
            if type(e["date"]) is not datetime.date:
                self.add_failure(
                    rel, "schema", f"[[merge]] {i}: date must be a TOML local date"
                )
            if not isinstance(e["reason"], str) or not e["reason"].strip():
                self.add_failure(
                    rel, "schema", f"[[merge]] {i}: reason must be a non-empty string"
                )
            if from_uid == into_uid:
                self.add_failure(
                    rel, "merge", f"[[merge]] {i}: a record can't merge into itself"
                )
                continue
            if from_uid in into:
                self.add_failure(
                    rel,
                    "merge",
                    f"[[merge]] {i}: {from_uid} was already merged into {into[from_uid]}",
                )
                continue
            if from_uid in records:
                self.add_failure(
                    records[from_uid],
                    "merge",
                    f"merged into {into_uid} by merged.toml, so its directory must be deleted",
                )
            into[from_uid] = into_uid
        for from_uid, into_uid in into.items():
            seen, current = [from_uid], into_uid
            while current in into and current not in seen:
                seen.append(current)
                current = into[current]
            if current in seen:
                self.add_failure(rel, "merge", f"cycle: {' -> '.join(seen + [current])}")
            elif current not in records:
                self.add_failure(
                    rel, "merge", f"{from_uid} resolves to {current}, which isn't a live record"
                )
        return into

    # ---- all of it ---------------------------------------------------------------------------

    def run(self) -> list[Failure]:
        files = self.list_files()
        fileset = set(files)
        self.check_no_images(files)
        records = self.collect_records(files)
        for uid, record_dir in sorted(records.items()):
            self.check_record(uid, record_dir, fileset)

        merges = self.load_toml("merged.toml")
        merged_from: dict[str, str] = {}
        if merges is not None:
            merged_from = self.check_merged_table(merges, records)
            self.check_append_only("merged.toml", merges)
        decks = self.load_toml("decks.toml")
        if decks is not None:
            self.check_decks_table(decks, records, merged_from)
            self.check_append_only("decks.toml", decks)
        return self.failures


def check_repository(root: str | Path, base: str | None = None) -> list[Failure]:
    return RecordChecker(root, base).run()
