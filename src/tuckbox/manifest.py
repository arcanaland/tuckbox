"""Write a record's deck.toml from a source package's manifest.

`record_manifest` decides what crosses from the package to the record and `dumps` writes it.
Facts cross; prose, paths to artwork, the package's own identity and other people's tables
don't.
"""

import datetime
import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Final, cast

from tuckbox.records import REALM, deck_identifier

SWATCH_SOURCES: Final = (
    "packager-owned-copy",
    "rights-holder-published",
    "open-package",
    "none",
)
RIGHTS_PLACEHOLDER: Final = "https://rightsstatements.org/vocab/CNE/1.0/"

# [deck] keys copied from the package, in the order the record writes them.
DECK_FACTS: Final = (
    "creator",
    "artist",
    "published_date",
    "publisher",
    "copyright",
    "rights_status",
    "pips",
    "artwork_language",
    "aspect_ratio",
    "card_size_mm",
)
DECK_FACTS_AFTER_LINKS: Final = ("tags", "content_rating", "origin")
LINK_RELS: Final = frozenset({"homepage", "buy", "artist", "publisher"})
CARD_DROPPED: Final = frozenset({"image", "alt_text"})
BACK_DROPPED: Final = frozenset({"image", "alt_text", "description"})
STRUCTURE_TABLES: Final = ("suits", "ranks", "minor_arcana", "excluded_cards")

STANDARD_SUITS: Final = ("wands", "cups", "swords", "pentacles")
STANDARD_RANKS: Final = (
    *("ace", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"),
    *("page", "knight", "queen", "king"),
)
STANDARD_SLOTS: Final = frozenset(
    [f"major_arcana.{n:02d}" for n in range(22)]
    + [f"minor_arcana.{s}.{r}" for s in STANDARD_SUITS for r in STANDARD_RANKS]
)

BARE_KEY = re.compile(r"[A-Za-z0-9_-]+")

type Value = (
    str | int | float | bool | datetime.date | datetime.time | list[Value] | dict[str, Value]
)


@dataclass(frozen=True)
class Swatches:
    """Where the record's palettes come from: one of SWATCH_SOURCES, and a URL for one."""

    source: str
    url: str | None = None


@dataclass
class Section:
    """One TOML table: its header path, its values, and comments to put above some keys."""

    path: tuple[str, ...]
    values: dict[str, Value]
    comments: dict[str, list[str]] = field(default_factory=dict)
    trailer: list[str] = field(default_factory=list)


def _key(k: str) -> str:
    return k if BARE_KEY.fullmatch(k) else _string(k)


def _string(s: str) -> str:
    # A JSON string is a TOML basic string, but for DEL, which TOML wants escaped.
    return json.dumps(s, ensure_ascii=False).replace("\x7f", "\\u007f")


def _inline(v: Value) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, str):
        return _string(v)
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return {"inf": "inf", "-inf": "-inf", "nan": "nan"}.get(repr(v), repr(v))
    if isinstance(v, datetime.date | datetime.time):
        return v.isoformat()
    if isinstance(v, list):
        return "[" + ", ".join(_inline(x) for x in v) + "]"
    if not v:
        return "{}"
    return "{ " + ", ".join(f"{_key(k)} = {_inline(x)}" for k, x in v.items()) + " }"


def dumps(sections: Iterable[Section], header: Iterable[str] = ()) -> str:
    """Write sections as TOML, every value inside a section inline."""
    blocks = ["".join(f"# {line}\n" for line in header)]
    for s in sections:
        lines = ["[" + ".".join(_key(p) for p in s.path) + "]"]
        for k, v in s.values.items():
            lines += [f"# {c}" for c in s.comments.get(k, [])]
            lines.append(f"{_key(k)} = {_inline(v)}")
        lines += [f"# {c}" for c in s.trailer]
        blocks.append("\n".join(lines) + "\n")
    return "\n".join(b for b in blocks if b)


def _without(table: Mapping[str, Value], dropped: frozenset[str]) -> dict[str, Value]:
    return {k: v for k, v in table.items() if k not in dropped}


def _table(v: object) -> dict[str, Value]:
    return cast(dict[str, Value], v) if isinstance(v, dict) else {}


def _list(v: object) -> list[Value]:
    return cast(list[Value], v) if isinstance(v, list) else []


def record_manifest(
    source: Mapping[str, object], uid: str, swatches: Swatches, written: set[str]
) -> str:
    """The record's deck.toml for the package whose parsed deck.toml is `source`.

    `written` holds the labels of the surrogate files the record has, as
    `SurrogateReport.labels` gives them.
    """
    src = _table(source.get("deck"))
    deck: dict[str, Value] = {
        "schema_version": "2.0",
        "name": src.get("name", ""),
        "identifier": deck_identifier(uid),
        "license": "CC0-1.0",
    }
    for k in DECK_FACTS:
        if k in src:
            deck[k] = src[k]
    deck.setdefault("rights_status", RIGHTS_PLACEHOLDER)
    deck["redistribution"] = "none"
    deck["derivation"] = "surrogate"

    related: list[Value] = [
        r
        for r in _list(src.get("related"))
        if isinstance(r, dict) and r.get("rel") == "pattern"
    ]
    if swatches.source == "open-package":
        related.append({"rel": "surrogate_for", "target": str(src.get("identifier", ""))})
    if related:
        deck["related"] = related

    links: list[Value] = [
        lk
        for lk in _list(src.get("links"))
        if isinstance(lk, dict) and lk.get("rel") in LINK_RELS
    ]
    if links:
        deck["links"] = links

    for k in DECK_FACTS_AFTER_LINKS:
        if k in src:
            deck[k] = src[k]

    comments = {}
    if deck["rights_status"] == RIGHTS_PLACEHOLDER:
        comments["rights_status"] = [
            "Replace with the artwork's copyright status, such as",
            '"https://rightsstatements.org/vocab/InC/1.0/" for a deck in copyright.',
        ]
    sections = [Section(("deck",), deck, comments)]

    product_ids = _table(src.get("product_ids"))
    if product_ids:
        sections.append(Section(("deck", "product_ids"), product_ids))
    elif swatches.source != "open-package":
        sections[0].trailer = [
            "",
            "Add the product's identifiers if it has any, such as an ISBN:",
            "[deck.product_ids]",
            'isbn = "…"',
        ]

    for ref, entry in _table(source.get("cards")).items():
        if ref in STANDARD_SLOTS or ref in written:
            sections.append(Section(("cards", ref), _without(_table(entry), CARD_DROPPED)))

    backs = _table(source.get("card_backs"))
    default = backs.get("default")
    if isinstance(default, str) and f"card_backs.{default}" in written:
        sections.append(Section(("card_backs",), {"default": default}))
    for key, design in _table(backs.get("designs")).items():
        if f"card_backs.{key}" in written:
            sections.append(
                Section(("card_backs", "designs", key), _without(_table(design), BACK_DROPPED))
            )

    for name in STRUCTURE_TABLES:
        if table := _table(source.get(name)):
            sections.append(Section((name,), table))

    app: dict[str, Value] = {"swatch_source": swatches.source}
    if swatches.url is not None:
        app["swatch_source_url"] = swatches.url
    sections.append(Section(("app", REALM), app))

    return dumps(sections, header=["made by tuckbox new"])
