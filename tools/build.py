"""Build records into deck containers, stamped with a version, and validate them.

    python3 -I tools/build.py [<uuid>...]

For each record (default: all), copies the deck root, inserts `version` into `[deck]` right
after the `identifier` line (by text, so comments survive), and writes
`build/<uuid>.tarotdeck` (DECK.md §2.4). The version is the number of commits on `main` that
touched the record's directory; a record not yet on `main` gets "0" and is called a preview.

Then it unpacks each container and runs the validator on the result. The validator is
`$TUCKBOX_VALIDATOR`, else cartomancer's build tree beside this repo. Without one, the build
still writes the containers and says it skipped validation. Exits 1 if a record fails to build
or the validator reports an error.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MIMETYPE = "application/vnd.arcana-land.tarotdeck+zip"
DEFAULT_VALIDATOR = ROOT.parent / "cartomancer/build/RelWithDebInfo/src/cartomancer"
EPOCH = (1980, 1, 1, 0, 0, 0)  # fixed timestamps, so a container is a function of its record


def records(root: Path) -> dict[str, Path]:
    return {p.name: p for p in sorted((root / "records").glob("??/*")) if p.is_dir()}


def version(root: Path, rdir: Path) -> str:
    for ref in ("main", "origin/main"):
        r = subprocess.run(
            [
                "git",
                "-C",
                str(root),
                "rev-list",
                "--count",
                ref,
                "--",
                str(rdir.relative_to(root)),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if r.returncode == 0:
            return r.stdout.strip()
    return "0"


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


def validator() -> Path | None:
    v = Path(os.environ.get("TUCKBOX_VALIDATOR") or DEFAULT_VALIDATOR)
    return v if v.is_file() and os.access(v, os.X_OK) else None


def validate(tool: Path, deck_dir: Path) -> bool:
    """Print the validator's full report; return False if it found an error."""
    shown = subprocess.run(
        [str(tool), "validate", "--color", "never", "--level", "pedantic", str(deck_dir)],
        capture_output=True,
        text=True,
        check=False,
    )
    print("    " + (shown.stdout + shown.stderr).strip().replace("\n", "\n    "))
    gate = subprocess.run(
        [str(tool), "validate", "--color", "never", "--level", "error", str(deck_dir)],
        capture_output=True,
        text=True,
        check=False,
    )
    return gate.returncode == 0


def build(root: Path, uids: list[str] | None = None, out_dir: Path | None = None) -> bool:
    out_dir = out_dir if out_dir is not None else root / "build"
    out_dir.mkdir(exist_ok=True)
    found = records(root)
    wanted = uids if uids is not None else list(found)
    tool = validator()
    ok = True
    if tool is None:
        print(
            f"build: no validator at {DEFAULT_VALIDATOR} or $TUCKBOX_VALIDATOR; "
            "skipping validation"
        )
    for uid in wanted:
        if uid not in found:
            print(f"{uid}: no such record")
            ok = False
            continue
        rdir = found[uid]
        ver = version(root, rdir)
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp) / "stage"
            shutil.copytree(rdir, stage)
            try:
                (stage / "deck.toml").write_text(stamp((stage / "deck.toml").read_text(), ver))
            except ValueError as e:
                print(f"{rdir.relative_to(root)}/deck.toml: build: {e}")
                ok = False
                continue
            out = out_dir / f"{uid}.tarotdeck"
            pack(stage, out)
            note = " (preview: not on main yet)" if ver == "0" else ""
            shown = out.relative_to(root) if out.is_relative_to(root) else out
            print(f"{shown}: version {ver}{note}")
            if tool is not None:
                unpacked = Path(tmp) / uid
                with zipfile.ZipFile(out) as z:
                    z.extractall(unpacked)
                ok = validate(tool, unpacked) and ok
    return ok


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    return 0 if build(ROOT, argv if argv else None) else 1


if __name__ == "__main__":
    sys.exit(main())
