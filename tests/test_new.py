"""`tuckbox new <deck>`: a package to a whole record, and the copy rules in tuckbox.manifest."""

import tomllib
import zipfile
from pathlib import Path
from typing import Any

import pytest
from conftest import PACKAGE_ID, UID, unpack

from tuckbox.arcana import SurrogateSourceError, always_declarable
from tuckbox.build import build_records
from tuckbox.check import check_repository
from tuckbox.cli import app
from tuckbox.manifest import (
    Section,
    Swatches,
    Value,
    dumps,
    manifest_from_package,
    name_file_from_package,
)
from tuckbox.mint import PackageError, UrlNameTaken, mint_from_package

# What a new record leaves for a person: saying what the card list was checked against
TO_FILL_IN = ["DB214"]


def record_of(repo: Path) -> tuple[Path, dict[str, Any]]:
    (directory,) = [p for p in (repo / "records").glob("??/*") if p.name != UID]
    with open(directory / "deck.toml", "rb") as f:
        return directory, tomllib.load(f)


def test_a_package_makes_a_record_with_one_thing_to_fill_in(
    repo: Path, standard: Path, tmp_path: Path
) -> None:
    made = mint_from_package(repo, standard, "owned")
    assert made.minted.url_name == "standard-tarot"
    assert made.surrogates is not None
    assert sorted(made.surrogates.labels) == [
        "card_backs.default",
        "major_arcana.00",
        "major_arcana.01",
        "major_arcana.extra",
    ]
    assert [f.rule for f in check_repository(repo)] == TO_FILL_IN
    (report,) = build_records(repo, [made.minted.uid], tmp_path / "out")
    assert report.ok
    assert report.diagnostics == []


def test_facts_cross_and_the_rest_does_not(repo: Path, standard: Path) -> None:
    mint_from_package(repo, standard, "owned")
    directory, record = record_of(repo)
    deck = record["deck"]
    assert deck["name"] == "Standard Tarot"
    assert deck["artist"] == "T. Spade"
    assert deck["publisher"] == "Standard Playing Cards, Inc"
    assert deck["published_date"] == "2021-05"
    assert deck["rights_status"] == "https://rightsstatements.org/vocab/InC/1.0/"
    assert deck["aspect_ratio"] == 0.6
    assert deck["tags"] == ["classic"]
    assert deck["product_ids"] == {"isbn": "978-0-00-000000-2"}
    assert deck["license"] == "CC0-1.0"
    assert (deck["redistribution"], deck["derivation"]) == ("none", "surrogate")
    assert deck["related"] == [
        {"rel": "pattern", "target": "land.arcana/pattern/rider-waite-smith"}
    ]
    assert deck["links"] == [{"rel": "buy", "url": "https://standard.example/buy"}]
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
    assert "ahearts@" not in (directory / "deck.toml").read_text()


def test_names_cross_without_alt_text(repo: Path, standard: Path) -> None:
    made = mint_from_package(repo, standard, "owned")
    directory, _ = record_of(repo)
    assert tomllib.loads((directory / "names" / "en.toml").read_text()) == {
        "metadata": {"source": "The packager's names."},
        "name": {
            "suit": {"cups": "Goblets"},
            "card": {
                "major_arcana": {"00": "Fool", "extra": "The Extra"},
                "minor_arcana": {
                    "name_template": "{rank} of {suit}",
                    "cups": {"ace": "First Goblet"},
                },
            },
        },
    }
    assert made.names["en.toml"].count == 5
    assert made.names["en.toml"].left_out == (
        "alt text",
        "names for what the record doesn't have: suit.stars, card.major_arcana.missing",
    )


def test_a_bad_name_file_writes_nothing(repo: Path, standard: Path) -> None:
    before = (repo / "decks.toml").read_text()
    (standard / "names" / "fr.toml").write_text("not toml")
    with pytest.raises((PackageError, SurrogateSourceError), match="fr.toml"):
        mint_from_package(repo, standard, "owned")
    decks_toml_unchanged(repo, before)


