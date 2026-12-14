"""Shim around libarcana."""

import re
import shutil
import tempfile
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import arcana_tarot as arcana

from tuckbox.pixels import RASTER_EXTENSIONS, decode_to_rgba


@dataclass(frozen=True)
class Diagnostic:
    level: str  # "error", "warning", "info" or "pedantic"
    code: str
    where: str
    message: str

    @property
    def is_error(self) -> bool:
        return self.level == "error"


def validate_deck(deck_dir: Path) -> list[Diagnostic]:
    """Validate a deck dir."""
    try:
        deck = arcana.load_deck(deck_dir)
    except arcana.deck_error as e:
        return [Diagnostic("error", "load", str(deck_dir), str(e))]

    out = []

    for d in arcana.validate(deck):
        where = d.card or d.key or (str(d.path) if d.path is not None else "")
        out.append(Diagnostic(d.level.name, d.code, where, d.message))

    return out


class SurrogateSourceError(Exception):
    pass


@dataclass
class SurrogateReport:
    labels: list[str] = field(default_factory=list)  # what got a surrogate file
    skipped: list[str] = field(default_factory=list)

    @property
    def written(self) -> int:
        return len(self.labels)


@dataclass(frozen=True)
class Package:
    """A package loaded once: libarcana's deck, and its deck.toml as a table."""

    path: Path
    deck: arcana.deck
    manifest: dict[str, Any]


def load_package(path: Path) -> Package:
    try:
        deck = arcana.load_deck(path)
    except arcana.deck_error as e:
        raise SurrogateSourceError(f"{path}: {e}") from e

    return Package(path, deck, tomllib.loads(deck.source_toml()))


def always_declarable(ref: str) -> bool:
    """Whether a [cards] entry for `ref` is accepted with no file for it (DECK.md §4.3): a
    standard minor arcanum, or major_arcana.00 to .21."""
    if ":" in ref:  # a variant exists only by its file
        return False
    try:
        card = arcana.card_id.parse(ref)
    except arcana.deck_error:
        return False

    return not card.is_custom() and (not card.is_major() or int(card.number) <= 21)


def _smallest_raster_image(card: arcana.card, variant: str | None) -> Path | None:
    image = (
        card.best_raster_for_height(1)
        if variant is None
        else card.best_raster_for_height(1, variant)
    )
    if image is None or image.path.suffix.lower() not in RASTER_EXTENSIONS:
        return None

    return Path(image.path)


def _smallest_card_back_image(package: Path, design: str) -> Path | None:
    """TODO: replace when libarcana adds this feature"""
    roots = sorted(
        (int(p.name[1:]), p)
        for p in package.iterdir()
        if p.is_dir() and re.fullmatch(r"h[1-9][0-9]*", p.name)
    )

    for _, root in roots:
        for p in sorted((root / "card_backs").glob(f"{design}.*")):
            if p.suffix.lower() in RASTER_EXTENSIONS:
                return p

    return None


def _surrogate_from_image(path: Path) -> arcana.surrogate_file:
    pixels = decode_to_rgba(path)
    return arcana.surrogate_file.from_rgba(pixels.data, pixels.width, pixels.height)


def generate_surrogates(
    package: Path | Package, record: Path, expect_identifier: str | None = None
) -> SurrogateReport:
    """Generate palettes for a package"""
    loaded = package if isinstance(package, Package) else load_package(package)
    package, deck = loaded.path, loaded.deck
    metadata = deck.metadata

    if metadata.derivation == arcana.sharing_terms.none:
        raise SurrogateSourceError(
            f'Package {package} states its derivation as "none". Refusing.'
        )

    if expect_identifier is not None and metadata.identifier != expect_identifier:
        raise SurrogateSourceError(
            f"{package} is {metadata.identifier!r}, but the record's surrogate_for names "
            f"{expect_identifier!r}"
        )

    report = SurrogateReport()
    with tempfile.TemporaryDirectory() as tmp:
        staging_dir = Path(tmp)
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
                path = _smallest_raster_image(card, variant)

                if path is None:
                    if images:
                        report.skipped.append(label)
                    continue

                arcana.write_card_surrogate(
                    staging_dir, card.id, _surrogate_from_image(path), variant
                )
                report.labels.append(label)

        for back in deck.card_backs:
            path = _smallest_card_back_image(package, back.id)

            if path is None:
                report.skipped.append(f"card_backs.{back.id}")
                continue

            arcana.write_card_back_surrogate(staging_dir, back.id, _surrogate_from_image(path))
            report.labels.append(f"card_backs.{back.id}")

        surrogate_dir = record / "surrogate"
        if surrogate_dir.exists():
            shutil.rmtree(surrogate_dir)

        if (staging_dir / "surrogate").exists():
            shutil.copytree(staging_dir / "surrogate", surrogate_dir)

    return report
