"""tuckbox.changes: the release notes."""

import shutil
from pathlib import Path

import pytest
from conftest import UID, git

from tuckbox.changes import RefError, release_notes

OTHER_UID = "33333333-3333-4333-8333-333333333333"


@pytest.fixture
def released(git_repo: Path) -> Path:
    """The passing fixture, released as 2027-01-01."""
    git(git_repo, "tag", "2027-01-01")
    return git_repo


def add_record(repo: Path) -> None:
    new = repo / "records" / "33" / OTHER_UID
    shutil.copytree(repo / "records" / "11" / UID, new)
    deck = new / "deck.toml"
    deck.write_text(deck.read_text().replace(UID, OTHER_UID))
    add_name(repo, "new-tarot", OTHER_UID)


def add_name(repo: Path, name: str, uid: str) -> None:
    with open(repo / "decks.toml", "a") as f:
        f.write(f'\n[[deck]]\nname = "{name}"\nid = "{uid}"\nadded = 2027-01-02\n')


def notes_after_commit(repo: Path) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "change")
    return release_notes(repo, "2027-01-01")


def test_the_first_release_lists_every_record(git_repo: Path) -> None:
    notes = release_notes(git_repo, None)
    assert notes.startswith("1 record.\n\n## Added\n\n- ")
    assert "(`cups-tarot`)" in notes


def test_nothing_changed(released: Path) -> None:
    assert release_notes(released, "2027-01-01") == (
        "1 record.\n\nNo record changed since 2027-01-01.\n"
    )


def test_an_added_record(released: Path) -> None:
    add_record(released)
    notes = notes_after_commit(released)
    assert notes.startswith("2 records.\n\n## Added\n")
    assert "(`new-tarot`)" in notes and "cups-tarot" not in notes


def test_a_corrected_surrogate_file(released: Path) -> None:
    surrogate = released / "records" / "11" / UID / "surrogate" / "major_arcana" / "00.toml"
    surrogate.write_text("")
    notes = notes_after_commit(released)
    assert "## Corrected" in notes and "## Added" not in notes


def test_a_renamed_record(released: Path) -> None:
    add_name(released, "a-later-title", UID)
    assert notes_after_commit(released) == (
        "1 record.\n\n## Renamed\n\n- `cups-tarot` is now `a-later-title`\n"
    )


def test_a_merged_record(released: Path) -> None:
    add_record(released)
    shutil.rmtree(released / "records" / "11" / UID)
    with open(released / "merged.toml", "a") as f:
        f.write(
            f'\n[[merge]]\nfrom = "{UID}"\ninto = "{OTHER_UID}"\n'
            'date = 2027-01-02\nreason = "duplicate"\n'
        )
    assert f"## Merged\n\n- `{UID}` into `{OTHER_UID}`\n" in notes_after_commit(released)


def test_an_unknown_tag(git_repo: Path) -> None:
    with pytest.raises(RefError):
        release_notes(git_repo, "2026-01-01")
