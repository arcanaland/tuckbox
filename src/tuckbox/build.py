"""Build records into deck containers, stamped with a version, and validate them.

For each record, `build` copies the deck root, inserts `version` into `[deck]` right after the
`identifier` line (by text, so comments survive), and writes `<out>/<uuid>.tarotdeck`
(DECK.md §2.4). The version is the number of commits on the base branch that touched the
record's directory, so a record not yet there gets "0", a preview. Then it unpacks the
container again and validates what came out, so the container is what's checked.
"""

import re
import shutil
import tempfile
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from tuckbox.arcana import Diagnostic, validate
from tuckbox.records import base_ref, git, records

MIMETYPE = "application/vnd.arcana-land.tarotdeck+zip"
EPOCH = (1980, 1, 1, 0, 0, 0)  # fixed timestamps, so a container is a function of its record


@dataclass
class Built:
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


def version(root: Path, rdir: Path) -> str:
    ref = base_ref(root)
    if ref is None:
        return "0"
    r = git(root, "rev-list", "--count", ref, "--", str(rdir.relative_to(root)))
    return r.stdout.strip() if r.returncode == 0 else "0"


def stamp(text: str, ver: str) -> str:
    """Insert `version = "<ver>"` after [deck]'s identifier line."""
    deck = re.search(r"^\[deck\][ \t]*(#.*)?$", text, re.MULTILINE)
    if deck is None:
        raise ValueError("no [deck] table")
    nxt = re.search(r"^\s*\[", text[deck.end() :], re.MULTILINE)
    end = deck.end() + (nxt.start() if nxt is not None else len(text) - deck.end())
    m = re.compile(r"^identifier[ \t]*=.*\n", re.MULTILINE).search(text, deck.end(), end)
    if m is None:
        raise ValueError("no identifier line in [deck]")
    if re.compile(r"^version[ \t]*=", re.MULTILINE).search(text, deck.end(), end):
        raise ValueError("[deck] already has a version")
    return text[: m.end()] + f'version = "{ver}"\n' + text[m.end() :]


def pack(src: Path, out: Path) -> None:
    """Write src's files to a §2.4 container: mimetype first and stored, the rest deflated."""
    files = sorted(p for p in src.rglob("*") if p.is_file())
    with zipfile.ZipFile(out, "w") as z:
        info = zipfile.ZipInfo("mimetype", EPOCH)
        info.compress_type = zipfile.ZIP_STORED
        z.writestr(info, MIMETYPE)
        for p in files:
            info = zipfile.ZipInfo(p.relative_to(src).as_posix(), EPOCH)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, p.read_bytes())


def build_one(root: Path, rdir: Path, out_dir: Path) -> Built:
    result = Built(rdir.name, version=version(root, rdir))
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / "stage"
        shutil.copytree(rdir, stage)
        manifest = stage / "deck.toml"
        try:
            manifest.write_text(stamp(manifest.read_text(), result.version))
        except ValueError as e:
            result.error = f"deck.toml: {e}"
            return result
        result.container = out_dir / f"{rdir.name}.tarotdeck"
        pack(stage, result.container)
        unpacked = Path(tmp) / rdir.name
        with zipfile.ZipFile(result.container) as z:
            z.extractall(unpacked)
        result.diagnostics = validate(unpacked)
    return result


def build(
    root: Path, uids: list[str] | None = None, out_dir: Path | None = None
) -> Iterator[Built]:
    """Build each record in `uids` (default: all), yielding each result as it's done."""
    out_dir = out_dir if out_dir is not None else root / "build"
    out_dir.mkdir(parents=True, exist_ok=True)
    found = records(root)
    for uid in uids if uids is not None else list(found):
        if uid not in found:
            yield Built(uid, error="no such record")
            continue
        yield build_one(root, found[uid], out_dir)
