"""Draft of tuckbox's export: surrogate decks in, one JSON per deck out.

Reads only deck.toml, names/*.toml and surrogate/**/*.toml. Never opens an image.
Writes <out>/<slug>.json, plus <out>/decks.js so the workbench's index.html works from file://
with no server. Not wired into `build`: it's the start of the Catalog step.

What the page computes (hue sort, pooled strips, normalizing by weight sum) is NOT stored here:
Those follow from `palette` and `palette_weights` alone.
"""

import json
import tomllib
from pathlib import Path
from typing import Any

type Toml = dict[str, Any]

REFERENCE_MAJOR_NAMES = [
    "The Fool",
    "The Magician",
    "The High Priestess",
    "The Empress",
    "The Emperor",
    "The Hierophant",
    "The Lovers",
    "The Chariot",
    "Strength",
    "The Hermit",
    "Wheel of Fortune",
    "Justice",
    "The Hanged Man",
    "Death",
    "Temperance",
    "The Devil",
    "The Tower",
    "The Star",
    "The Moon",
    "The Sun",
    "Judgement",
    "The World",
]
SUITS = ["wands", "cups", "swords", "pentacles"]
REFERENCE_SUIT_NAMES = {
    "wands": "Wands",
    "cups": "Cups",
    "swords": "Swords",
    "pentacles": "Pentacles",
}
RANKS = [
    "ace",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "page",
    "knight",
    "queen",
    "king",
]
REFERENCE_RANK_NAMES = {rank: rank.capitalize() for rank in RANKS}


def load_toml(path: Path) -> Toml:
    with open(path, "rb") as f:
        return tomllib.load(f)


def get_nested(table: object, *keys: str) -> object:
    for key in keys:
        if not isinstance(table, dict) or key not in table:
            return None
        table = table[key]
    return table


def read_palette(deck_root: Path, surrogate_path: str) -> Toml:
    path = deck_root / "surrogate" / f"{surrogate_path}.toml"
    if not path.exists():
        return {"palette": None, "weights": None}
    surrogate = load_toml(path)
    return {"palette": surrogate.get("palette"), "weights": surrogate.get("palette_weights")}


