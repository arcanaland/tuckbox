"""tuckbox.mint and tuckbox.build."""

import datetime
import tomllib
import zipfile
from pathlib import Path

import pytest
from conftest import UID

from tuckbox.build import build_records, stamp_version
from tuckbox.check import check_repository
from tuckbox.check.failure import RIGHTS_NOT_EVALUATED
from tuckbox.mint import UrlNameTaken, mint_record, slugify, url_name_candidates


@pytest.mark.parametrize(
    "title, expected",
    [
        ("Thoth Tarot", "thoth-tarot"),
        ("CBD Tarot de Marseille", "cbd-tarot-de-marseille"),
        ("Rider–Waite–Smith  Tarot!", "rider-waite-smith-tarot"),
        ("Tarot de l'Été", "tarot-de-l-ete"),
        ("  The Æon  ", "the-on"),
    ],
)
def test_slug(title: str, expected: str) -> None:
    assert slugify(title) == expected


def test_candidates_take_year_then_publisher() -> None:
    assert url_name_candidates("Celtic Tarot", "1990", "Example Press") == [
        "celtic-tarot",
        "celtic-tarot-1990",
        "celtic-tarot-1990-example-press",
    ]
    assert url_name_candidates("Celtic Tarot", None, "Example Press") == [
        "celtic-tarot",
        "celtic-tarot-example-press",
    ]


def test_new_writes_record_and_name(repo: Path) -> None:
    minted = mint_record(repo, "Fresh Deck", today=datetime.date(2026, 12, 13))
    uid, rdir = minted.uid, minted.directory
    assert minted.url_name == "fresh-deck"
    assert rdir == repo / "records" / uid[:2] / uid
    deck = tomllib.loads((rdir / "deck.toml").read_text())["deck"]
    assert deck["identifier"] == f"land.arcana.decks/deck/{uid}"
    assert "version" not in deck
    entries = tomllib.loads((repo / "decks.toml").read_text())["deck"]
    assert entries[-1] == {
        "name": "fresh-deck",
        "id": uid,
        "added": datetime.date(2026, 12, 13),
    }
    # The skeleton leaves the one fact only a contributor can supply, and says so.
    rel = rdir.relative_to(repo).as_posix() + "/deck.toml"
    assert {(f.path, f.rule) for f in check_repository(repo)} == {(rel, RIGHTS_NOT_EVALUATED)}


def test_new_fills_and_escapes_the_template(repo: Path) -> None:
    title, publisher = 'The "Quoted" \\ Tarot', "Example Press"
    minted = mint_record(repo, title, "1990", publisher)
    deck = tomllib.loads((minted.directory / "deck.toml").read_text())["deck"]
    assert deck["name"] == title
    assert deck["published_date"] == "1990"
    assert deck["publisher"] == publisher


def test_new_leaves_out_what_was_not_given(repo: Path) -> None:
    text = (mint_record(repo, "Fresh Deck").directory / "deck.toml").read_text()
    assert "$" not in text
    assert "published_date" not in text
    assert "publisher" not in text


def test_new_suffixes_on_clash(repo: Path) -> None:
    def mint() -> str:
        return mint_record(repo, "Example Tarot", "2020", "Example Press").url_name

    assert mint() == "example-tarot-2020"
    assert mint() == "example-tarot-2020-example-press"
    with pytest.raises(UrlNameTaken):
        mint_record(repo, "Example Tarot", "2020", "Example Press")


def test_new_refuses_reserved_and_empty(repo: Path) -> None:
    with pytest.raises(UrlNameTaken):
        mint_record(repo, "About")
    with pytest.raises(UrlNameTaken):
        mint_record(repo, "???")


SOURCE = """# a comment that must survive
[deck]
schema_version = "2.0"
identifier = "land.arcana.decks/deck/x"  # trailing
name = "X"

[deck.product_ids]
identifier = "not this one"
"""


def test_stamp_inserts_after_identifier() -> None:
    out = stamp_version(SOURCE, "7")
    assert out == SOURCE.replace("# trailing\n", '# trailing\nversion = "7"\n')
    assert tomllib.loads(out)["deck"]["version"] == "7"


def test_stamp_refuses_existing_version() -> None:
    with pytest.raises(ValueError):
        stamp_version(SOURCE.replace('name = "X"', 'version = "1"'), "2")


def test_stamp_refuses_identifier_outside_deck() -> None:
    with pytest.raises(ValueError):
        stamp_version('[deck]\nname = "X"\n\n[other]\nidentifier = "y"\n', "1")


def test_build_packs_and_validates_a_container(git_repo: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    (report,) = build_records(git_repo, out_dir=out)
    assert report.ok, report.diagnostics
    assert report.version == "1"  # one commit on main touched the record
    assert report.container == out / f"{UID}.tarotdeck"
    with zipfile.ZipFile(report.container) as z:
        first = z.infolist()[0]
        assert first.filename == "mimetype" and first.compress_type == zipfile.ZIP_STORED
        assert z.read("mimetype") == b"application/vnd.arcana-land.tarotdeck+zip"
        assert sorted(z.namelist()) == [
            "deck.toml",
            "mimetype",
            "surrogate/major_arcana/00.toml",
        ]
        stamped = tomllib.loads(z.read("deck.toml").decode())
    assert stamped["deck"]["version"] == "1"


def test_build_outside_main_is_a_preview(repo: Path, tmp_path: Path) -> None:
    (report,) = build_records(repo, out_dir=tmp_path)
    assert report.ok and report.preview and report.version == "0"


def test_build_reports_an_unknown_record(repo: Path, tmp_path: Path) -> None:
    (report,) = build_records(repo, ["33333333-3333-4333-8333-333333333333"], tmp_path)
    assert not report.ok and report.error == "no such record"


def test_build_reports_a_record_it_cannot_stamp(repo: Path, tmp_path: Path) -> None:
    deck = repo / "records" / "11" / UID / "deck.toml"
    deck.write_text(deck.read_text().replace("identifier =", "# identifier ="))
    (report,) = build_records(repo, out_dir=tmp_path)
    assert not report.ok and report.container is None


def test_build_fails_on_a_validation_error(repo: Path, tmp_path: Path) -> None:
    deck = repo / "records" / "11" / UID / "deck.toml"
    deck.write_text(
        deck.read_text().replace(
            "[deck.product_ids]",
            'related = [{ rel = "surrogate_for", target = "Not An Identifier" }]\n\n'
            "[deck.product_ids]",
        )
    )
    (report,) = build_records(repo, out_dir=tmp_path)
    assert not report.ok
    assert any(d.code == "bad-related-entry" for d in report.diagnostics)
