"""What changed in the database between two commits, as release notes."""

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from tuckbox.records import run_git


class RefError(Exception):
    """A commit can't be read, or has no database in it."""


@dataclass(frozen=True)
class Record:
    title: str
    url_name: str
    tree: str  # the git tree of the record's directory, which changes when any file does

    def label(self) -> str:
        return f"{self.title} (`{self.url_name}`)"


@dataclass
class Snapshot:
    records: dict[str, Record] = field(default_factory=dict)  # live records, by UUID
    merged: dict[str, str] = field(default_factory=dict)


def _git(root: Path, *args: str) -> str:
    result = run_git(root, *args)
    if result.returncode != 0:
        raise RefError(result.stderr.strip())
    return result.stdout


def read_snapshot(root: Path, ref: str) -> Snapshot:
    """The database as it was at `ref`."""
    decks = tomllib.loads(_git(root, "show", f"{ref}:decks.toml")).get("deck", [])
    merges = tomllib.loads(_git(root, "show", f"{ref}:merged.toml")).get("merge", [])
    url_names = {entry["id"]: entry["name"] for entry in decks}  # the last entry wins

    snapshot = Snapshot(merged={merge["from"]: merge["into"] for merge in merges})
    for line in _git(root, "ls-tree", "-r", "-t", "-d", ref, "--", "records/").splitlines():
        info, path = line.split("\t")
        parts = path.split("/")
        if len(parts) != 3:
            continue
        uid = parts[2]
        manifest = tomllib.loads(_git(root, "show", f"{ref}:{path}/deck.toml"))
        snapshot.records[uid] = Record(
            manifest["deck"]["name"], url_names[uid], info.split()[2]
        )
    return snapshot


def release_notes(root: Path, since: str | None, ref: str = "HEAD") -> str:
    """Markdown listing what changed after `since`, or every record if there's no `since`."""
    new = read_snapshot(root, ref)
    old = read_snapshot(root, since) if since is not None else Snapshot()

    kept = [
        (old.records[uid], record) for uid, record in new.records.items() if uid in old.records
    ]
    sections = {
        "Added": [r.label() for uid, r in new.records.items() if uid not in old.records],
        "Corrected": [now.label() for then, now in kept if now.tree != then.tree],
        "Renamed": [
            f"`{then.url_name}` is now `{now.url_name}`"
            for then, now in kept
            if now.url_name != then.url_name
        ],
        "Merged": [
            f"`{uid}` into `{into}`"
            for uid, into in new.merged.items()
            if uid not in old.merged
        ],
    }

    count = len(new.records)
    lines = [f"{count} {'record' if count == 1 else 'records'}."]
    for title, items in sections.items():
        if items:
            lines += ["", f"## {title}", "", *(f"- {item}" for item in sorted(items))]
    if since is not None and not any(sections.values()):
        lines += ["", f"No record changed since {since}."]
    return "\n".join(lines) + "\n"
