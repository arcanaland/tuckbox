"""tuckbox.mint and tuckbox.build."""

import datetime
import tomllib
import zipfile
from pathlib import Path

import pytest
from conftest import UID

from tuckbox.build import OutputInSource, build_records, stamp_version
from tuckbox.check import check_repository
from tuckbox.check.failure import (
    NO_CARD_LIST_SOURCE,
    NO_PATTERN,
    NO_PUBLISHED_DATE,
    RIGHTS_NOT_EVALUATED,
)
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
    # The skeleton leaves the facts only a contributor can supply, and says so.
    rel = rdir.relative_to(repo).as_posix() + "/deck.toml"
    assert {(f.path, f.rule) for f in check_repository(repo)} == {
        (rel, RIGHTS_NOT_EVALUATED),
        (rel, NO_CARD_LIST_SOURCE),
        (rel, NO_PATTERN),
        (rel, NO_PUBLISHED_DATE),
    }


def test_new_fills_and_escapes_the_template(repo: Path) -> None:
    title = 'The "Quoted" \\ Tarot'
    text = (mint_record(repo, title).directory / "deck.toml").read_text()
    assert "$" not in text
    assert tomllib.loads(text)["deck"]["name"] == title


def test_new_suffixes_on_clash(repo: Path) -> None:
    def mint() -> str:
        return mint_record(repo, "Cups Tarot", year="2020", publisher="Courts & Cups").url_name

    # The fixture's record already has cups-tarot.
    assert mint() == "cups-tarot-2020"
    assert mint() == "cups-tarot-2020-courts-cups"
    with pytest.raises(UrlNameTaken, match="--url-name"):
        mint()
    assert mint_record(repo, "Cups Tarot", url_name="cups-tarot-2").url_name == "cups-tarot-2"


def test_new_refuses_a_bad_url_name(repo: Path) -> None:
    with pytest.raises(UrlNameTaken):
        mint_record(repo, "Cups Tarot", url_name="Cups Tarot")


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


def test_build_writes_a_valid_deck_directory(git_repo: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    (report,) = build_records(git_repo, out_dir=out)
    assert report.ok, report.diagnostics
    assert report.version == "1"  # one commit on main touched the record
    assert report.directory == out / "records" / "11" / UID
    assert report.container is None and not list(out.glob("*.tarotdeck"))
    built = {
        p.relative_to(report.directory).as_posix()
        for p in report.directory.rglob("*")
        if p.is_file()
    }
    assert built == {"deck.toml", "surrogate/major_arcana/00.toml"}
    stamped = tomllib.loads((report.directory / "deck.toml").read_text())
    assert stamped["deck"]["version"] == "1"


def test_pack_also_writes_a_container(git_repo: Path, tmp_path: Path) -> None:
    (report,) = build_records(git_repo, out_dir=tmp_path, pack=True)
    assert report.directory is not None and report.directory.is_dir()
    assert report.container == tmp_path / f"{UID}.tarotdeck"
    with zipfile.ZipFile(report.container) as z:
        first = z.infolist()[0]
        assert first.filename == "mimetype" and first.compress_type == zipfile.ZIP_STORED
        assert z.read("mimetype") == b"application/vnd.arcana-land.tarotdeck+zip"
        assert sorted(z.namelist()) == [
            "deck.toml",
            "mimetype",
            "surrogate/major_arcana/00.toml",
        ]
        assert z.read("deck.toml") == (report.directory / "deck.toml").read_bytes()


def test_a_rebuild_leaves_nothing_stale(repo: Path, tmp_path: Path) -> None:
    (first,) = build_records(repo, out_dir=tmp_path, pack=True)
    assert first.container is not None
    (repo / "records" / "11" / UID / "surrogate" / "major_arcana" / "00.toml").unlink()
    (second,) = build_records(repo, out_dir=tmp_path)
    assert second.directory is not None
    assert not (second.directory / "surrogate" / "major_arcana" / "00.toml").exists()
    assert not first.container.exists()


@pytest.mark.parametrize("out", [".", "records"])
def test_build_never_writes_over_the_source(repo: Path, out: str) -> None:
    source = repo / "records" / "11" / UID / "deck.toml"
    before = source.read_text()
    with pytest.raises(OutputInSource):
        list(build_records(repo, out_dir=repo / out))
    assert source.read_text() == before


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
    assert not report.ok and report.directory is None


def test_build_fails_on_a_validation_error(repo: Path, tmp_path: Path) -> None:
    deck = repo / "records" / "11" / UID / "deck.toml"
    deck.write_text(
        deck.read_text().replace(
            'related = [{ rel = "pattern"',
            'related = [{ rel = "surrogate_for", target = "Not An Identifier" }, '
            '{ rel = "pattern"',
        )
    )
    (report,) = build_records(repo, out_dir=tmp_path)
    assert not report.ok
    assert any(d.code == "bad-related-entry" for d in report.diagnostics)
