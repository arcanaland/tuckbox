"""Build records into deck containers, stamped with a version, and validate them.

For each record, `build_records` copies the deck root, inserts `version` into `[deck]` right
after the `identifier` line (by text, so comments survive), and writes
`<out>/<uuid>.tarotdeck` (DECK.md §2.4). The version is the number of commits on the base
branch that touched the record's directory, so a record not yet there gets "0", a preview.
Then it unpacks the container again and validates what came out, so the container is what's
checked.
"""

import re
import shutil
import tempfile
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from tuckbox.arcana import Diagnostic, validate_deck
from tuckbox.records import find_records, resolve_base_ref, run_git

CONTAINER_MIMETYPE = "application/vnd.arcana-land.tarotdeck+zip"
ZIP_TIMESTAMP = (
    1980,
    1,
    1,
    0,
    0,
    0,
)  # fixed timestamps, so a container is a function of its record


@dataclass
class BuildReport:
    uid: str
    container: Path | None = None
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


def build_record(root: Path, record_dir: Path, out_dir: Path) -> BuildReport:
    report = BuildReport(record_dir.name, version=record_version(root, record_dir))
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / "stage"
        shutil.copytree(record_dir, stage)
        manifest = stage / "deck.toml"
        try:
            manifest.write_text(stamp_version(manifest.read_text(), report.version))
        except ValueError as e:
            report.error = f"deck.toml: {e}"
            return report
        report.container = out_dir / f"{record_dir.name}.tarotdeck"
        pack_container(stage, report.container)
        unpacked = Path(tmp) / record_dir.name
        with zipfile.ZipFile(report.container) as z:
            z.extractall(unpacked)
        report.diagnostics = validate_deck(unpacked)
    return report


def build_records(
    root: Path, uids: list[str] | None = None, out_dir: Path | None = None
) -> Iterator[BuildReport]:
    """Build each record in `uids` (default: all), yielding each result as it's done."""
    out_dir = out_dir if out_dir is not None else root / "build"
    out_dir.mkdir(parents=True, exist_ok=True)
    found = find_records(root)
    for uid in uids if uids is not None else list(found):
        if uid not in found:
            yield BuildReport(uid, error="no such record")
            continue
        yield build_record(root, found[uid], out_dir)
