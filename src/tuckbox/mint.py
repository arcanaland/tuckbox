"""Mint a new database record"""

import datetime
import shutil
import tempfile
import tomllib
import unicodedata
import uuid
import zipfile
from collections.abc import Callable, Generator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from string import Template

from tuckbox.arcana import (
    SurrogateReport,
    always_declarable,
    generate_surrogates,
    load_package,
)
from tuckbox.manifest import (
    NameFile,
    Swatches,
    manifest_from_package,
    name_file_from_package,
)
from tuckbox.records import REALM, SEGMENT_PATTERN, record_directory


class UrlNameTaken(Exception):
    """Raised when candidate URL name is taken or reserved."""


class PackageError(Exception):
    """Raised when a package can't make a record as asked. Nothing has been written."""


OPEN_REALM = "land.arcana/"
SWATCH_WORDS = {"owned": "packager-owned-copy", "open": "open-package", "none": "none"}
SWATCH_USAGE = (
    "--swatches owned, open, none, "
    "or the https:// page where the rights holder published the images"
)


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


def fill_template(template: str, values: Mapping[str, str]) -> str:
    """Fill in the placeholders in the template."""
    return Template(template).substitute({k: toml_escape(v) for k, v in values.items()})


def mint_record(
    root: Path,
    title: str,
    *,
    url_name: str | None = None,
    year: str | None = None,
    publisher: str | None = None,
    today: datetime.date | None = None,
    manifest: Callable[[str], str] | None = None,
) -> MintedRecord:
    """Write the record and its decks.toml entry."""
    candidates = (
        [url_name] if url_name is not None else url_name_candidates(title, year, publisher)
    )

    taken_names = taken_url_names(root)
    chosen = next(
        (n for n in candidates if SEGMENT_PATTERN.fullmatch(n) and n not in taken_names), None
    )

    if chosen is None:
        tried = ", ".join(candidates) or "(nothing usable)"
        raise UrlNameTaken(
            f"no usable URL name: {tried} is taken, reserved or not a lowercase "
            "a-z, 0-9 and - name. Choose one with --url-name."
        )

    while True:
        uid = str(uuid.uuid4())
        record_path = record_directory(root, uid)
        if not record_path.exists():
            break

    record_path.mkdir(parents=True)
    values = {"name": title, "realm": REALM, "uid": uid}

    (record_path / "deck.toml").write_text(
        manifest(uid)
        if manifest is not None
        else fill_template(DECK_TOML_TEMPLATE.read_text(), values)
    )

    decks_table = root / "decks.toml"
    text = decks_table.read_text()

    if not text.endswith("\n"):
        text += "\n"

    added = (today or datetime.date.today()).isoformat()
    decks_table.write_text(
        text + f'\n[[deck]]\nname = "{chosen}"\nid = "{uid}"\nadded = {added}\n'
    )

    return MintedRecord(uid, chosen, record_path)


def parse_swatches(value: str | None, identifier: str | None) -> Swatches:
    """Read --swatches"""
    if value is None:
        if identifier is not None and identifier.startswith(OPEN_REALM):
            return Swatches("open-package")
        raise PackageError(f"declare where the palettes come from: {SWATCH_USAGE}")

    if value.startswith("https://"):
        return Swatches("rights-holder-published", value)

    if value not in SWATCH_WORDS:
        raise PackageError(f"unknown --swatches {value!r}: {SWATCH_USAGE}")

    if value == "open" and identifier is None:
        raise PackageError("--swatches open needs a package with an identifier")

    return Swatches(SWATCH_WORDS[value])


@contextmanager
def open_package(path: Path) -> Generator[Path]:
    """A package directory, or a .tarotdeck container unpacked into a temporary one."""
    if path.is_dir():
        yield path
        return

    if not zipfile.is_zipfile(path):
        raise PackageError(f"{path} is neither a deck directory nor a .tarotdeck container")

    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(path) as z:
        z.extractall(tmp)  # zipfile drops ".." and absolute paths
        yield Path(tmp)


@dataclass(frozen=True)
class PackageRecord:
    minted: MintedRecord
    surrogates: SurrogateReport | None  # None with --swatches none
    names: dict[str, NameFile]  # by file name


def read_name_files(package: Path, written: set[str]) -> dict[str, NameFile]:
    files: dict[str, NameFile] = {}
    for path in sorted((package / "names").glob("*.toml")):
        try:
            source = tomllib.loads(path.read_text(encoding="utf-8-sig"))
        except ValueError as e:  # bad TOML or bad UTF-8
            raise PackageError(f"names/{path.name}: {e}") from e
        files[path.name] = name_file_from_package(source, written, always_declarable)
    return files


def _string_or_none(v: object) -> str | None:
    return v if isinstance(v, str) and v else None


def mint_from_package(
    root: Path,
    package: Path,
    swatches: str | None,
    url_name: str | None = None,
    today: datetime.date | None = None,
) -> PackageRecord:
    """Mint a record from a package"""
    with open_package(package) as pkg:
        loaded = load_package(pkg)
        source = loaded.manifest
        deck = source.get("deck", {})
        identifier = _string_or_none(deck.get("identifier"))
        chosen = parse_swatches(swatches, identifier)
        title = _string_or_none(deck.get("name"))

        if title is None:
            raise PackageError(f"{package}: deck.toml has no [deck].name")

        published = _string_or_none(deck.get("published_date"))

        with tempfile.TemporaryDirectory() as tmp:
            staging = Path(tmp)
            report = None
            if chosen.source != "none":
                expect = identifier if chosen.source == "open-package" else None
                report = generate_surrogates(loaded, staging, expect)
                if not report.labels:
                    raise PackageError(
                        f"{package} has no raster images to take palettes from: "
                        "pass --swatches none"
                    )
            written = set(report.labels) if report is not None else set()
            names = read_name_files(pkg, written)

            minted = mint_record(
                root,
                title,
                url_name=url_name,
                year=published[:4] if published is not None else None,
                publisher=_string_or_none(deck.get("publisher")),
                today=today,
                manifest=lambda uid: manifest_from_package(
                    source, uid, chosen, written, always_declarable
                ),
            )

            if (staging / "surrogate").is_dir():
                shutil.copytree(staging / "surrogate", minted.directory / "surrogate")

            for file, name_file in names.items():
                if name_file.text is not None:
                    target = minted.directory / "names" / file
                    target.parent.mkdir(exist_ok=True)
                    target.write_text(name_file.text, encoding="utf-8")

    return PackageRecord(minted, report, names)
