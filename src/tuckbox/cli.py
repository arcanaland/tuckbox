"""The main `tuckbox` command."""

import sys
import tomllib
from pathlib import Path
from typing import Final

import cyclopts

from tuckbox.arcana import SurrogateSourceError, generate_surrogates
from tuckbox.build import build_records
from tuckbox.check import check_repository
from tuckbox.mint import UrlNameTaken, mint_record
from tuckbox.records import REALM, RepositoryNotFound, find_records, find_repository_root

EXIT_OK: Final = 0
EXIT_FAILED: Final = 1
EXIT_USAGE: Final = 2

app = cyclopts.App(name="tuckbox", help="Tuckbox is an open database of tarot decks.")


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
    """Check the database records and main tables.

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
    """Add a new record to the database.

    Parameters
    ----------
    name
        The deck's title
    year
        Year the deck was published
    publisher
        Publisher of the deck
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
    """Package database records into .tarotdeck artifacts

    Parameters
    ----------
    uuids
        The records to build. Default: all of them.
    out
        The directory to write the output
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
    """Generate color palettes from a deck and write them to a record

    Parameters
    ----------
    package
        A deck directory with raster images such as an Arcana Land package or your own scan.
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

    # An open-package record's palettes must come from its target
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
        print(f'    next step: set [app."{REALM}"].swatch_source in deck.toml')

    return EXIT_OK
