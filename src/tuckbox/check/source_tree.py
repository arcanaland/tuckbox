"""The source tree of the database on disk."""

import tomllib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tuckbox.records import run_git

type Toml = dict[str, Any]


class NotAWorkTree(Exception):
    """The root isn't in a git work tree."""


@dataclass(frozen=True)
class SourceTree:
    root: Path
    files: tuple[str, ...]

    @classmethod
    def read(cls, root: Path) -> "SourceTree":
        return cls(root, tuple(_list_files(root)))

    def __contains__(self, rel: str) -> bool:
        return rel in self.files

    def under(self, prefix: str) -> Iterator[str]:
        return (f for f in self.files if f.startswith(prefix))

    def load(self, rel: str) -> Toml:
        """Parse a TOML file"""
        with open(self.root / rel, "rb") as f:
            return tomllib.load(f)


def _list_files(root: Path) -> list[str]:
    """Every file a commit could contain"""
    ls_files = run_git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")

    if ls_files.returncode != 0:
        raise NotAWorkTree(f"{root}: {ls_files.stderr.strip()}")

    return sorted(p for p in ls_files.stdout.split("\0") if p and (root / p).exists())