@pytest.mark.parametrize(
    "source, reason",
    [
        ({"alt_text": {"suit": {"cups": "Prose."}}}, "no [name] tables"),
        ({"major_arcana": {"00": "Fool"}}, "no [name] tables"),  # the 1.0 shape
        (
            {"metadata": {"license": "CC-BY-4.0"}, "name": {"suit": {"cups": "Copas"}}},
            "names licensed CC-BY-4.0, not CC0-1.0",
        ),
    ],
)
def test_name_files_with_nothing_to_take(source: dict[str, Any], reason: str) -> None:
    made = name_file_from_package(source, set(), always_declarable)
    assert made.text is None
    assert made.left_out[0] == reason


def test_names_follow_the_files_written() -> None:
    names = {
        "suit": {"stars": "Stars"},
        "rank": {"princess": "Princess", "king": "Roy"},
        "card_back": {"plain": "Plain", "gone": "Gone"},
        "variant": {"major_arcana.06:two_women": "The Lovers", "major_arcana.06:gone": "Gone"},
        "group": {"arcana": {"major": "Trumps"}},
    }
    written = {"minor_arcana.stars.princess", "card_backs.plain", "major_arcana.06:two_women"}
    made = name_file_from_package({"name": names}, written, always_declarable)
    assert made.text is not None
    assert tomllib.loads(made.text)["name"] == {
        "suit": {"stars": "Stars"},
        "rank": {"princess": "Princess", "king": "Roy"},
        "card_back": {"plain": "Plain"},
        "variant": {"major_arcana.06:two_women": "The Lovers"},
        "group": {"arcana": {"major": "Trumps"}},
    }


def test_rights_holder_url(repo: Path, standard: Path) -> None:
    mint_from_package(repo, standard, "https://standard.example/press-kit")
    _, record = record_of(repo)
    assert record["app"]["land.arcana.decks"] == {
        "swatch_source": "rights-holder-published",
        "swatch_source_url": "https://standard.example/press-kit",
    }
    assert [f.rule for f in check_repository(repo)] == TO_FILL_IN


def test_swatches_none_writes_no_palettes(repo: Path, standard: Path) -> None:
    made = mint_from_package(repo, standard, "none")
    assert made.surrogates is None
    directory, record = record_of(repo)
    assert not (directory / "surrogate").exists()
    assert record["app"]["land.arcana.decks"] == {"swatch_source": "none"}
    # The extra card has no file in the record, so declaring it would be an error.
    assert list(record["cards"]) == ["major_arcana.00"]
    assert "card_backs" not in record
    assert [f.rule for f in check_repository(repo)] == TO_FILL_IN


def test_an_arcana_land_package_defaults_to_open(repo: Path, package: Path) -> None:
    mint_from_package(repo, package, None)
    _, record = record_of(repo)
    deck = record["deck"]
    assert deck["related"] == [{"rel": "surrogate_for", "target": PACKAGE_ID}]
    assert record["app"]["land.arcana.decks"] == {"swatch_source": "open-package"}
    # No rights_status in the package: the placeholder, so the check asks for one.
    assert deck["rights_status"] == "https://rightsstatements.org/vocab/CNE/1.0/"
    assert [f.rule for f in check_repository(repo)] == ["DB212", *TO_FILL_IN, "DB220", "DB221"]


def test_a_tarotdeck_container(repo: Path, standard: Path, tmp_path: Path) -> None:
    container = tmp_path / "standard-tarot.tarotdeck"
    with zipfile.ZipFile(container, "w") as z:
        for p in sorted(standard.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(standard).as_posix())
    made = mint_from_package(repo, container, "owned")
    assert made.surrogates is not None
    assert made.surrogates.written == 4
    assert [f.rule for f in check_repository(repo)] == TO_FILL_IN


def decks_toml_unchanged(repo: Path, before: str) -> None:
    assert (repo / "decks.toml").read_text() == before
    assert [p.name for p in (repo / "records").glob("??/*")] == [UID]


@pytest.mark.parametrize(
    "swatches, match", [(None, "declare where"), ("stolen", "unknown"), ("http://x", "unknown")]
)
def test_refusals_write_nothing(
    repo: Path, standard: Path, swatches: str | None, match: str
) -> None:
    before = (repo / "decks.toml").read_text()
    with pytest.raises(PackageError, match=match):
        mint_from_package(repo, standard, swatches)
    decks_toml_unchanged(repo, before)


def test_open_needs_an_identifier_to_point_at(repo: Path, invalid: Path) -> None:
    before = (repo / "decks.toml").read_text()
    with pytest.raises(PackageError, match="identifier"):
        mint_from_package(repo, invalid, "open")
    decks_toml_unchanged(repo, before)


