"""Build records into deck directories, stamped with a version, and validate them.

For each record, `build_records` copies the deck root to `<out>/records/<shard>/<uuid>/`, the
path it has in the source tree, and inserts `version` into `[deck]` right after the `identifier`
line (by text, so comments survive). The version is the number of commits on the base branch
that touched the record's directory, so a record not yet there gets "0", a preview. Then it
validates the copy. With `pack`, it also writes `<out>/<uuid>.tarotdeck` (DECK.md §2.4).
"""

import re
import shutil
import zipfile
from collections.abc import Collection, Iterator
from dataclasses import dataclass, field
from pathlib import Path

from tuckbox.arcana import Diagnostic, validate_deck
from tuckbox.records import (
    UUID_V4_PATTERN,
    find_records,
    record_directory,
    resolve_base_ref,
    run_git,
)

CONTAINER_MIMETYPE = "application/vnd.arcana-land.tarotdeck+zip"
ZIP_TIMESTAMP = (
    1980,
    1,
    1,
    0,
    0,
    0,
)  # fixed timestamps, so a container is a function of its record


class OutputInSource(Exception):
    """The output directory would put built records over the source ones."""


@dataclass
class BuildReport:
    uid: str
    directory: Path | None = None
    container: Path | None = None  # set when it was packed
    version: str = "0"
    diagnostics: list[Diagnostic] = field(default_factory=list)
    error: str | None = None  # set when nothing was built

    @property
    def preview(self) -> bool:
        return self.version == "0"

    @property
    def ok(self) -> bool:
        return self.error is None and not any(d.is_error for d in self.diagnostics)


def record_version(root: Path, record_dir: Path) -> str:
    ref = resolve_base_ref(root)
    if ref is None:
        return "0"
    rev_list = run_git(
        root, "rev-list", "--count", ref, "--", str(record_dir.relative_to(root))
    )
    return rev_list.stdout.strip() if rev_list.returncode == 0 else "0"


def stamp_version(text: str, version: str) -> str:
    """Insert `version = "<version>"` after [deck]'s identifier line."""
    deck_header = re.search(r"^\[deck\][ \t]*(#.*)?$", text, re.MULTILINE)
    if deck_header is None:
        raise ValueError("no [deck] table")
    next_table = re.search(r"^\s*\[", text[deck_header.end() :], re.MULTILINE)
    deck_end = deck_header.end() + (
        next_table.start() if next_table is not None else len(text) - deck_header.end()
    )
    identifier_line = re.compile(r"^identifier[ \t]*=.*\n", re.MULTILINE).search(
        text, deck_header.end(), deck_end
    )
    if identifier_line is None:
        raise ValueError("no identifier line in [deck]")
    if re.compile(r"^version[ \t]*=", re.MULTILINE).search(text, deck_header.end(), deck_end):
        raise ValueError("[deck] already has a version")
    return (
        text[: identifier_line.end()]
        + f'version = "{version}"\n'
        + text[identifier_line.end() :]
    )


def pack_container(source_dir: Path, container: Path) -> None:
    """Write `source_dir`'s files to a §2.4 container: mimetype first and stored, the rest
    deflated."""
    files = sorted(p for p in source_dir.rglob("*") if p.is_file())
    with zipfile.ZipFile(container, "w") as z:
        info = zipfile.ZipInfo("mimetype", ZIP_TIMESTAMP)
        info.compress_type = zipfile.ZIP_STORED
        z.writestr(info, CONTAINER_MIMETYPE)
        for p in files:
            info = zipfile.ZipInfo(p.relative_to(source_dir).as_posix(), ZIP_TIMESTAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, p.read_bytes())


def build_record(root: Path, record_dir: Path, out_dir: Path, *, pack: bool) -> BuildReport:
    uid = record_dir.name
    report = BuildReport(uid, version=record_version(root, record_dir))
    target = record_directory(out_dir, uid)
    container = out_dir / f"{uid}.tarotdeck"
    # Nothing from an earlier build may survive, a package from before a rebuild included
    shutil.rmtree(target, ignore_errors=True)
    container.unlink(missing_ok=True)

    try:
        stamped = stamp_version((record_dir / "deck.toml").read_text(), report.version)
    except ValueError as e:
        report.error = f"deck.toml: {e}"
        return report

    shutil.copytree(record_dir, target)
    (target / "deck.toml").write_text(stamped)
    report.directory = target
    report.diagnostics = validate_deck(target)
    if pack:
        pack_container(target, container)
        report.container = container
    return report


def build_records(
    root: Path,
    uids: list[str] | None = None,
    out_dir: Path | None = None,
    *,
    pack: bool = False,
) -> Iterator[BuildReport]:
    """Build each record in `uids` (default: all), yielding each result as it's done."""
    out_dir = out_dir if out_dir is not None else root / "build"
    source = (root / "records").resolve()
    built = (out_dir / "records").resolve()
    if built == source or source in built.parents:
        raise OutputInSource(f"{out_dir} would overwrite the source records")

    out_dir.mkdir(parents=True, exist_ok=True)
    found = find_records(root)
    for uid in uids if uids is not None else list(found):
        if uid not in found:
            yield BuildReport(uid, error="no such record")
            continue
        yield build_record(root, found[uid], out_dir, pack=pack)


def remove_strays(out_dir: Path, live: Collection[str]) -> None:
    """Delete built records that aren't live any more, such as merged ones."""
    for uid, directory in find_records(out_dir).items():
        if UUID_V4_PATTERN.fullmatch(uid) and uid not in live:
            shutil.rmtree(directory)
            if not any(directory.parent.iterdir()):
                directory.parent.rmdir()
    for container in out_dir.glob("*.tarotdeck"):
        if UUID_V4_PATTERN.fullmatch(container.stem) and container.stem not in live:
            container.unlink()
