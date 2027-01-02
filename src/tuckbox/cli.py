"""The main `tuckbox` command."""

import sys
import tomllib
from pathlib import Path
from typing import Final

import cyclopts

from tuckbox.arcana import SurrogateReport, SurrogateSourceError, generate_surrogates
from tuckbox.build import BuildReport, OutputInSource, build_records, remove_strays
from tuckbox.changes import RefError, release_notes
from tuckbox.check import check_repository
from tuckbox.manifest import NameFile
from tuckbox.mint import PackageError, UrlNameTaken, mint_from_package, mint_record
from tuckbox.names import NAMES_FILE, TablesInvalid, resolve_names, write_names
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
    found = check_repository(_repository_root_or_exit(), base)
    for f in found:
        print(f)

    failures = [f for f in found if not f.is_warning]
    warnings = len(found) - len(failures)
    if warnings:
        print(f"\n{warnings} warning(s)", file=sys.stderr)

    if failures:
        print(f"\n{len(failures)} failure(s)", file=sys.stderr)
        return EXIT_FAILED

    print("check: ok")
    return EXIT_OK


def _print_surrogates(
    root: Path, record_dir: Path, package: Path, report: SurrogateReport
) -> None:
    print(f"{_display_path(root, record_dir)}/surrogate: {report.written} files from {package}")
    for label in report.skipped:
        print(f"    skipped {label}: no raster image")


def _print_names(root: Path, record_dir: Path, names: dict[str, NameFile]) -> None:
    for file, name_file in names.items():
        path = _display_path(root, record_dir) / "names" / file
        written = name_file.text is not None
        print(f"{path}: {name_file.count} names" if written else f"{path}: not written")
        for what in name_file.left_out:
            print(f"    left out: {what}")
    if any(f.text is not None for f in names.values()):
        print("    next step: move names printed on the cards into deck.toml (DECK.md §7.2)")


@app.command
def new(
    deck: Path | None = None,
    /,
    *,
    swatches: str | None = None,
    title: str | None = None,
    url_name: str | None = None,
) -> int:
    """Add a new record to the database from a deck you have.

    Parameters
    ----------
    deck
        A deck directory or .tarotdeck file.
    swatches
        Where the palettes come from: "owned" (your own copy), "open" (an Arcana Land
        package), "none" (no palettes), or the https:// page where the
        rights holder published the images.
    title
        Instead of a deck, start a record with no package from a skeleton with this title.
    url_name
        The record's name in its decks.arcana.land URL.
    """
    root = _repository_root_or_exit()
    if (deck is None) == (title is None):
        print("new: give a deck, or --title for a deck you have no package of", file=sys.stderr)
        return EXIT_USAGE
    if title is not None and swatches is not None:
        print("new: --swatches needs a deck to take palettes from", file=sys.stderr)
        return EXIT_USAGE

    report = None
    names: dict[str, NameFile] = {}
    try:
        if deck is not None:
            made = mint_from_package(root, deck, swatches, url_name)
            minted, report, names = made.minted, made.surrogates, made.names
        else:
            minted = mint_record(root, title or "", url_name=url_name)
    except (UrlNameTaken, PackageError, SurrogateSourceError) as e:
        print(f"new: {e}", file=sys.stderr)
        return EXIT_FAILED

    print(f"{_display_path(root, minted.directory)}/deck.toml")
    print(f"decks.arcana.land/{minted.url_name} -> {minted.uid}")
    if deck is not None and report is not None:
        _print_surrogates(root, minted.directory, deck, report)
    _print_names(root, minted.directory, names)

    return EXIT_OK


@app.command
def build(*uuids: str, out: Path | None = None, pack: bool = False) -> int:
    """Build the database for release.

    A build of all records also writes names.json, if every record was built and is valid.

    Parameters
    ----------
    uuids
        The records to build. Default: all of them.
    out
        The directory to write the output
    pack
        Also write each record as a .tarotdeck file.
    """
    root = _repository_root_or_exit()
    out = out if out is not None else root / "build"
    (out / NAMES_FILE).unlink(missing_ok=True)  # it's only there after a complete build
    ok = True
    try:
        for report in build_records(root, list(uuids) if uuids else None, out, pack=pack):
            _print_build(root, report)
            ok = ok and report.ok
    except OutputInSource as e:
        print(f"build: {e}", file=sys.stderr)
        return EXIT_USAGE

    if not uuids:
        ok = _build_names(root, out, records_ok=ok)
    return EXIT_OK if ok else EXIT_FAILED


def _print_build(root: Path, report: BuildReport) -> None:
    if report.error is not None or report.directory is None:
        print(f"{report.uid}: {report.error}")
        return

    note = " (preview: not on main yet)" if report.preview else ""
    print(f"{_display_path(root, report.directory)}: version {report.version}{note}")
    if report.container is not None:
        print(f"    packed: {_display_path(root, report.container)}")

    for d in report.diagnostics:
        print(f"    {d.level}[{d.code}] {d.where}: {d.message}")

    if not report.diagnostics:
        print("    valid: no diagnostics")


def _build_names(root: Path, out: Path, *, records_ok: bool) -> bool:
    """Finish a build of all records: drop records that are gone and write names.json."""
    try:
        names = resolve_names(root)
    except TablesInvalid as e:
        for f in e.failures:
            print(f)
        print(f"build: {NAMES_FILE} not written: {e}", file=sys.stderr)
        return False

    remove_strays(out, names.decks)

    if not records_ok:
        print(f"build: {NAMES_FILE} not written: a record failed", file=sys.stderr)
        return False

    print(_display_path(root, write_names(names, out)))
    return True


@app.command
def notes(*, since: str | None = None) -> int:
    """Print release notes for the current commit.

    Parameters
    ----------
    since
        The previous release's tag. Default: none.
    """
    try:
        print(release_notes(_repository_root_or_exit(), since), end="")
    except RefError as e:
        print(f"notes: {e}", file=sys.stderr)
        return EXIT_FAILED

    return EXIT_OK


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

    _print_surrogates(root, record_dir, package, report)
    if report.written and "swatch_source" not in app_table:
        print(f'    next step: set [app."{REALM}"].swatch_source in deck.toml')

    return EXIT_OK
