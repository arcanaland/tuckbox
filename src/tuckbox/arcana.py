"""The one module that talks to libarcana (arcana-tarot): validation and palette extraction."""

import re
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import arcana_tarot as arcana

from tuckbox.pixels import RASTER_EXTS, decode


@dataclass(frozen=True)
class Diagnostic:
    level: str  # "error", "warning", "info" or "pedantic"
    code: str
    where: str
    message: str

    @property
    def is_error(self) -> bool:
        return self.level == "error"


def validate(deck_dir: Path) -> list[Diagnostic]:
    """libarcana's DECK.md §10.4 diagnostics for an unpacked deck root."""
    try:
        deck = arcana.load_deck(deck_dir)
    except arcana.deck_error as e:
        return [Diagnostic("error", "load", str(deck_dir), str(e))]
    out = []
    for d in arcana.validate(deck):
        where = d.card or d.key or (str(d.path) if d.path is not None else "")
        out.append(Diagnostic(d.level.name, d.code, where, d.message))
    return out


class ExtractError(Exception):
    """Raised before anything is written, when a package can't be a record's swatch source."""


@dataclass
class Extracted:
    written: int = 0
    # Cards and backs with artwork but none decodable to pixels (only SVG or ANSI, say). A
    # card the package has no artwork for at all isn't listed.
    skipped: list[str] = field(default_factory=list)


def _smallest(images: list[arcana.card_image]) -> Path | None:
    rasters = [i for i in images if i.kind == arcana.image_kind.raster and i.height is not None]
    rasters = [i for i in rasters if i.path.suffix.lower() in RASTER_EXTS]
    if not rasters:
        return None
    # arcana-tarot 0.5.2 has no type stubs, so its values are Unknown to ty until wrapped.
    return Path(min(rasters, key=lambda i: i.height or 0).path)


def _smallest_back(package: Path, design: str) -> Path | None:
    """The card back's image in the package's smallest raster root that has one.

    libarcana resolves a card back to its largest image and has no per-height lookup for
    backs, so the roots are read here. The extractor downsamples anyway.
    """
    roots = sorted(
        (int(p.name[1:]), p)
        for p in package.iterdir()
        if p.is_dir() and re.fullmatch(r"h[1-9][0-9]*", p.name)
    )
    for _, root in roots:
        for p in sorted((root / "card_backs").glob(f"{design}.*")):
            if p.suffix.lower() in RASTER_EXTS:
                return p
    return None


def _surrogate(path: Path) -> arcana.surrogate_file:
    px = decode(path)
    return arcana.surrogate_file.from_rgba(px.data, px.width, px.height)


def extract(package: Path, record: Path, expect_identifier: str | None = None) -> Extracted:
    """Replace `record`'s surrogate/ with palettes libarcana extracts from `package`'s images.

    Reads each card's smallest raster image in memory and writes only surrogate TOML. Refuses a
    package whose `derivation` is "none" (DECK.md §8.5), and one whose identifier isn't
    `expect_identifier` when that's given. The old surrogate/ is replaced only once every file
    has been written.
    """
    deck = arcana.load_deck(package)
    meta = deck.metadata
    if meta.derivation == arcana.sharing_terms.none:
        raise ExtractError(
            f'{package}: derivation = "none", so no surrogate of it may be passed on '
            "(DECK.md §8.5)"
        )
    if expect_identifier is not None and meta.identifier != expect_identifier:
        raise ExtractError(
            f"{package} is {meta.identifier!r}, but the record's surrogate_for names "
            f"{expect_identifier!r}"
        )

    result = Extracted()
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        for card in deck.cards:
            for variant in [None, *card.variant_keys()]:
                images = [
                    i
                    for i in (
                        card.images if variant is None else card.images_for_variant(variant)
                    )
                    if i.variant_key == variant and i.kind != arcana.image_kind.surrogate
                ]
                label = card.canonical_id() + (f":{variant}" if variant is not None else "")
                path = _smallest(images)
                if path is None:
                    if images:
                        result.skipped.append(label)
                    continue
                arcana.write_card_surrogate(stage, card.id, _surrogate(path), variant)
                result.written += 1
        for back in deck.card_backs:
            path = _smallest_back(package, back.id)
            if path is None:
                result.skipped.append(f"card_backs.{back.id}")
                continue
            arcana.write_card_back_surrogate(stage, back.id, _surrogate(path))
            result.written += 1

        out = record / "surrogate"
        if out.exists():
            shutil.rmtree(out)
        if (stage / "surrogate").exists():
            shutil.copytree(stage / "surrogate", out)
    return result
