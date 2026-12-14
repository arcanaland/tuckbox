"""`tuckbox new <deck>`: a package to a whole record, and the copy rules in tuckbox.manifest."""

import tomllib
import zipfile
from pathlib import Path
from typing import Any

import pytest
from conftest import UID, draw

from tuckbox.arcana import SurrogateSourceError
from tuckbox.build import build_records
from tuckbox.check import check_repository
from tuckbox.cli import app
from tuckbox.manifest import Section, Swatches, Value, dumps, record_manifest
from tuckbox.mint import PackageError, UrlNameTaken, mint_from_package

OWN_ID = "example.com/deck/own"

MANIFEST = f"""[deck]
schema_version = "2.0"
name = "Own Tarot"
identifier = "{OWN_ID}"
version = "3.1"
artist = "An Artist"
packager = "A Packager <packager@example.invalid>"
publisher = "Example Press"
published_date = "2021-05"
description = "The publisher's blurb."
attribution = "Art by An Artist."
license = "LicenseRef-Proprietary"
license_files = ["LICENSE"]
icon = "icon.png"
rights_status = "https://rightsstatements.org/vocab/InC/1.0/"
redistribution = "none"
derivation = "surrogate"
aspect_ratio = 0.6
tags = ["queer"]
related = [
    {{ rel = "pattern", target = "land.arcana/pattern/rider-waite-smith" }},
    {{ rel = "companion", target = "example.com/deck/unpublished" }},
]
links = [
    {{ rel = "buy", url = "https://example.com/buy" }},
    {{ rel = "source", url = "https://example.com/scans" }},
]
product_ids = {{ isbn = "978-0-00-000000-2" }}

[cards."major_arcana.extra"]
number = "∞"
alt_text = "Prose about the picture."

[cards."major_arcana.missing"]
number = "?"

[cards."major_arcana.00"]
content_rating = {{ "oars-1.1" = {{ sex_nudity = "mild" }} }}

[card_backs]
default = "default"

[card_backs.designs.default]
reversible = true
description = "Prose about the back."

[strings]
source = "The packager's words."

[app."example.com"]
anything = 1
"""


@pytest.fixture
def own(tmp_path: Path) -> Path:
    """A package of a commercial deck, with an extra card and a name file."""
    root = tmp_path / "own"
    root.mkdir()
    (root / "deck.toml").write_text(MANIFEST)
    for card in ("00", "01", "extra"):
        draw(root / f"h40/major_arcana/{card}.png", 40)
    draw(root / "h40/card_backs/default.png", 40, split=0.5)
    (root / "names").mkdir()
    (root / "names/en.toml").write_text('[names]\n"major_arcana.00" = "Fool"\n')
    return root


def record_of(repo: Path) -> tuple[Path, dict[str, Any]]:
    (directory,) = [p for p in (repo / "records").glob("??/*") if p.name != UID]
    with open(directory / "deck.toml", "rb") as f:
        return directory, tomllib.load(f)


def test_a_package_makes_a_record_that_passes(repo: Path, own: Path, tmp_path: Path) -> None:
    made = mint_from_package(repo, own, "owned")
    assert made.minted.url_name == "own-tarot"
    assert made.surrogates is not None
    assert sorted(made.surrogates.labels) == [
        "card_backs.default",
        "major_arcana.00",
        "major_arcana.01",
        "major_arcana.extra",
    ]
    assert check_repository(repo) == []
    (report,) = build_records(repo, [made.minted.uid], tmp_path / "out")
    assert report.ok
    assert report.diagnostics == []


