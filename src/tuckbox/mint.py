"""Mint a record: a UUID v4, a skeleton deck.toml, and its URL name.

The URL name is the title in lowercase with every run of other characters collapsed to `-`.
If it's taken or reserved, the year is appended, then the publisher too. If even
that is taken, nothing is written.
"""

import datetime
import tomllib
import unicodedata
import uuid
from pathlib import Path

from tuckbox.records import REALM, SEGMENT, record_dir


class NameTaken(Exception):
    """Raised when every candidate URL name is taken or reserved. Nothing has been written."""


SKELETON = """\
[deck]
schema_version = "2.0"
name = {name}
identifier = "{realm}/deck/{uid}"
derivation = "surrogate"
redistribution = "none"
{published}
# Required by `tuckbox check`: the artwork's copyright status (DECK.md §8.4). For example
# "https://rightsstatements.org/vocab/InC/1.0/" for a deck in copyright.
# rights_status = ""

# links = [{{ rel = "buy", url = "https://…" }}]  # the rights holder's page (DECK.md §8.7)

# Required by `tuckbox check`, one of: [deck.product_ids] from the box (DECK.md §4.1.4), a
# surrogate_for relation to an Arcana Land package (§4.1.2.2), or product_ids_none = true below.
# [deck.product_ids]
# isbn = ""

# [app."{realm}"]
# swatch_source = "none"  # required once `tuckbox surrogate` has written palettes
# product_ids_none = true  # you looked, and the product carries no identifier
"""


def slug(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    out: list[str] = []
    dash = False
    for c in text:
        if c.isascii() and c.isalnum():
            out.append(c)
            dash = False
        elif not dash:
            out.append("-")
            dash = True
    return "".join(out).strip("-")


def candidates(title: str, year: str | None = None, publisher: str | None = None) -> list[str]:
    base = slug(title)
    if not base:
        return []
    names = [base]
    if year is not None:
        names.append(f"{base}-{slug(year)}")
    if publisher is not None:
        names.append(f"{names[-1]}-{slug(publisher)}")
    return names


def taken(root: Path) -> set[str]:
    with open(root / "decks.toml", "rb") as f:
        data = tomllib.load(f)
    reserved = {str(r) for r in data.get("reserved", [])}
    return reserved | {str(e["name"]) for e in data.get("deck", [])}


def toml_str(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def new(
    root: Path,
    title: str,
    year: str | None = None,
    publisher: str | None = None,
    today: datetime.date | None = None,
) -> tuple[str, str, Path]:
    """Write the record and its decks.toml entry; return (uuid, url name, record dir)."""
    used = taken(root)
    name = next(
        (
            n
            for n in candidates(title, year, publisher)
            if SEGMENT.fullmatch(n) and n not in used
        ),
        None,
    )
    if name is None:
        tried = ", ".join(candidates(title, year, publisher)) or "(nothing usable)"
        raise NameTaken(
            f"every URL name is taken or reserved: {tried}. "
            "Pass a year and a publisher, or choose a name by hand."
        )
    while True:
        uid = str(uuid.uuid4())
        rdir = record_dir(root, uid)
        if not rdir.exists():
            break

    published: list[str] = []
    if year is not None:
        published.append(f"published_date = {toml_str(year)}")
    if publisher is not None:
        published.append(f"publisher = {toml_str(publisher)}")
    rdir.mkdir(parents=True)
    (rdir / "deck.toml").write_text(
        SKELETON.format(
            name=toml_str(title), realm=REALM, uid=uid, published="\n".join(published)
        )
    )

    table = root / "decks.toml"
    text = table.read_text()
    if not text.endswith("\n"):
        text += "\n"
    added = (today or datetime.date.today()).isoformat()
    table.write_text(text + f'\n[[deck]]\nname = "{name}"\nid = "{uid}"\nadded = {added}\n')
    return uid, name, rdir
