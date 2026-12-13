"""Where records live, and the identifiers and names that key them."""

import re
import subprocess
from pathlib import Path

REALM = "land.arcana.decks"
UUID_V4_PATTERN = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}"
)
SHARD_PATTERN = re.compile(r"[0-9a-f]{2}")
# DECK.md §3.5: segment = segment-char [ *( segment-char / "-" ) segment-char ]
SEGMENT_PATTERN = re.compile(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?")
# The branch the two tables append to and a record's version counts commits on. A pull
# request's checkout in CI has only the remote's copy.
BASE_REFS = ("main", "origin/main")


class RepositoryNotFound(Exception):
    """Raised when no directory above the start holds decks.toml."""


def deck_identifier(uid: str) -> str:
    return f"{REALM}/deck/{uid}"


def record_directory(root: Path, uid: str) -> Path:
    return root / "records" / uid[:2] / uid


def find_records(root: Path) -> dict[str, Path]:
    """Every record directory on disk, by UUID. `check` says whether each is well formed."""
    return {p.name: p for p in sorted((root / "records").glob("??/*")) if p.is_dir()}


def find_repository_root(start: Path) -> Path:
    """The nearest directory at or above `start` that holds decks.toml."""
    for directory in (start.resolve(), *start.resolve().parents):
        if (directory / "decks.toml").is_file():
            return directory
    raise RepositoryNotFound(f"no decks.toml in {start} or any directory above it")


def run_git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True, check=False
    )


def resolve_base_ref(root: Path, base: str | None = None) -> str | None:
    """`base` if given, else the first of BASE_REFS that names a commit; None if none does."""
    for ref in (base,) if base is not None else BASE_REFS:
        if run_git(root, "rev-parse", "--verify", "-q", f"{ref}^{{commit}}").returncode == 0:
            return ref
    return None