def test_facts_cross_and_the_rest_does_not(repo: Path, own: Path) -> None:
    mint_from_package(repo, own, "owned")
    directory, record = record_of(repo)
    deck = record["deck"]
    assert deck["name"] == "Own Tarot"
    assert deck["artist"] == "An Artist"
    assert deck["publisher"] == "Example Press"
    assert deck["published_date"] == "2021-05"
    assert deck["rights_status"] == "https://rightsstatements.org/vocab/InC/1.0/"
    assert deck["aspect_ratio"] == 0.6
    assert deck["tags"] == ["queer"]
    assert deck["product_ids"] == {"isbn": "978-0-00-000000-2"}
    assert deck["license"] == "CC0-1.0"
    assert (deck["redistribution"], deck["derivation"]) == ("none", "surrogate")
    assert deck["related"] == [
        {"rel": "pattern", "target": "land.arcana/pattern/rider-waite-smith"}
    ]
    assert deck["links"] == [{"rel": "buy", "url": "https://example.com/buy"}]
    for gone in ("version", "packager", "description", "attribution", "license_files", "icon"):
        assert gone not in deck
    assert deck["identifier"] == f"land.arcana.decks/deck/{directory.name}"

    assert record["cards"] == {
        "major_arcana.extra": {"number": "∞"},
        "major_arcana.00": {"content_rating": {"oars-1.1": {"sex_nudity": "mild"}}},
    }
    assert record["card_backs"] == {
        "default": "default",
        "designs": {"default": {"reversible": True}},
    }
    assert "strings" not in record
    assert record["app"] == {"land.arcana.decks": {"swatch_source": "packager-owned-copy"}}
    assert not (directory / "names").exists()
    assert "packager@" not in (directory / "deck.toml").read_text()


def test_rights_holder_url(repo: Path, own: Path) -> None:
    mint_from_package(repo, own, "https://example.com/press-kit")
    _, record = record_of(repo)
    assert record["app"]["land.arcana.decks"] == {
        "swatch_source": "rights-holder-published",
        "swatch_source_url": "https://example.com/press-kit",
    }
    assert check_repository(repo) == []


def test_swatches_none_writes_no_palettes(repo: Path, own: Path) -> None:
    made = mint_from_package(repo, own, "none")
    assert made.surrogates is None
    directory, record = record_of(repo)
    assert not (directory / "surrogate").exists()
    assert record["app"]["land.arcana.decks"] == {"swatch_source": "none"}
    # The extra card has no file in the record, so declaring it would be an error.
    assert list(record["cards"]) == ["major_arcana.00"]
    assert "card_backs" not in record
    assert check_repository(repo) == []


def test_an_arcana_land_package_defaults_to_open(repo: Path, package: Path) -> None:
    mint_from_package(repo, package, None)
    _, record = record_of(repo)
    deck = record["deck"]
    assert deck["related"] == [{"rel": "surrogate_for", "target": "land.arcana/deck/example"}]
    assert record["app"]["land.arcana.decks"] == {"swatch_source": "open-package"}
    # No rights_status in the package: the placeholder, so the check asks for one.
    assert deck["rights_status"] == "https://rightsstatements.org/vocab/CNE/1.0/"
    assert [f.rule for f in check_repository(repo)] == ["DB212"]


def test_a_tarotdeck_container(repo: Path, own: Path, tmp_path: Path) -> None:
    container = tmp_path / "own.tarotdeck"
    with zipfile.ZipFile(container, "w") as z:
        for p in sorted(own.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(own).as_posix())
    made = mint_from_package(repo, container, "owned")
    assert made.surrogates is not None
    assert made.surrogates.written == 4
    assert check_repository(repo) == []


def decks_toml_unchanged(repo: Path, before: str) -> None:
    assert (repo / "decks.toml").read_text() == before
    assert [p.name for p in (repo / "records").glob("??/*")] == [UID]


@pytest.mark.parametrize(
    "swatches, match",
    [(None, "say where"), ("open", None), ("stolen", "unknown"), ("http://x", "unknown")],
)
def test_refusals_write_nothing(
    repo: Path, own: Path, swatches: str | None, match: str | None
) -> None:
    before = (repo / "decks.toml").read_text()
    if swatches == "open":  # open needs an identifier to point at
        manifest = own / "deck.toml"
        manifest.write_text(manifest.read_text().replace(f'identifier = "{OWN_ID}"\n', ""))
        match = "identifier"
    with pytest.raises(PackageError, match=match):
        mint_from_package(repo, own, swatches)
    decks_toml_unchanged(repo, before)


def test_derivation_none_writes_nothing(repo: Path, own: Path) -> None:
    before = (repo / "decks.toml").read_text()
    manifest = own / "deck.toml"
    manifest.write_text(
        manifest.read_text().replace('derivation = "surrogate"', 'derivation = "none"')
    )
    with pytest.raises(SurrogateSourceError, match="derivation"):
        mint_from_package(repo, own, "owned")
    decks_toml_unchanged(repo, before)