def test_derivation_none_writes_nothing(repo: Path, invalid: Path) -> None:
    before = (repo / "decks.toml").read_text()
    with pytest.raises(SurrogateSourceError, match="derivation"):
        mint_from_package(repo, invalid, "owned")
    decks_toml_unchanged(repo, before)


def test_a_package_with_no_rasters_writes_nothing(repo: Path, tmp_path: Path) -> None:
    before = (repo / "decks.toml").read_text()
    with pytest.raises(PackageError, match="--swatches none"):
        mint_from_package(repo, unpack("standard-tarot", tmp_path, images=False), "owned")
    decks_toml_unchanged(repo, before)


# ---- the command ------------------------------------------------------------------------


def run(*tokens: str) -> object:
    return app(list(tokens), result_action="return_value")


def test_cli_new(repo: Path, standard: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(repo)
    assert run("new", str(standard), "--swatches", "owned") == 0
    assert run("check") == 1  # until card_list_source is filled in
    directory, _ = record_of(repo)
    with open(directory / "deck.toml", "a") as f:
        f.write('card_list_source = "packager-owned-copy"\n')
    assert run("check") == 0


def test_cli_new_without_swatches_fails(
    repo: Path, standard: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(repo)
    assert run("new", str(standard)) == 1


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
        ("new", "standard", "--title", "Standard Tarot"),  # both
        ("new", "--title", "Standard Tarot", "--swatches", "owned"),  # palettes from nothing
    ],
)
def test_cli_new_usage_errors(
    repo: Path, standard: Path, monkeypatch: pytest.MonkeyPatch, tokens: tuple[str, ...]
) -> None:
    monkeypatch.chdir(repo)
    before = (repo / "decks.toml").read_text()
    assert run(*(str(standard) if t == "standard" else t for t in tokens)) == 2
    decks_toml_unchanged(repo, before)


def test_a_clash_takes_the_packages_year_then_publisher(repo: Path, standard: Path) -> None:
    names = [mint_from_package(repo, standard, "none").minted.url_name for _ in range(3)]
    assert names == [
        "standard-tarot",
        "standard-tarot-2021",
        "standard-tarot-2021-standard-playing-cards-inc",
    ]
    with pytest.raises(UrlNameTaken, match="--url-name"):
        mint_from_package(repo, standard, "none")
    assert mint_from_package(
        repo, standard, "none", url_name="standard-tarot-2"
    ).minted.url_name == ("standard-tarot-2")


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


def test_manifest_from_package_with_an_empty_source() -> None:
    text = manifest_from_package(
        {}, "33333333-3333-4333-8333-333333333333", Swatches("none"), set(), always_declarable
    )
    record = tomllib.loads(text)
    assert record["deck"]["rights_status"].endswith("/CNE/1.0/")
    assert "[deck.product_ids]" in text  # the commented hint
    assert "product_ids" not in record["deck"]


def test_manifest_from_package_drops_image_paths_and_prose() -> None:
    source = {
        "cards": {"major_arcana.00": {"number": "0", "image": "x.png", "alt_text": "Prose."}},
        "card_backs": {"designs": {"plain": {"image": "b.png", "description": "Prose."}}},
    }
    written = {"major_arcana.00", "card_backs.plain"}
    uid = "33333333-3333-4333-8333-333333333333"
    record = tomllib.loads(
        manifest_from_package(
            source, uid, Swatches("packager-owned-copy"), written, always_declarable
        )
    )
    assert record["cards"] == {"major_arcana.00": {"number": "0"}}
    assert record["card_backs"] == {"designs": {"plain": {}}}


@pytest.mark.parametrize(
    "ref, expected",
    [
        ("major_arcana.00", True),
        ("major_arcana.21", True),
        ("major_arcana.22", False),  # a file makes it a card, so it needs one
        ("major_arcana.hurt_heal", False),
        ("minor_arcana.cups.ace", True),
        ("minor_arcana.cups.princess", False),
        ("minor_arcana.stars.ace", False),
        ("major_arcana.06:two_women", False),  # a variant exists only by its file
        ("not a card", False),
    ],
)
def test_always_declarable(ref: str, expected: bool) -> None:
    assert always_declarable(ref) is expected
