"""Write a deck.toml from a source package's manifest."""

import datetime
import json
import re
from collections.abc import Callable, Iterable, Mapping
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

# [deck] keys copied from the package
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


BARE_KEY = re.compile(r"[A-Za-z0-9_-]+")

type Value = (
    str | int | float | bool | datetime.date | datetime.time | list[Value] | dict[str, Value]
)


@dataclass(frozen=True)
class Swatches:
    """Where the record's palettes come from."""

    source: str
    url: str | None = None


@dataclass
class Section:
    """One TOML table."""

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
    match v:
        case bool():  # before int: a bool is an int
            return "true" if v else "false"
        case str():
            return _string(v)
        case int():
            return str(v)
        case float():
            return {"inf": "inf", "-inf": "-inf", "nan": "nan"}.get(repr(v), repr(v))
        case datetime.date() | datetime.time():
            return v.isoformat()
        case list():
            return "[" + ", ".join(_inline(x) for x in v) + "]"
        case {}:  # matches any mapping, so the empty check comes inside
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
    match v:
        case dict():
            return cast(dict[str, Value], v)
        case _:
            return {}


def _list(v: object) -> list[Value]:
    match v:
        case list():
            return cast(list[Value], v)
        case _:
            return []


def _has_rel(entry: Value, rels: frozenset[str]) -> bool:
    match entry:
        case {"rel": str(rel)}:
            return rel in rels
        case _:
            return False


def manifest_from_package(
    source: Mapping[str, object],
    uid: str,
    swatches: Swatches,
    written: set[str],
    always_declarable: Callable[[str], bool],
) -> str:
    """Create a deck.toml file from a source deck"""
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
        r for r in _list(src.get("related")) if _has_rel(r, frozenset({"pattern"}))
    ]
    if swatches.source == "open-package":
        related.append({"rel": "surrogate_for", "target": str(src.get("identifier", ""))})

    if related:
        deck["related"] = related

    links: list[Value] = [lk for lk in _list(src.get("links")) if _has_rel(lk, LINK_RELS)]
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
        if ref in written or always_declarable(ref):
            sections.append(Section(("cards", ref), _without(_table(entry), CARD_DROPPED)))

    backs = _table(source.get("card_backs"))
    match backs.get("default"):
        case str(default) if f"card_backs.{default}" in written:
            sections.append(Section(("card_backs",), {"default": default}))
        case _:
            pass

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

    return dumps(sections, header=["created by tuckbox"])
