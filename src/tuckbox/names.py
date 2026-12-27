"""The names.json file"""

import json
from dataclasses import dataclass, field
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
    # withdrawn UUID -> date; always empty until records can be withdrawn
    tombstones: dict[str, str] = field(default_factory=dict)

    def to_json(self) -> str:
        document = {
            "format": NAMES_FORMAT,
            "decks": dict(sorted(self.decks.items())),
            "names": dict(sorted(self.names.items())),
            "merged": dict(sorted(self.merged.items())),
            "tombstones": dict(sorted(self.tombstones.items())),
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
        decks={e.id: e.name for e in entries if e.id in database.record_dirs},
        names={e.name: live(e.id) for e in entries},
        merged={uid: live(uid) for uid in into},
        reserved=list(database.decks.reserved),
    )


def write_names(names: Names, out_dir: Path) -> Path:
    path = out_dir / NAMES_FILE
    path.write_text(names.to_json(), encoding="utf-8")
    return path
