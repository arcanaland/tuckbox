"""tuckbox's record checks. Stdlib only: CI runs it.

    python3 -I tools/check.py [--root DIR] [--base REF]

Prints one `path: rule: message` line per failure and exits 1 if there is any. It checks the
source tree. The built package's §10.4 validation is `tools/build.py`'s job, because a source
`deck.toml` has no `version`.

`--base` is the ref the two tables must only append to. It defaults to `main`, then
`origin/main`. Where neither ref, or the file in it, exists, the append-only check passes.
"""

import argparse
import datetime
import os
import re
import subprocess
import sys
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, override

type Toml = dict[str, Any]

REALM = "land.arcana.decks"
UUID_V4 = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")
SHARD = re.compile(r"[0-9a-f]{2}")
# DECK.md §3.5: segment = segment-char [ *( segment-char / "-" ) segment-char ]
SEGMENT = re.compile(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?")

# No artwork at any size. Extensions are matched case-insensitively.
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif", ".svg", ".ansi"}
# DECK.md §6.7.1's image roots other than surrogate/, matched as any path segment.
IMAGE_ROOT = re.compile(r"scalable|h[0-9]+|ansi[0-9]+")
# Walked when the root isn't a git work tree (the tests); in a work tree, .gitignore decides.
SKIP_DIRS = {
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
APP_KEYS = {"swatch_source", "swatch_source_url", "product_ids_none"}
DECK_ENTRY_KEYS = {"name", "id", "added"}
MERGE_ENTRY_KEYS = {"from", "into", "date", "reason"}
TABLES = {"decks.toml": "deck", "merged.toml": "merge"}


@dataclass(frozen=True)
class Failure:
    path: str
    rule: str
    message: str

    @override
    def __str__(self) -> str:
        return f"{self.path}: {self.rule}: {self.message}"


class Checker:
    def __init__(self, root: str | Path, base: str | None = None) -> None:
        self.root = Path(root).resolve()
        self.base = base
        self.failures: list[Failure] = []

    def fail(self, path: str | Path, rule: str, message: str) -> None:
        self.failures.append(Failure(str(path), rule, message))

    def load(self, rel: str) -> Toml | None:
        """Parse a TOML file under the root, or record a parse failure and return None."""
        try:
            with open(self.root / rel, "rb") as f:
                return tomllib.load(f)
        except FileNotFoundError:
            self.fail(rel, "missing", "file not found")
        except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
            self.fail(rel, "toml", str(e))
        return None

    # ---- the file list -------------------------------------------------------------------

    def files(self) -> list[str]:
        """Every file a commit could contain: tracked plus untracked-but-not-ignored."""
        try:
            out = subprocess.run(
                [
                    "git",
                    "-C",
                    str(self.root),
                    "ls-files",
                    "-z",
                    "--cached",
                    "--others",
                    "--exclude-standard",
                ],
                capture_output=True,
                check=True,
            ).stdout
            # A file deleted from the work tree but still in the index isn't there to check.
            return sorted(p for p in out.decode().split("\0") if p and (self.root / p).exists())
        except (subprocess.CalledProcessError, FileNotFoundError):
            found: list[str] = []
            for dirpath, dirnames, filenames in os.walk(self.root):
                dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
                rel = Path(dirpath).relative_to(self.root)
                found += [(rel / f).as_posix() for f in filenames]
            return sorted(found)

    # ---- no images ----------------------------------------------------------------------

    def check_images(self, files: Iterable[str]) -> None:
        for f in files:
            p = Path(f)
            if p.suffix.lower() in IMAGE_EXTS:
                self.fail(
                    f, "image", f"image file ({p.suffix}) in the tree; records carry no artwork"
                )
            elif any(IMAGE_ROOT.fullmatch(part) for part in p.parts[:-1]):
                root = next(part for part in p.parts[:-1] if IMAGE_ROOT.fullmatch(part))
                self.fail(
                    f,
                    "image",
                    f"inside an image root '{root}/' (DECK.md §6.7.1); "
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
                self.fail(f, "layout", "a file under records/ must be in records/<xx>/<uuid>/")
                continue
            shard, uid = parts[1], parts[2]
            if not SHARD.fullmatch(shard) or not UUID_V4.fullmatch(uid) or uid[:2] != shard:
                self.fail(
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
                self.fail(
                    f,
                    "layout",
                    "a record holds only deck.toml, names/*.toml and surrogate/**/*.toml",
                )
            # The shard is the UUID's prefix, so a UUID can only ever have one directory.
            records.setdefault(uid, f"records/{shard}/{uid}")
        return records

    def check_record(self, uid: str, rdir: str, files: set[str]) -> None:
        deck_path = f"{rdir}/deck.toml"
        if deck_path not in files:
            self.fail(rdir, "layout", "record has no deck.toml")
            return
        manifest = self.load(deck_path)
        if manifest is None:
            return
        deck = manifest.get("deck", {})

        ident = deck.get("identifier")
        if ident != f"{REALM}/deck/{uid}":
            self.fail(
                deck_path,
                "identifier",
                f"identifier is {ident!r}, expected '{REALM}/deck/{uid}' (the directory)",
            )
        if "version" in deck:
            self.fail(
                deck_path,
                "version",
                "[deck].version is stamped by `just build` and must not be in the source",
            )

        # Surrogate files: parse, no thumbhash, note palettes.
        has_palette = False
        for f in files:
            if not f.startswith(f"{rdir}/surrogate/") or not f.endswith(".toml"):
                continue
            s = self.load(f)
            if s is None:
                continue
            if "thumbhash" in s:
                self.fail(f, "thumbhash", "no thumbhash in a record")
            if s.get("palette"):
                has_palette = True
        for f in files:
            if f.startswith(f"{rdir}/names/"):
                self.load(f)

        app = manifest.get("app", {}).get(REALM, {})
        if not isinstance(app, dict):
            self.fail(deck_path, "app", f'[app."{REALM}"] must be a table')
            app = {}
        for k in sorted(set(app) - APP_KEYS):
            self.fail(deck_path, "app", f'unknown key {k!r} in [app."{REALM}"]')

        related = deck.get("related", [])
        surrogate_for = [
            r.get("target")
            for r in related
            if isinstance(r, dict) and r.get("rel") == "surrogate_for"
        ]

        source = app.get("swatch_source")
        if source is not None and source not in SWATCH_SOURCES:
            self.fail(
                deck_path,
                "swatch-source",
                f"swatch_source {source!r} isn't one of {sorted(SWATCH_SOURCES)}",
            )
        if has_palette and source in (None, "none"):
            self.fail(
                deck_path,
                "swatch-source",
                f'a surrogate file has a palette, so [app."{REALM}"].swatch_source must say '
                "where it came from",
            )
        if source == "rights-holder-published":
            url = app.get("swatch_source_url")
            if not (isinstance(url, str) and url.startswith("https://")):
                self.fail(
                    deck_path,
                    "swatch-source",
                    "swatch_source = 'rights-holder-published' needs an https "
                    "swatch_source_url",
                )
        elif "swatch_source_url" in app:
            self.fail(
                deck_path,
                "swatch-source",
                "swatch_source_url only goes with swatch_source = 'rights-holder-published'",
            )
        if source == "open-package" and not surrogate_for:
            self.fail(
                deck_path,
                "swatch-source",
                "swatch_source = 'open-package' needs a surrogate_for relation "
                "naming the package",
            )

        if "rights_status" not in deck:
            self.fail(
                deck_path,
                "rights-status",
                "a record states [deck].rights_status for the artwork (DECK.md §6.9, §8.4)",
            )

        none = app.get("product_ids_none")
        if none is not None and none is not True:
            self.fail(deck_path, "product-ids", "product_ids_none is either true or absent")
        product_ids = deck.get("product_ids") or {}
        if none is True and product_ids:
            self.fail(
                deck_path,
                "product-ids",
                "product_ids_none = true contradicts [deck.product_ids]",
            )
        if not (product_ids or none is True or surrogate_for):
            self.fail(
                deck_path,
                "correspondence",
                "a record needs [deck.product_ids], product_ids_none = true, or a "
                "surrogate_for relation (DECK.md §6.9)",
            )

    # ---- the two tables ----------------------------------------------------------------------

    def table_entries(self, rel: str, data: Toml) -> list[Any]:
        key = TABLES[rel]
        entries = data.get(key, [])
        if not isinstance(entries, list):
            self.fail(rel, "schema", f"'{key}' must be an array of tables ([[{key}]])")
            return []
        return entries

    def base_ref(self) -> str | None:
        refs = [self.base] if self.base is not None else ["main", "origin/main"]
        for ref in refs:
            r = subprocess.run(
                [
                    "git",
                    "-C",
                    str(self.root),
                    "rev-parse",
                    "--verify",
                    "-q",
                    f"{ref}^{{commit}}",
                ],
                capture_output=True,
                check=False,
            )
            if r.returncode == 0:
                return ref
        return None

    def check_append_only(self, rel: str, data: Toml) -> None:
        ref = self.base_ref()
        if ref is None:
            return
        r = subprocess.run(
            ["git", "-C", str(self.root), "show", f"{ref}:{rel}"],
            capture_output=True,
            check=False,
        )
        if r.returncode != 0:
            return  # the base has no such file yet
        try:
            old = tomllib.loads(r.stdout.decode())
        except (tomllib.TOMLDecodeError, UnicodeDecodeError):
            return  # the base's own breakage isn't this PR's to fix
        key = TABLES[rel]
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
            self.fail(
                rel,
                "append-only",
                f"[[{key}]] entry {i + 1} differs from {ref}'s or was removed; "
                "entries may only be added at the end",
            )
        if rel == "decks.toml":
            gone = set(old.get("reserved", [])) - set(data.get("reserved", []))
            if gone:
                self.fail(rel, "append-only", f"reserved names removed: {sorted(gone)}")

    def check_decks_table(
        self, data: Toml, records: dict[str, str], merged_from: dict[str, str]
    ) -> None:
        rel = "decks.toml"
        for k in sorted(set(data) - {"reserved", "deck"}):
            self.fail(rel, "schema", f"unknown top-level key {k!r}")
        reserved = data.get("reserved", [])
        if not (isinstance(reserved, list) and all(isinstance(r, str) for r in reserved)):
            self.fail(rel, "schema", "reserved must be an array of strings")
            reserved = []
        owner: dict[str, Any] = {}
        named: set[Any] = set()
        for i, e in enumerate(self.table_entries(rel, data), 1):
            if not isinstance(e, dict) or set(e) != DECK_ENTRY_KEYS:
                self.fail(rel, "schema", f"[[deck]] {i} must have exactly name, id and added")
                continue
            name, uid, added = e["name"], e["id"], e["added"]
            if not isinstance(name, str) or not SEGMENT.fullmatch(name):
                self.fail(
                    rel,
                    "name",
                    f"[[deck]] {i}: {name!r} isn't a DECK.md §3.5 segment "
                    "(lowercase letters, digits, inner '-')",
                )
            elif name in reserved:
                self.fail(rel, "name", f"[[deck]] {i}: {name!r} is reserved")
            if not isinstance(uid, str) or not UUID_V4.fullmatch(uid):
                self.fail(rel, "schema", f"[[deck]] {i}: id {uid!r} isn't a lowercase UUID v4")
            if type(added) is not datetime.date:
                self.fail(rel, "schema", f"[[deck]] {i}: added must be a TOML local date")
            if isinstance(name, str):
                if name in owner and owner[name] != uid:
                    self.fail(
                        rel,
                        "name",
                        f"[[deck]] {i}: {name!r} already names {owner[name]} "
                        "and a name is never reassigned",
                    )
                owner.setdefault(name, uid)
            if isinstance(uid, str) and uid not in records and uid not in merged_from:
                self.fail(
                    rel, "name", f"[[deck]] {i}: {uid} is neither a record nor merged away"
                )
            named.add(uid)
        for uid, rdir in sorted(records.items()):
            if uid not in named:
                self.fail(rdir, "name", "record has no [[deck]] entry in decks.toml")

    def check_merges(self, data: Toml, records: dict[str, str]) -> dict[str, str]:
        rel = "merged.toml"
        for k in sorted(set(data) - {"merge"}):
            self.fail(rel, "schema", f"unknown top-level key {k!r}")
        into: dict[str, str] = {}
        for i, e in enumerate(self.table_entries(rel, data), 1):
            if not isinstance(e, dict) or set(e) != MERGE_ENTRY_KEYS:
                self.fail(
                    rel,
                    "schema",
                    f"[[merge]] {i} must have exactly from, into, date and reason",
                )
                continue
            a, b = e["from"], e["into"]
            if not all(isinstance(x, str) and UUID_V4.fullmatch(x) for x in (a, b)):
                self.fail(
                    rel, "schema", f"[[merge]] {i}: from and into must be lowercase UUID v4s"
                )
                continue
            if type(e["date"]) is not datetime.date:
                self.fail(rel, "schema", f"[[merge]] {i}: date must be a TOML local date")
            if not isinstance(e["reason"], str) or not e["reason"].strip():
                self.fail(rel, "schema", f"[[merge]] {i}: reason must be a non-empty string")
            if a == b:
                self.fail(rel, "merge", f"[[merge]] {i}: a record can't merge into itself")
                continue
            if a in into:
                self.fail(rel, "merge", f"[[merge]] {i}: {a} was already merged into {into[a]}")
                continue
            if a in records:
                self.fail(
                    records[a],
                    "merge",
                    f"merged into {b} by merged.toml, so its directory must be deleted",
                )
            into[a] = b
        for a, b in into.items():
            seen, cur = [a], b
            while cur in into and cur not in seen:
                seen.append(cur)
                cur = into[cur]
            if cur in seen:
                self.fail(rel, "merge", f"cycle: {' -> '.join(seen + [cur])}")
            elif cur not in records:
                self.fail(rel, "merge", f"{a} resolves to {cur}, which isn't a live record")
        return into

    # ---- all of it ---------------------------------------------------------------------------

    def run(self) -> list[Failure]:
        files = self.files()
        fileset = set(files)
        self.check_images(files)
        records = self.collect_records(files)
        for uid, rdir in sorted(records.items()):
            self.check_record(uid, rdir, fileset)

        merges = self.load("merged.toml")
        merged_from: dict[str, str] = {}
        if merges is not None:
            merged_from = self.check_merges(merges, records)
            self.check_append_only("merged.toml", merges)
        decks = self.load("decks.toml")
        if decks is not None:
            self.check_decks_table(decks, records, merged_from)
            self.check_append_only("decks.toml", decks)
        return self.failures


def check(root: str | Path, base: str | None = None) -> list[Failure]:
    return Checker(root, base).run()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=Path(__file__).resolve().parent.parent)
    ap.add_argument(
        "--base", help="ref the tables must only append to (default: main, origin/main)"
    )
    args = ap.parse_args(argv)
    failures = check(args.root, args.base)
    for f in failures:
        print(f)
    if failures:
        print(f"\n{len(failures)} failure(s)", file=sys.stderr)
        return 1
    print("check: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
