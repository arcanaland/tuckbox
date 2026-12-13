"""What's on disk: the files a commit could contain, and their TOML."""

import os
import tomllib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tuckbox.check.failure import INVALID_TOML, MISSING_TABLE, Failure
from tuckbox.records import run_git

type Toml = dict[str, Any]

# Walked when the root isn't a git work tree (the tests); in a work tree, .gitignore decides.
SKIPPED_DIRECTORIES = {
    ".git",
    "WIP",
    "vendor",
    "build",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
}


@dataclass(frozen=True)
class Tree:
    root: Path
    files: tuple[str, ...]

    @classmethod
    def read(cls, root: Path) -> "Tree":
        return cls(root, tuple(list_files(root)))

    def __contains__(self, rel: str) -> bool:
        return rel in self.files

    def under(self, prefix: str) -> Iterator[str]:
        return (f for f in self.files if f.startswith(prefix))

    def load(self, rel: str) -> Toml | Failure:
        """Parse a TOML file under the root, or say why it couldn't be."""
        try:
            with open(self.root / rel, "rb") as f:
                return tomllib.load(f)
        except FileNotFoundError:
            return Failure(rel, MISSING_TABLE, "file not found")
        except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
            return Failure(rel, INVALID_TOML, str(e))


def list_files(root: Path) -> list[str]:
    """Every file a commit could contain: tracked plus untracked-but-not-ignored."""
    ls_files = run_git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    if ls_files.returncode == 0:
        # A file deleted from the work tree but still in the index isn't there to check.
        return sorted(p for p in ls_files.stdout.split("\0") if p and (root / p).exists())
    found: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIPPED_DIRECTORIES]
        rel = Path(dirpath).relative_to(root)
        found += [(rel / f).as_posix() for f in filenames]
    return sorted(found)