def export_deck(deck_root: Path) -> Toml:
    manifest = load_toml(deck_root / "deck.toml")
    deck = manifest["deck"]
    english_names_path = deck_root / "names" / "en.toml"
    name_file = load_toml(english_names_path) if english_names_path.exists() else {}
    cards_table = manifest.get("cards", {})
    suits_table, ranks_table = manifest.get("suits", {}), manifest.get("ranks", {})
    deck_name_template = get_nested(manifest, "minor_arcana", "name_template")

    def resolve_card_name(
        key: str, group: str, first: str, second: str | None = None
    ) -> tuple[str, str]:
        # DECK.md §7.3: the manifest's own words, then the name file, then composition or
        # reference.
        explicit_name = get_nested(cards_table, key, "name")
        if explicit_name:
            return str(explicit_name), "manifest"
        name_file_name = (
            get_nested(name_file, "name", "card", group, first)
            if second is None
            else get_nested(name_file, "name", "card", group, first, second)
        )
        if name_file_name:
            return str(name_file_name), "names/en.toml"
        if group == "major_arcana":
            return (
                (REFERENCE_MAJOR_NAMES[int(first)], "reference")
                if first.isdigit() and int(first) < 22
                else (first, "key")
            )
        assert second is not None
        suit = str(get_nested(suits_table, first, "name") or REFERENCE_SUIT_NAMES[first])
        rank = str(get_nested(ranks_table, second, "name") or REFERENCE_RANK_NAMES[second])
        name_template = str(
            get_nested(suits_table, first, "name_template")
            or deck_name_template
            or "{rank} of {suit}"
        )
        return name_template.replace("{rank}", rank).replace("{suit}", suit), "composed"

    def export_card(key: str, group: str, first: str, second: str | None = None) -> Toml:
        name, name_source = resolve_card_name(key, group, first, second)
        surrogate_path = (
            f"major_arcana/{first}" if second is None else f"minor_arcana/{first}/{second}"
        )
        exported_card = {
            "key": key,
            "name": name,
            "name_source": name_source,
            **read_palette(deck_root, surrogate_path),
        }
        number = get_nested(cards_table, key, "number")
        if number is None and group == "major_arcana" and first.isdigit():
            number = int(first)
        exported_card["number"] = number
        if get_nested(cards_table, key, "unnumbered"):
            exported_card["unnumbered"] = True
        rating = get_nested(cards_table, key, "content_rating", "oars-1.1")
        if rating:
            exported_card["content_rating"] = rating
        return exported_card

    majors = [
        export_card(f"major_arcana.{i:02d}", "major_arcana", f"{i:02d}") for i in range(22)
    ]
    extra_majors = sorted(
        p.stem
        for p in (deck_root / "surrogate" / "major_arcana").glob("*.toml")
        if not (p.stem.isdigit() and int(p.stem) < 22)
    )
    for key in extra_majors:
        majors.append(
            {**export_card(f"major_arcana.{key}", "major_arcana", key), "extra": True}
        )

    sections: list[Toml] = [{"key": "major_arcana", "title": "Major Arcana", "cards": majors}]
    for suit in SUITS:
        sections.append(
            {
                "key": suit,
                "title": get_nested(suits_table, suit, "name") or REFERENCE_SUIT_NAMES[suit],
                "cards": [
                    export_card(f"minor_arcana.{suit}.{rank}", "minor_arcana", suit, rank)
                    for rank in RANKS
                ],
            }
        )

    backs: list[Toml] = []
    for p in sorted((deck_root / "surrogate" / "card_backs").glob("*.toml")):
        backs.append(
            {
                "key": f"card_backs.{p.stem}",
                "name": p.stem,
                **read_palette(deck_root, f"card_backs/{p.stem}"),
                "reversible": get_nested(
                    manifest, "card_backs", "designs", p.stem, "reversible"
                ),
            }
        )

    related = deck.get("related", [])
    pattern = next((r["target"] for r in related if r.get("rel") == "pattern"), None)
    surrogate_for = next(
        (r["target"] for r in related if r.get("rel") == "surrogate_for"), None
    )
    buy = next(
        (link["url"] for link in deck.get("links", []) if link.get("rel") == "buy"), None
    )
    identifier = deck["identifier"]
    return {
        "slug": deck_root.name,
        "id": identifier.rsplit("/", 1)[-1],
        "identifier": identifier,
        # Approach A: the export names the package and nothing more. Resolving it to artwork is
        # the site's job, from a reference-decks checkout read in place.
        "surrogate_for": surrogate_for,
        "rights": {  # the Attribution block (sidebar, between Buy and Identifiers)
            "attribution": deck.get("attribution"),
            "copyright": deck.get("copyright"),
            "license": deck.get("license"),
            "rights_status": deck.get("rights_status"),
        },
        "record": {  # each sidebar row's value, as in deck.toml
            "name": deck.get("name"),
            "artist": deck.get("artist"),
            "creator": deck.get("creator"),
            "publisher": deck.get("publisher"),
            "published_date": deck.get("published_date"),
            "card_size_mm": deck.get("card_size_mm"),
            "aspect_ratio": deck.get("aspect_ratio"),
            "card_count": sum(len(s["cards"]) for s in sections),
            "pattern": pattern,
            "artwork_language": deck.get("artwork_language"),
            "pips": deck.get("pips"),
        },
        "product_ids": deck.get("product_ids", {}),
        "content_rating": get_nested(deck, "content_rating", "oars-1.1") or {},
        "buy": buy,
        "sections": sections,
        "backs": backs,
    }


def write_exports(deck_roots: list[Path], out: Path) -> list[Toml]:
    """Export each surrogate deck root in `deck_roots` to `out`; return the exports."""
    out.mkdir(parents=True, exist_ok=True)
    exported_decks: list[Toml] = []
    for deck_root in deck_roots:
        exported = export_deck(deck_root.resolve())
        (out / f"{exported['slug']}.json").write_text(
            json.dumps(exported, indent=1, ensure_ascii=False)
        )
        exported_decks.append(exported)
    (out / "decks.js").write_text(
        "window.DECKS = " + json.dumps(exported_decks, ensure_ascii=False) + ";\n"
    )
    return exported_decks


def count_missing_palettes(exported: Toml) -> int:
    return sum(
        card["palette"] is None for section in exported["sections"] for card in section["cards"]
    )