def test_a_package_with_no_rasters_writes_nothing(repo: Path, own: Path) -> None:
    before = (repo / "decks.toml").read_text()
    for p in own.rglob("*.png"):
        p.unlink()
    with pytest.raises(PackageError, match="--swatches none"):
        mint_from_package(repo, own, "owned")
    decks_toml_unchanged(repo, before)


# ---- the command ------------------------------------------------------------------------


def run(*tokens: str) -> object:
    return app(list(tokens), result_action="return_value")


def test_cli_new(repo: Path, own: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(repo)
    assert run("new", str(own), "--swatches", "owned") == 0
    assert run("check") == 0


def test_cli_new_without_swatches_fails(
    repo: Path, own: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(repo)
    assert run("new", str(own)) == 1


def test_cli_new_title_makes_the_skeleton(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(repo)
    assert run("new", "--title", "Unpackaged Tarot", "--url-name", "unpackaged") == 0
    _, record = record_of(repo)
    assert record["deck"]["name"] == "Unpackaged Tarot"
    assert tomllib.loads((repo / "decks.toml").read_text())["deck"][-1]["name"] == "unpackaged"


@pytest.mark.parametrize(
    "tokens",
    [
        ("new",),  # neither
        ("new", "--swatches", "owned"),  # still neither
        ("new", "own", "--title", "Own Tarot"),  # both
        ("new", "--title", "Own Tarot", "--swatches", "owned"),  # palettes from nothing
    ],
)
def test_cli_new_usage_errors(
    repo: Path, own: Path, monkeypatch: pytest.MonkeyPatch, tokens: tuple[str, ...]
) -> None:
    monkeypatch.chdir(repo)
    before = (repo / "decks.toml").read_text()
    assert run(*(str(own) if t == "own" else t for t in tokens)) == 2
    decks_toml_unchanged(repo, before)


def test_a_clash_takes_the_packages_year_then_publisher(repo: Path, own: Path) -> None:
    names = [mint_from_package(repo, own, "none").minted.url_name for _ in range(3)]
    assert names == ["own-tarot", "own-tarot-2021", "own-tarot-2021-example-press"]
    with pytest.raises(UrlNameTaken, match="--url-name"):
        mint_from_package(repo, own, "none")
    assert mint_from_package(repo, own, "none", url_name="own-tarot-2").minted.url_name == (
        "own-tarot-2"
    )


# ---- the TOML writer --------------------------------------------------------------------


def test_dumps_round_trips() -> None:
    values: dict[str, Value] = {
        "plain": 'a "quoted" \\ string\twith\x7f',
        "n": 3,
        "f": 0.5,
        "b": False,
        "list": [1, "two", {"k": "v"}],
        "nested": {"odd key": {"x.y": []}},
    }
    text = dumps([Section(("deck",), values), Section(("app", "land.arcana.decks"), {})])
    assert tomllib.loads(text) == {"deck": values, "app": {"land.arcana.decks": {}}}


def test_record_manifest_with_an_empty_source() -> None:
    text = record_manifest({}, "33333333-3333-4333-8333-333333333333", Swatches("none"), set())
    record = tomllib.loads(text)
    assert record["deck"]["rights_status"].endswith("/CNE/1.0/")
    assert "[deck.product_ids]" in text  # the commented hint
    assert "product_ids" not in record["deck"]


def test_record_manifest_drops_image_paths_and_prose() -> None:
    source = {
        "cards": {"major_arcana.00": {"number": "0", "image": "x.png", "alt_text": "Prose."}},
        "card_backs": {"designs": {"plain": {"image": "b.png", "description": "Prose."}}},
    }
    written = {"major_arcana.00", "card_backs.plain"}
    uid = "33333333-3333-4333-8333-333333333333"
    record = tomllib.loads(
        record_manifest(source, uid, Swatches("packager-owned-copy"), written)
    )
    assert record["cards"] == {"major_arcana.00": {"number": "0"}}
    assert record["card_backs"] == {"designs": {"plain": {}}}
