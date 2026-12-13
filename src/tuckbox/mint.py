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

from tuckbox.records import REALM, SEGMENT_PATTERN, record_directory


class UrlNameTaken(Exception):
    """Raised when every candidate URL name is taken or reserved. Nothing has been written."""


# TODO: let's make this a toml file somewhere else
DECK_TOML_SKELETON = """\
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


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    out: list[str] = []
    after_dash = False
    for c in text:
        if c.isascii() and c.isalnum():
            out.append(c)
            after_dash = False
        elif not after_dash:
            out.append("-")
            after_dash = True
    return "".join(out).strip("-")


def url_name_candidates(
    title: str, year: str | None = None, publisher: str | None = None
) -> list[str]:
    title_slug = slugify(title)
    if not title_slug:
        return []
    names = [title_slug]
    if year is not None:
        names.append(f"{title_slug}-{slugify(year)}")
    if publisher is not None:
        names.append(f"{names[-1]}-{slugify(publisher)}")
    return names


def taken_url_names(root: Path) -> set[str]:
    with open(root / "decks.toml", "rb") as f:
        data = tomllib.load(f)
    reserved = {str(r) for r in data.get("reserved", [])}
    return reserved | {str(e["name"]) for e in data.get("deck", [])}


def toml_string_literal(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def mint_record(
    root: Path,
    title: str,
    year: str | None = None,
    publisher: str | None = None,
    today: datetime.date | None = None,
    # TODO: make this a type
) -> tuple[str, str, Path]:
    """Write the record and its decks.toml entry; return (uuid, url name, record dir)."""
    taken_names = taken_url_names(root)
    url_name = next(
        (
            n
            for n in url_name_candidates(title, year, publisher)
            if SEGMENT_PATTERN.fullmatch(n) and n not in taken_names
        ),
        None,
    )
    if url_name is None:
        tried = ", ".join(url_name_candidates(title, year, publisher)) or "(nothing usable)"
        raise UrlNameTaken(
            f"every URL name is taken or reserved: {tried}. "
            "Pass a year and a publisher, or choose a name by hand."
        )
    while True:
        uid = str(uuid.uuid4())
        record_path = record_directory(root, uid)
        if not record_path.exists():
            break

    published: list[str] = []
    if year is not None:
        published.append(f"published_date = {toml_string_literal(year)}")
    if publisher is not None:
        published.append(f"publisher = {toml_string_literal(publisher)}")
    record_path.mkdir(parents=True)
    (record_path / "deck.toml").write_text(
        DECK_TOML_SKELETON.format(
            name=toml_string_literal(title),
            realm=REALM,
            uid=uid,
            published="\n".join(published),
        )
    )

    decks_table = root / "decks.toml"
    text = decks_table.read_text()
    if not text.endswith("\n"):
        text += "\n"
    added = (today or datetime.date.today()).isoformat()
    decks_table.write_text(
        text + f'\n[[deck]]\nname = "{url_name}"\nid = "{uid}"\nadded = {added}\n'
    )
    return uid, url_name, record_path
