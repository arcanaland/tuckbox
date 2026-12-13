"""Mint a new database record"""

import datetime
import tomllib
import unicodedata
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from string import Template

from tuckbox.records import REALM, SEGMENT_PATTERN, record_directory


class UrlNameTaken(Exception):
    """Raised when candidate URL name is taken or reserved."""


DECK_TOML_TEMPLATE = resources.files("tuckbox") / "templates" / "deck.toml"


@dataclass(frozen=True)
class MintedRecord:
    uid: str
    url_name: str
    directory: Path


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


def toml_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"')


def fill_template(template: str, values: Mapping[str, str | None]) -> str:
    """Fill in the placeholders in the template."""
    absent = {key for key, value in values.items() if value is None}
    lines = (
        line
        for line in template.splitlines(keepends=True)
        if absent.isdisjoint(Template(line).get_identifiers())
    )
    present = {key: toml_escape(value) for key, value in values.items() if value is not None}
    return Template("".join(lines)).substitute(present)


def mint_record(
    root: Path,
    title: str,
    year: str | None = None,
    publisher: str | None = None,
    today: datetime.date | None = None,
) -> MintedRecord:
    """Write the record and its decks.toml entry."""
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
            f"every name is taken or reserved: {tried}. "
            "Pass a year and a publisher, or choose a name by hand."
        )

    while True:
        uid = str(uuid.uuid4())
        record_path = record_directory(root, uid)
        if not record_path.exists():
            break

    record_path.mkdir(parents=True)
    values = {
        "name": title,
        "realm": REALM,
        "uid": uid,
        "published_date": year,
        "publisher": publisher,
    }

    (record_path / "deck.toml").write_text(
        fill_template(DECK_TOML_TEMPLATE.read_text(), values)
    )

    decks_table = root / "decks.toml"
    text = decks_table.read_text()

    if not text.endswith("\n"):
        text += "\n"

    added = (today or datetime.date.today()).isoformat()
    decks_table.write_text(
        text + f'\n[[deck]]\nname = "{url_name}"\nid = "{uid}"\nadded = {added}\n'
    )

    return MintedRecord(uid, url_name, record_path)
