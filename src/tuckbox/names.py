"""names.json: which record each URL name and each merged-away UUID means.

The rules that turn decks.toml and merged.toml into answers live here, so a consumer looks
names up and never follows a merge itself (docs/DATABASE.md §7).
"""

import json
from dataclasses import dataclass
from pathlib import Path

from tuckbox.check import model
from tuckbox.check.failure import Failure
from tuckbox.check.rules import tables

NAMES_FILE = "names.json"
NAMES_FORMAT = "land.arcana.decks/names/1"


class TablesInvalid(Exception):
    """decks.toml or merged.toml breaks a rule, so names can't be resolved."""

    def __init__(self, failures: list[Failure]) -> None:
        super().__init__(f"{len(failures)} failure(s) in decks.toml and merged.toml")
        self.failures = failures


@dataclass(frozen=True)
class Names:
    decks: dict[str, str]  # live UUID -> current name
    names: dict[str, str]  # every name ever given -> live UUID
    merged: dict[str, str]  # merged-away UUID -> live UUID
    reserved: list[str]

    def to_json(self) -> str:
        document = {
            "format": NAMES_FORMAT,
            "decks": dict(sorted(self.decks.items())),
            "names": dict(sorted(self.names.items())),
            "merged": dict(sorted(self.merged.items())),
            "reserved": sorted(self.reserved),
        }
        return json.dumps(document, indent=2) + "\n"


def resolve_names(root: Path) -> Names:
    database, found = model.build(root)
    failures = [f for f in found if f.path in (tables.DECKS, tables.MERGED)]
    for rule in tables.RULES:
        failures += rule(database)
    if failures or database.decks is None:
        raise TablesInvalid(sorted(failures))

    into = database.merged_into

    def live(uid: str) -> str:
        while uid in into:  # the table rules passed, so this ends at a live record
            uid = into[uid]
        return uid

    entries = [e for _, e in database.decks.entries]
    return Names(
        # A record's last entry wins: it's the current name
        decks={e.id: e.name for e in entries if e.id in database.record_dirs},
        names={e.name: live(e.id) for e in entries},
        merged={uid: live(uid) for uid in into},
        reserved=list(database.decks.reserved),
    )


def write_names(names: Names, out_dir: Path) -> Path:
    path = out_dir / NAMES_FILE
    path.write_text(names.to_json(), encoding="utf-8")
    return path
