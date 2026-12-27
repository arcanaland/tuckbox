"""tuckbox.names, and names.json as `tuckbox build` writes it."""

import json
import shutil
from pathlib import Path

import pytest
from conftest import MERGED_UID, UID

from tuckbox.cli import build
from tuckbox.names import NAMES_FORMAT, resolve_names

OTHER_UID = "33333333-3333-4333-8333-333333333333"


@pytest.fixture
def out(repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An output directory for builds, which run inside `repo`."""
    monkeypatch.chdir(repo)
    return tmp_path / "out"


def add_name(repo: Path, name: str, uid: str) -> None:
    with open(repo / "decks.toml", "a") as f:
        f.write(f'\n[[deck]]\nname = "{name}"\nid = "{uid}"\nadded = 2026-12-27\n')


def add_merge(repo: Path, from_: str, into: str) -> None:
    with open(repo / "merged.toml", "a") as f:
        f.write(
            f'\n[[merge]]\nfrom = "{from_}"\ninto = "{into}"\n'
            'date = 2026-12-27\nreason = "duplicate"\n'
        )


def merge_live_record_into_new_one(repo: Path) -> None:
    """MERGED_UID went into UID; now UID goes into OTHER_UID."""
    old = repo / "records" / "11" / UID
    new = repo / "records" / "33" / OTHER_UID
    shutil.copytree(old, new)
    shutil.rmtree(old)
    deck = new / "deck.toml"
    deck.write_text(deck.read_text().replace(UID, OTHER_UID))
    add_name(repo, "third-tarot", OTHER_UID)
    add_merge(repo, UID, OTHER_UID)


def break_record(repo: Path) -> None:
    deck = repo / "records" / "11" / UID / "deck.toml"
    deck.write_text(deck.read_text().replace("identifier =", "# identifier ="))


def test_a_full_build_writes_the_whole_file(out: Path) -> None:
    assert build(out=out) == 0
    document = json.loads((out / "names.json").read_text())
    assert list(document) == ["format", "decks", "names", "merged", "tombstones", "reserved"]
    assert document == {
        "format": NAMES_FORMAT,
        "decks": {UID: "cups-tarot"},
        "names": {"cups-tarot": UID, "the-cups-tarot": UID},
        "merged": {MERGED_UID: UID},
        "tombstones": {},
        "reserved": ["about", "id", "major", "minor", "submit"],
    }


def test_the_default_output_is_build(repo: Path, out: Path) -> None:
    assert build() == 0
    assert (repo / "build" / "names.json").is_file()


def test_a_retitle_keeps_the_old_name(repo: Path) -> None:
    add_name(repo, "a-later-title", UID)
    names = resolve_names(repo)
    assert names.decks == {UID: "a-later-title"}
    assert names.names["cups-tarot"] == names.names["a-later-title"] == UID


def test_a_merge_of_a_merge_is_flattened(repo: Path) -> None:
    merge_live_record_into_new_one(repo)
    names = resolve_names(repo)
    assert names.decks == {OTHER_UID: "third-tarot"}
    assert names.merged == {MERGED_UID: OTHER_UID, UID: OTHER_UID}
    assert names.names == dict.fromkeys(
        ("cups-tarot", "the-cups-tarot", "third-tarot"), OTHER_UID
    )


def test_two_builds_are_identical(out: Path) -> None:
    build(out=out)
    first = (out / "names.json").read_bytes()
    build(out=out)
    assert (out / "names.json").read_bytes() == first
    assert first.endswith(b"}\n")


@pytest.mark.parametrize(
    "table, text",
    [
        (
            "decks.toml",
            f'\n[[deck]]\nname = "dangling"\nid = "{OTHER_UID}"\nadded = 2026-12-27\n',
        ),
        ("decks.toml", "\n[[deck]]\nname = 3\n"),
        ("merged.toml", "not toml"),
    ],
    ids=["rule", "malformed-entry", "invalid-toml"],
)
def test_a_bad_table_leaves_no_file(
    repo: Path, out: Path, capsys: pytest.CaptureFixture[str], table: str, text: str
) -> None:
    assert build(out=out) == 0
    with open(repo / table, "a") as f:
        f.write(text)
    capsys.readouterr()
    assert build(out=out) == 1
    assert not (out / "names.json").exists()
    assert table in capsys.readouterr().out


def test_a_failed_record_leaves_no_file(repo: Path, out: Path) -> None:
    assert build(out=out) == 0
    break_record(repo)
    assert build(out=out) == 1
    assert not (out / "names.json").exists()


def test_a_build_of_named_records_leaves_no_file(out: Path) -> None:
    assert build(out=out) == 0
    assert build(UID, out=out) == 0
    assert not (out / "names.json").exists()


def test_a_merged_records_build_is_deleted(repo: Path, out: Path) -> None:
    assert build(out=out, pack=True) == 0
    unrelated = out / f"{OTHER_UID}.txt"
    unrelated.write_text("keep")
    merge_live_record_into_new_one(repo)
    assert build(out=out, pack=True) == 0
    assert sorted(p.name for p in out.iterdir()) == sorted(
        [f"{OTHER_UID}.tarotdeck", f"{OTHER_UID}.txt", "names.json", "records"]
    )
    assert [p.name for p in out.glob("records/*/*")] == [OTHER_UID]
    assert [p.name for p in out.glob("records/*")] == ["33"]
