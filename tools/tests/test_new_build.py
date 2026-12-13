"""tools/new.py and tools/build.py."""

import datetime
import tomllib
import zipfile
from pathlib import Path

import new
import pytest
from check import check

import build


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
    assert new.slug(title) == expected


def test_candidates_take_year_then_publisher() -> None:
    assert new.candidates("Celtic Tarot", "1990", "Example Press") == [
        "celtic-tarot",
        "celtic-tarot-1990",
        "celtic-tarot-1990-example-press",
    ]
    assert new.candidates("Celtic Tarot", None, "Example Press") == [
        "celtic-tarot",
        "celtic-tarot-example-press",
    ]


def test_new_writes_record_and_name(repo: Path) -> None:
    uid, name, rdir = new.new(repo, "Fresh Deck", today=datetime.date(2026, 12, 13))
    assert name == "fresh-deck"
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
    # The skeleton leaves the two facts only a contributor can supply, and says so.
    rel = rdir.relative_to(repo).as_posix() + "/deck.toml"
    assert {(f.path, f.rule) for f in check(repo)} == {
        (rel, "rights-status"),
        (rel, "correspondence"),
    }


def test_new_suffixes_on_clash(repo: Path) -> None:
    assert new.new(repo, "Example Tarot", "2020", "Example Press")[1] == "example-tarot-2020"
    assert (
        new.new(repo, "Example Tarot", "2020", "Example Press")[1]
        == "example-tarot-2020-example-press"
    )
    with pytest.raises(SystemExit):
        new.new(repo, "Example Tarot", "2020", "Example Press")


def test_new_refuses_reserved_and_empty(repo: Path) -> None:
    with pytest.raises(SystemExit):
        new.new(repo, "About")
    with pytest.raises(SystemExit):
        new.new(repo, "???")


SOURCE = """# a comment that must survive
[deck]
schema_version = "2.0"
identifier = "land.arcana.decks/deck/x"  # trailing
name = "X"

[deck.product_ids]
identifier = "not this one"
"""


def test_stamp_inserts_after_identifier() -> None:
    out = build.stamp(SOURCE, "7")
    assert out == SOURCE.replace("# trailing\n", '# trailing\nversion = "7"\n')
    assert tomllib.loads(out)["deck"]["version"] == "7"


def test_stamp_refuses_existing_version() -> None:
    with pytest.raises(ValueError):
        build.stamp(SOURCE.replace('name = "X"', 'version = "1"'), "2")


def test_stamp_refuses_identifier_outside_deck() -> None:
    with pytest.raises(ValueError):
        build.stamp('[deck]\nname = "X"\n\n[other]\nidentifier = "y"\n', "1")


def test_build_packs_a_container(
    git_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TUCKBOX_VALIDATOR", str(tmp_path / "no-such-validator"))
    monkeypatch.setattr(build, "DEFAULT_VALIDATOR", tmp_path / "no-such-validator")
    out = tmp_path / "out"
    assert build.build(git_repo, out_dir=out)
    (deck,) = out.iterdir()
    with zipfile.ZipFile(deck) as z:
        first = z.infolist()[0]
        assert first.filename == "mimetype" and first.compress_type == zipfile.ZIP_STORED
        assert z.read("mimetype") == b"application/vnd.arcana-land.tarotdeck+zip"
        assert sorted(z.namelist()) == [
            "deck.toml",
            "mimetype",
            "surrogate/major_arcana/00.toml",
        ]
        stamped = tomllib.loads(z.read("deck.toml").decode())
    assert stamped["deck"]["version"] == "1"  # one commit on main touched the record
