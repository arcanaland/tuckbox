"""The `tuckbox` command. It runs from anywhere inside the repository."""

import sys
import tomllib
from pathlib import Path
from typing import Final

import cyclopts

from tuckbox import arcana, mint
from tuckbox import build as building
from tuckbox import check as checking
from tuckbox import export as exporting
from tuckbox.records import REALM, NotARepo, find_root, records

OK: Final = 0
FAILED: Final = 1
USAGE: Final = 2

app = cyclopts.App(name="tuckbox", help="Check, mint and build tuckbox records.")


def _root() -> Path:
    try:
        return find_root(Path.cwd())
    except NotARepo as e:
        print(f"tuckbox: {e}", file=sys.stderr)
        raise SystemExit(USAGE) from e


def _shown(root: Path, path: Path) -> Path:
    return path.relative_to(root) if path.is_relative_to(root) else path


@app.command
def check(*, base: str | None = None) -> int:
    """Check the records and the two tables. CI runs this on every pull request.

    Parameters
    ----------
    base
        The ref decks.toml and merged.toml may only append to. Default: main, then origin/main.
    """
    failures = checking.check(_root(), base)
    for f in failures:
        print(f)
    if failures:
        print(f"\n{len(failures)} failure(s)", file=sys.stderr)
        return FAILED
    print("check: ok")
    return OK


@app.command
def new(name: str, year: str | None = None, publisher: str | None = None, /) -> int:
    """Mint a record with a skeleton deck.toml, and give it a URL name.

    Parameters
    ----------
    name
        The deck's title, as on the box.
    year
        Appended to the URL name if the title alone is taken.
    publisher
        Appended after the year if that's taken too.
    """
    root = _root()
    try:
        uid, url_name, rdir = mint.new(root, name, year or None, publisher or None)
    except mint.NameTaken as e:
        print(f"new: {e}", file=sys.stderr)
        return FAILED
    print(f"{_shown(root, rdir)}/deck.toml")
    print(f"decks.arcana.land/{url_name} -> {uid}")
    return OK


@app.command
def build(*uuids: str, out: Path | None = None) -> int:
    """Stamp each record's version, pack it as a .tarotdeck and validate it with libarcana.

    Parameters
    ----------
    uuids
        The records to build. Default: all of them.
    out
        Where the containers go. Default: build/ at the repository root.
    """
    root = _root()
    ok = True
    for b in building.build(root, list(uuids) if uuids else None, out):
        if b.error is not None or b.container is None:
            print(f"{b.uid}: {b.error}")
            ok = False
            continue
        note = " (preview: not on main yet)" if b.preview else ""
        print(f"{_shown(root, b.container)}: version {b.version}{note}")
        for d in b.diagnostics:
            print(f"    {d.level}[{d.code}] {d.where}: {d.message}")
        if not b.diagnostics:
            print("    valid: no diagnostics")
        ok = ok and b.ok
    return OK if ok else FAILED


@app.command
def surrogate(package: Path, record: str, /) -> int:
    """Replace a record's palettes with ones libarcana extracts from a deck package's images.

    The package's images are read in memory and never copied. Only surrogate/**/*.toml is
    written: the record's deck.toml, including its swatch_source, is yours to keep true.

    Parameters
    ----------
    package
        A deck directory with raster images: an Arcana Land package or your own scan.
    record
        The record's UUID.
    """
    root = _root()
    rdir = records(root).get(record)
    if rdir is None:
        print(f"surrogate: no record {record}", file=sys.stderr)
        return USAGE
    with open(rdir / "deck.toml", "rb") as f:
        manifest = tomllib.load(f)
    app_table = manifest.get("app", {}).get(REALM, {})
    related = manifest.get("deck", {}).get("related", [])
    targets = [r.get("target") for r in related if r.get("rel") == "surrogate_for"]
    # An open-package record's palettes must come from the very package it names.
    expect = (
        targets[0] if app_table.get("swatch_source") == "open-package" and targets else None
    )
    try:
        result = arcana.extract(package.resolve(), rdir, expect)
    except arcana.ExtractError as e:
        print(f"surrogate: {e}", file=sys.stderr)
        return FAILED
    print(f"{_shown(root, rdir)}/surrogate: {result.written} files from {package}")
    for label in result.skipped:
        print(f"    skipped {label}: no raster image")
    if result.written and "swatch_source" not in app_table:
        print(
            f'    now set [app."{REALM}"].swatch_source in deck.toml (tuckbox check needs it)'
        )
    return OK


@app.command
def export(*uuids: str, out: Path | None = None) -> int:
    """Export records to JSON for the deck-page workbench.

    Parameters
    ----------
    uuids
        The records to export. Default: all of them.
    out
        Default: build/export/ at the repository root.
    """
    root = _root()
    found = records(root)
    missing = [u for u in uuids if u not in found]
    if missing:
        print(f"export: no record {', '.join(missing)}", file=sys.stderr)
        return USAGE
    dirs = [found[u] for u in uuids] if uuids else list(found.values())
    for d in exporting.write(dirs, out if out is not None else root / "build" / "export"):
        print(
            f"{d['slug']}: {d['record']['card_count']} cards, {len(d['backs'])} back(s), "
            f"{exporting.missing_palettes(d)} without a palette"
        )
    return OK
