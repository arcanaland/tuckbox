"""The `tuckbox` command. It runs from anywhere inside the repository."""

import sys
import tomllib
from pathlib import Path
from typing import Final

import cyclopts

from tuckbox.arcana import SurrogateSourceError, generate_surrogates
from tuckbox.build import build_records
from tuckbox.check import check_repository
from tuckbox.export import count_missing_palettes, write_exports
from tuckbox.mint import UrlNameTaken, mint_record
from tuckbox.records import REALM, RepositoryNotFound, find_records, find_repository_root

EXIT_OK: Final = 0
EXIT_FAILED: Final = 1
EXIT_USAGE: Final = 2

app = cyclopts.App(name="tuckbox", help="Check, add and build tuckbox records.")


def _repository_root_or_exit() -> Path:
    try:
        return find_repository_root(Path.cwd())
    except RepositoryNotFound as e:
        print(f"tuckbox: {e}", file=sys.stderr)
        raise SystemExit(EXIT_USAGE) from e


def _display_path(root: Path, path: Path) -> Path:
    return path.relative_to(root) if path.is_relative_to(root) else path


@app.command
def check(*, base: str | None = None) -> int:
    """Check the records and the two tables. CI runs this on every pull request.

    Parameters
    ----------
    base
        The ref decks.toml and merged.toml may only append to. Default: main, then origin/main.
    """
    failures = check_repository(_repository_root_or_exit(), base)
    for f in failures:
        print(f)
    if failures:
        print(f"\n{len(failures)} failure(s)", file=sys.stderr)
        return EXIT_FAILED
    print("check: ok")
    return EXIT_OK


@app.command
def new(name: str, year: str | None = None, publisher: str | None = None, /) -> int:
    """Add a new record with a skeleton deck.toml, and give it a URL name.

    Parameters
    ----------
    name
        The deck's title, as on the box.
    year
        Appended to the URL name if the title alone is taken.
    publisher
        Appended after the year if that's taken too.
    """
    root = _repository_root_or_exit()
    try:
        minted = mint_record(root, name, year or None, publisher or None)
    except UrlNameTaken as e:
        print(f"new: {e}", file=sys.stderr)
        return EXIT_FAILED
    print(f"{_display_path(root, minted.directory)}/deck.toml")
    print(f"decks.arcana.land/{minted.url_name} -> {minted.uid}")
    return EXIT_OK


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
    root = _repository_root_or_exit()
    ok = True
    for report in build_records(root, list(uuids) if uuids else None, out):
        if report.error is not None or report.container is None:
            print(f"{report.uid}: {report.error}")
            ok = False
            continue
        note = " (preview: not on main yet)" if report.preview else ""
        print(f"{_display_path(root, report.container)}: version {report.version}{note}")
        for d in report.diagnostics:
            print(f"    {d.level}[{d.code}] {d.where}: {d.message}")
        if not report.diagnostics:
            print("    valid: no diagnostics")
        ok = ok and report.ok
    return EXIT_OK if ok else EXIT_FAILED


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
    root = _repository_root_or_exit()
    record_dir = find_records(root).get(record)
    if record_dir is None:
        print(f"surrogate: no record {record}", file=sys.stderr)
        return EXIT_USAGE
    with open(record_dir / "deck.toml", "rb") as f:
        manifest = tomllib.load(f)
    app_table = manifest.get("app", {}).get(REALM, {})
    related = manifest.get("deck", {}).get("related", [])
    targets = [r.get("target") for r in related if r.get("rel") == "surrogate_for"]
    # An open-package record's palettes must come from the very package it names.
    expect_identifier = (
        targets[0] if app_table.get("swatch_source") == "open-package" and targets else None
    )
    try:
        report = generate_surrogates(package.resolve(), record_dir, expect_identifier)
    except SurrogateSourceError as e:
        print(f"surrogate: {e}", file=sys.stderr)
        return EXIT_FAILED
    print(f"{_display_path(root, record_dir)}/surrogate: {report.written} files from {package}")
    for label in report.skipped:
        print(f"    skipped {label}: no raster image")
    if report.written and "swatch_source" not in app_table:
        print(
            f'    now set [app."{REALM}"].swatch_source in deck.toml (tuckbox check needs it)'
        )
    return EXIT_OK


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
    root = _repository_root_or_exit()
    found = find_records(root)
    missing = [u for u in uuids if u not in found]
    if missing:
        print(f"export: no record {', '.join(missing)}", file=sys.stderr)
        return EXIT_USAGE
    record_dirs = [found[u] for u in uuids] if uuids else list(found.values())
    out = out if out is not None else root / "build" / "export"
    for exported in write_exports(record_dirs, out):
        print(
            f"{exported['slug']}: {exported['record']['card_count']} cards, "
            f"{len(exported['backs'])} back(s), "
            f"{count_missing_palettes(exported)} without a palette"
        )
    return EXIT_OK
