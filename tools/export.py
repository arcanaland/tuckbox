"""Draft of tuckbox's export: surrogate decks in, one JSON per deck out.

Reads only deck.toml, names/*.toml and surrogate/**/*.toml. Never opens an image.
Writes build/export/<slug>.json, plus build/export/decks.js so index.html works from file://
with no server.

    python3 -I tools/export.py <surrogate-deck-dir>...

What the page computes (hue sort, pooled strips, normalizing by weight sum) is NOT stored here:
Those follow from `palette` and `palette_weights` alone.
"""

import json
import sys
import tomllib
from pathlib import Path
from typing import Any

type Toml = dict[str, Any]

OUT = Path(__file__).resolve().parent.parent / "build" / "export"

REF_MAJORS = [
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
REF_SUITS = {"wands": "Wands", "cups": "Cups", "swords": "Swords", "pentacles": "Pentacles"}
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
REF_RANKS = {r: r.capitalize() for r in RANKS}


def load(p: Path) -> Toml:
    with open(p, "rb") as f:
        return tomllib.load(f)


def dig(d: object, *ks: str) -> object:
    for k in ks:
        if not isinstance(d, dict) or k not in d:
            return None
        d = d[k]
    return d


def surrogate(root: Path, rel: str) -> Toml:
    p = root / "surrogate" / f"{rel}.toml"
    if not p.exists():
        return {"palette": None, "weights": None}
    s = load(p)
    return {"palette": s.get("palette"), "weights": s.get("palette_weights")}


def export(root: Path) -> Toml:
    m = load(root / "deck.toml")
    deck = m["deck"]
    en = root / "names" / "en.toml"
    names = load(en) if en.exists() else {}
    cards_t = m.get("cards", {})
    suits_t, ranks_t = m.get("suits", {}), m.get("ranks", {})
    deck_tmpl = dig(m, "minor_arcana", "name_template")

    def card_name(key: str, group: str, a: str, b: str | None = None) -> tuple[str, str]:
        # DECK.md §7.3: the manifest's own words, then the name file, then composition or
        # reference.
        explicit = dig(cards_t, key, "name")
        if explicit:
            return str(explicit), "manifest"
        nf = (
            dig(names, "name", "card", group, a)
            if b is None
            else dig(names, "name", "card", group, a, b)
        )
        if nf:
            return str(nf), "names/en.toml"
        if group == "major_arcana":
            return (
                (REF_MAJORS[int(a)], "reference") if a.isdigit() and int(a) < 22 else (a, "key")
            )
        assert b is not None
        suit = str(dig(suits_t, a, "name") or REF_SUITS[a])
        rank = str(dig(ranks_t, b, "name") or REF_RANKS[b])
        tmpl = str(dig(suits_t, a, "name_template") or deck_tmpl or "{rank} of {suit}")
        return tmpl.replace("{rank}", rank).replace("{suit}", suit), "composed"

    def card(key: str, group: str, a: str, b: str | None = None) -> Toml:
        name, src = card_name(key, group, a, b)
        rel = f"major_arcana/{a}" if b is None else f"minor_arcana/{a}/{b}"
        c = {"key": key, "name": name, "name_source": src, **surrogate(root, rel)}
        num = dig(cards_t, key, "number")
        if num is None and group == "major_arcana" and a.isdigit():
            num = int(a)
        c["number"] = num
        if dig(cards_t, key, "unnumbered"):
            c["unnumbered"] = True
        rating = dig(cards_t, key, "content_rating", "oars-1.1")
        if rating:
            c["content_rating"] = rating
        return c

    majors = [card(f"major_arcana.{i:02d}", "major_arcana", f"{i:02d}") for i in range(22)]
    extra = sorted(
        p.stem
        for p in (root / "surrogate" / "major_arcana").glob("*.toml")
        if not (p.stem.isdigit() and int(p.stem) < 22)
    )
    for k in extra:
        majors.append({**card(f"major_arcana.{k}", "major_arcana", k), "extra": True})

    sections: list[Toml] = [{"key": "major_arcana", "title": "Major Arcana", "cards": majors}]
    for s in SUITS:
        sections.append(
            {
                "key": s,
                "title": dig(suits_t, s, "name") or REF_SUITS[s],
                "cards": [card(f"minor_arcana.{s}.{r}", "minor_arcana", s, r) for r in RANKS],
            }
        )

    backs: list[Toml] = []
    for p in sorted((root / "surrogate" / "card_backs").glob("*.toml")):
        backs.append(
            {
                "key": f"card_backs.{p.stem}",
                "name": p.stem,
                **surrogate(root, f"card_backs/{p.stem}"),
                "reversible": dig(m, "card_backs", "designs", p.stem, "reversible"),
            }
        )

    rel = deck.get("related", [])
    pattern = next((r["target"] for r in rel if r.get("rel") == "pattern"), None)
    surrogate_for = next((r["target"] for r in rel if r.get("rel") == "surrogate_for"), None)
    buy = next((k["url"] for k in deck.get("links", []) if k.get("rel") == "buy"), None)
    ident = deck["identifier"]
    return {
        "slug": root.name,
        "id": ident.rsplit("/", 1)[-1],
        "identifier": ident,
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
        "content_rating": dig(deck, "content_rating", "oars-1.1") or {},
        "buy": buy,
        "sections": sections,
        "backs": backs,
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    decks: list[Toml] = []
    for arg in sys.argv[1:]:
        d = export(Path(arg).resolve())
        (OUT / f"{d['slug']}.json").write_text(json.dumps(d, indent=1, ensure_ascii=False))
        decks.append(d)
        missing = sum(c["palette"] is None for s in d["sections"] for c in s["cards"])
        print(
            f"{d['slug']}: {d['record']['card_count']} cards, {len(d['backs'])} back(s), "
            f"{missing} without a palette"
        )
    (OUT / "decks.js").write_text(
        "window.DECKS = " + json.dumps(decks, ensure_ascii=False) + ";\n"
    )


if __name__ == "__main__":
    main()
