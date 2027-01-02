"""Test the database validation checks"""

import shutil
from pathlib import Path

import pytest
from conftest import MERGED_UID, UID, git

from tuckbox.check import check_repository
from tuckbox.check.failure import (
    ENTRY_CHANGED,
    FLIP_THROUGH_UNLISTED,
    FOREIGN_FILE,
    IDENTIFIER_MISMATCH,
    IMAGE_FILE,
    IMAGE_ROOT,
    INVALID_TOML,
    MERGE_CYCLE,
    MERGE_DANGLING,
    MERGED_DIRECTORY_KEPT,
    MERGED_TWICE,
    MERGED_UNKNOWN,
    MISPLACED_RECORD,
    MISSING_TABLE,
    NAME_DANGLING,
    NAME_NOT_SEGMENT,
    NAME_REASSIGNED,
    NAME_RESERVED,
    NO_CARD_LIST_SOURCE,
    NO_DECK_TOML,
    NO_PATTERN,
    NO_PUBLISHED_DATE,
    NO_RIGHTS_STATUS,
    OPEN_PACKAGE_UNNAMED,
    OUTSIDE_RECORD,
    PALETTE_WITHOUT_SOURCE,
    PUBLISHED_WITHOUT_URL,
    RECORD_UNNAMED,
    RESERVED_NOT_SEGMENT,
    RESERVED_REMOVED,
    RIGHTS_NOT_EVALUATED,
    SCHEMA,
    SELF_MERGE,
    URL_WITHOUT_PUBLISHED,
    VERSION_IN_SOURCE,
    VIDEO_NOT_HTTPS,
    VIDEO_REPEATED,
)

RDIR = f"records/11/{UID}"
DECK = f"{RDIR}/deck.toml"


def rules(root: Path, base: str | None = None) -> set[tuple[str, str]]:
    return {(f.path, f.rule) for f in check_repository(root, base)}


def edit(root: Path, rel: str, old: str, new: str) -> None:
    p = root / rel
    text = p.read_text()
    assert old in text, (rel, old)
    p.write_text(text.replace(old, new, 1))


def append(root: Path, rel: str, text: str) -> None:
    p = root / rel
    p.write_text(p.read_text() + text)


def touch(root: Path, rel: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"")


# ---- the passing record ---------------------------------------------------------------------


def test_good_fixture_passes(repo: Path) -> None:
    assert check_repository(repo) == []


def test_good_fixture_passes_in_git(git_repo: Path) -> None:
    assert check_repository(git_repo) == []


# ---- images ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "rel",
    [
        f"{RDIR}/surrogate/major_arcana/00.png",
        f"{RDIR}/cover.JPG",
        "docs/screenshot.webp",
        "logo.svg",
        "art.avif",
        "fool.gif",
        "fool.jpeg",
        "fool.ansi",
    ],
)
def test_image_file_fails(repo: Path, rel: str) -> None:
    touch(repo, rel)
    assert (rel, IMAGE_FILE) in rules(repo)


@pytest.mark.parametrize("root_dir", ["h750", "scalable", "ansi32"])
def test_image_root_fails(repo: Path, root_dir: str) -> None:
    rel = f"{RDIR}/{root_dir}/major_arcana/00.txt"
    touch(repo, rel)
    assert (rel, IMAGE_ROOT) in rules(repo)


def test_image_in_git_untracked_file_fails(git_repo: Path) -> None:
    touch(git_repo, f"{RDIR}/h750/major_arcana/00.png")
    assert (f"{RDIR}/h750/major_arcana/00.png", IMAGE_FILE) in rules(git_repo)


# ---- layout and identity ---------------------------------------------------------------------


def move_record(repo: Path, uid: str, shard: str | None = None) -> Path:
    dest = repo / "records" / (shard or uid[:2]) / uid
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(repo / RDIR, dest)
    return dest


def test_wrong_shard_fails(repo: Path) -> None:
    move_record(repo, UID, shard="12")
    assert (f"records/12/{UID}/deck.toml", MISPLACED_RECORD) in rules(repo)


def test_uppercase_uuid_fails(repo: Path) -> None:
    upper = "ABCDEF11-1111-4111-8111-111111111111"
    move_record(repo, upper, shard="ab")
    assert (f"records/ab/{upper}/deck.toml", MISPLACED_RECORD) in rules(repo)


def test_non_v4_uuid_fails(repo: Path) -> None:
    v1 = "11111111-1111-1111-8111-111111111111"
    move_record(repo, v1)
    assert (f"records/11/{v1}/deck.toml", MISPLACED_RECORD) in rules(repo)


def test_stray_file_in_record_fails(repo: Path) -> None:
    touch(repo, f"{RDIR}/README.md")
    assert (f"{RDIR}/README.md", FOREIGN_FILE) in rules(repo)


def test_top_level_card_backs_fails(repo: Path) -> None:
    touch(repo, f"{RDIR}/card_backs/default.toml")
    assert (f"{RDIR}/card_backs/default.toml", FOREIGN_FILE) in rules(repo)


def test_file_loose_in_shard_fails(repo: Path) -> None:
    touch(repo, "records/11/notes.toml")
    assert ("records/11/notes.toml", OUTSIDE_RECORD) in rules(repo)


def test_record_without_deck_toml_fails(repo: Path) -> None:
    (repo / DECK).unlink()
    assert (RDIR, NO_DECK_TOML) in rules(repo)


def test_identifier_mismatch_fails(repo: Path) -> None:
    edit(repo, DECK, f"deck/{UID}", "deck/33333333-3333-4333-8333-333333333333")
    assert (DECK, IDENTIFIER_MISMATCH) in rules(repo)


def test_version_in_source_fails(repo: Path) -> None:
    edit(
        repo,
        DECK,
        'name = "Cups Tarot"\n',
        'name = "Cups Tarot"\nversion = "1"\n',
    )
    assert (DECK, VERSION_IN_SOURCE) in rules(repo)


@pytest.mark.parametrize("table", ["decks.toml", "merged.toml"])
def test_missing_table_fails(repo: Path, table: str) -> None:
    (repo / table).unlink()
    assert (table, MISSING_TABLE) in rules(repo)


def test_bad_toml_fails(repo: Path) -> None:
    append(repo, DECK, "this is not toml\n")
    assert (DECK, INVALID_TOML) in rules(repo)


# ---- decks.toml ------------------------------------------------------------------------------


def add_name(repo: Path, name: str, uid: str = UID, added: str = "2026-12-13") -> None:
    append(repo, "decks.toml", f'\n[[deck]]\nname = "{name}"\nid = "{uid}"\nadded = {added}\n')


@pytest.mark.parametrize(
    "name", ["Example", "-example", "example-", "ex_ample", "", "ex ample"]
)
def test_ungrammatical_name_fails(repo: Path, name: str) -> None:
    add_name(repo, name)
    assert ("decks.toml", NAME_NOT_SEGMENT) in rules(repo)


def test_reserved_name_fails(repo: Path) -> None:
    add_name(repo, "about")
    assert ("decks.toml", NAME_RESERVED) in rules(repo)


def test_reserved_name_not_a_segment_fails(repo: Path) -> None:
    edit(repo, "decks.toml", '"submit"]', '"submit", "Submit"]')
    assert ("decks.toml", RESERVED_NOT_SEGMENT) in rules(repo)


def test_reassigned_name_fails(repo: Path) -> None:
    add_name(repo, "cups-tarot", uid=MERGED_UID)
    assert ("decks.toml", NAME_REASSIGNED) in rules(repo)


def test_retitle_and_back_passes(repo: Path) -> None:
    add_name(repo, "cups-tarot-2")
    add_name(repo, "cups-tarot")
    assert check_repository(repo) == []


def test_name_for_unknown_uuid_fails(repo: Path) -> None:
    add_name(repo, "ghost", uid="33333333-3333-4333-8333-333333333333")
    assert ("decks.toml", NAME_DANGLING) in rules(repo)


def test_record_without_name_fails(repo: Path) -> None:
    edit(
        repo,
        "decks.toml",
        f'name = "cups-tarot"\nid = "{UID}"\nadded = 2026-12-12\n',
        f'name = "cups-tarot"\nid = "{MERGED_UID}"\nadded = 2026-12-12\n',
    )
    assert (RDIR, RECORD_UNNAMED) in rules(repo)


def test_deck_entry_extra_key_fails(repo: Path) -> None:
    append(
        repo,
        "decks.toml",
        f'\n[[deck]]\nname = "x"\nid = "{UID}"\nadded = 2026-12-13\nnote = "hi"\n',
    )
    assert ("decks.toml", SCHEMA) in rules(repo)


def test_deck_entry_added_not_a_date_fails(repo: Path) -> None:
    add_name(repo, "cups-two", added='"2026-12-13"')
    assert ("decks.toml", SCHEMA) in rules(repo)


# ---- append-only -----------------------------------------------------------------------------


def test_append_passes(git_repo: Path) -> None:
    add_name(git_repo, "cups-tarot-2026")
    append(git_repo, "merged.toml", "# a comment\n")
    edit(git_repo, "decks.toml", "reserved =", "# a comment\nreserved =")
    assert check_repository(git_repo) == []


def test_edited_entry_fails(git_repo: Path) -> None:
    edit(git_repo, "decks.toml", "added = 2026-12-12", "added = 2026-12-11")
    assert ("decks.toml", ENTRY_CHANGED) in rules(git_repo)


def test_removed_entry_fails(git_repo: Path) -> None:
    p = git_repo / "decks.toml"
    p.write_text(p.read_text().split('\n[[deck]]\nname = "the-cups-tarot"')[0])
    assert ("decks.toml", ENTRY_CHANGED) in rules(git_repo)


def test_inserted_entry_fails(git_repo: Path) -> None:
    edit(
        git_repo,
        "decks.toml",
        '[[deck]]\nname = "the-cups-tarot"',
        f'[[deck]]\nname = "inserted"\nid = "{UID}"\nadded = 2026-12-13\n\n'
        '[[deck]]\nname = "the-cups-tarot"',
    )
    assert ("decks.toml", ENTRY_CHANGED) in rules(git_repo)


def test_removed_reserved_name_fails(git_repo: Path) -> None:
    edit(git_repo, "decks.toml", '"submit"', '"submitted"')
    assert ("decks.toml", RESERVED_REMOVED) in rules(git_repo)


def test_retired_reserved_name_can_be_removed(git_repo: Path) -> None:
    edit(git_repo, "decks.toml", '"submit"', '"submit", "art", "look", "static", "pagefind"')
    git(git_repo, "commit", "-q", "-am", "reserve asset names")
    edit(git_repo, "decks.toml", ', "art", "look", "static", "pagefind"', "")
    assert check_repository(git_repo) == []


def test_edited_merge_fails(git_repo: Path) -> None:
    edit(git_repo, "merged.toml", "duplicate submission", "duplicate")
    assert ("merged.toml", ENTRY_CHANGED) in rules(git_repo)


def test_base_without_file_passes(git_repo: Path) -> None:
    git(git_repo, "rm", "-q", "merged.toml")
    git(git_repo, "commit", "-q", "-m", "drop merged")
    (git_repo / "merged.toml").write_text(
        f'[[merge]]\nfrom = "{MERGED_UID}"\ninto = "{UID}"\ndate = 2026-12-12\nreason = "dup"\n'
    )
    assert check_repository(git_repo) == []


# ---- merged.toml -----------------------------------------------------------------------------


def add_merge(repo: Path, a: str, b: str, reason: str = "dup") -> None:
    append(
        repo,
        "merged.toml",
        f'\n[[merge]]\nfrom = "{a}"\ninto = "{b}"\ndate = 2026-12-13\nreason = "{reason}"\n',
    )


def test_merged_record_with_directory_fails(repo: Path) -> None:
    shutil.copytree(repo / RDIR, repo / f"records/22/{MERGED_UID}")
    edit(repo, f"records/22/{MERGED_UID}/deck.toml", f"deck/{UID}", f"deck/{MERGED_UID}")
    assert (f"records/22/{MERGED_UID}", MERGED_DIRECTORY_KEPT) in rules(repo)


def test_merge_cycle_fails(repo: Path) -> None:
    c = "33333333-3333-4333-8333-333333333333"
    add_merge(repo, c, "44444444-4444-4444-8444-444444444444")
    add_merge(repo, "44444444-4444-4444-8444-444444444444", c)
    assert ("merged.toml", MERGE_CYCLE) in rules(repo)


def test_merge_into_dead_record_fails(repo: Path) -> None:
    add_merge(
        repo, "33333333-3333-4333-8333-333333333333", "44444444-4444-4444-8444-444444444444"
    )
    assert ("merged.toml", MERGE_DANGLING) in rules(repo)


def test_merge_chain_to_live_record_passes(repo: Path) -> None:
    add_name(repo, "cups-tarot-3", uid="33333333-3333-4333-8333-333333333333")
    add_merge(repo, "33333333-3333-4333-8333-333333333333", MERGED_UID)
    assert check_repository(repo) == []


def test_self_merge_fails(repo: Path) -> None:
    add_merge(
        repo, "33333333-3333-4333-8333-333333333333", "33333333-3333-4333-8333-333333333333"
    )
    assert ("merged.toml", SELF_MERGE) in rules(repo)


def test_merge_twice_fails(repo: Path) -> None:
    add_merge(repo, MERGED_UID, UID)
    assert ("merged.toml", MERGED_TWICE) in rules(repo)


def test_merge_of_unnamed_record_fails(repo: Path) -> None:
    add_merge(repo, "33333333-3333-4333-8333-333333333333", UID)
    assert ("merged.toml", MERGED_UNKNOWN) in rules(repo)


def test_merge_missing_reason_fails(repo: Path) -> None:
    append(
        repo,
        "merged.toml",
        f'\n[[merge]]\nfrom = "33333333-3333-4333-8333-333333333333"\n'
        f'into = "{UID}"\ndate = 2026-12-13\n',
    )
    assert ("merged.toml", SCHEMA) in rules(repo)


# ---- swatch source ---------------------------------------------------------------------------


def set_app(repo: Path, body: str) -> None:
    edit(repo, DECK, 'swatch_source = "packager-owned-copy"\n', body)


def test_palette_without_swatch_source_fails(repo: Path) -> None:
    set_app(repo, "")
    assert (DECK, PALETTE_WITHOUT_SOURCE) in rules(repo)


def test_palette_with_swatch_source_none_fails(repo: Path) -> None:
    set_app(repo, 'swatch_source = "none"\n')
    assert (DECK, PALETTE_WITHOUT_SOURCE) in rules(repo)


def test_no_palette_needs_no_swatch_source(repo: Path) -> None:
    (repo / RDIR / "surrogate/major_arcana/00.toml").write_text("")
    set_app(repo, "")
    assert check_repository(repo) == []


def test_unknown_swatch_source_fails(repo: Path) -> None:
    set_app(repo, 'swatch_source = "found-online"\n')
    assert (DECK, SCHEMA) in rules(repo)


def test_rights_holder_published_needs_url(repo: Path) -> None:
    set_app(repo, 'swatch_source = "rights-holder-published"\n')
    assert (DECK, PUBLISHED_WITHOUT_URL) in rules(repo)


def test_rights_holder_published_with_url_passes(repo: Path) -> None:
    set_app(
        repo,
        'swatch_source = "rights-holder-published"\n'
        'swatch_source_url = "https://cups.example/press-kit"\n',
    )
    assert check_repository(repo) == []


def test_url_without_rights_holder_published_fails(repo: Path) -> None:
    set_app(
        repo,
        'swatch_source = "packager-owned-copy"\nswatch_source_url = "https://cups.example"\n',
    )
    assert (DECK, URL_WITHOUT_PUBLISHED) in rules(repo)


def test_open_package_needs_surrogate_for(repo: Path) -> None:
    set_app(repo, 'swatch_source = "open-package"\n')
    assert (DECK, OPEN_PACKAGE_UNNAMED) in rules(repo)


def test_open_package_with_surrogate_for_passes(repo: Path) -> None:
    set_app(repo, 'swatch_source = "open-package"\n')
    edit(
        repo,
        DECK,
        'related = [{ rel = "pattern"',
        'related = [{ rel = "surrogate_for", target = "land.arcana/deck/example-tarot" }, '
        '{ rel = "pattern"',
    )
    assert check_repository(repo) == []


def test_unknown_app_key_fails(repo: Path) -> None:
    set_app(repo, 'swatch_source = "packager-owned-copy"\nswatch_source_note = "scanned"\n')
    assert (DECK, SCHEMA) in rules(repo)


# ---- card list source ------------------------------------------------------------------------


def set_card_list_source(repo: Path, value: str) -> None:
    old = 'card_list_source = "packager-owned-copy"\n'
    edit(repo, DECK, old, f"card_list_source = {value}\n")


def add_to_deck(repo: Path, line: str) -> None:
    edit(repo, DECK, "[deck.product_ids]", f"{line}\n\n[deck.product_ids]")


def test_missing_card_list_source_fails(repo: Path) -> None:
    edit(repo, DECK, 'card_list_source = "packager-owned-copy"\n', "")
    assert rules(repo) == {(DECK, NO_CARD_LIST_SOURCE)}


def test_missing_app_table_fails(repo: Path) -> None:
    text = (repo / DECK).read_text()
    (repo / DECK).write_text(text.partition("[app.")[0])
    assert (DECK, NO_CARD_LIST_SOURCE) in rules(repo)


@pytest.mark.parametrize("value", ['""', '"Official YouTube"', '"none"', "true"])
def test_bad_card_list_source_fails(repo: Path, value: str) -> None:
    set_card_list_source(repo, value)
    assert (DECK, SCHEMA) in rules(repo)


def test_described_from_is_gone(repo: Path) -> None:
    append(repo, DECK, 'described_from = "Official YouTube"\n')
    assert (DECK, SCHEMA) in rules(repo)


def test_card_list_from_open_package_needs_surrogate_for(repo: Path) -> None:
    set_card_list_source(repo, '"open-package"')
    assert (DECK, OPEN_PACKAGE_UNNAMED) in rules(repo)


# ---- videos ----------------------------------------------------------------------------------


def add_video(
    repo: Path,
    kind: str = "flip-through",
    posted_by: str = "publisher",
    url: str = "https://cups.example/video",
) -> None:
    append(
        repo,
        DECK,
        '\n[[app."land.arcana.decks".videos]]\n'
        f'url = "{url}"\nposted_by = "{posted_by}"\nkind = "{kind}"\n',
    )


def test_flip_through_source_needs_a_video(repo: Path) -> None:
    set_card_list_source(repo, '"flip-through"')
    assert rules(repo) == {(DECK, FLIP_THROUGH_UNLISTED)}


@pytest.mark.parametrize("kind", ["trailer", "partial"])
def test_flip_through_source_needs_a_flip_through(repo: Path, kind: str) -> None:
    set_card_list_source(repo, '"flip-through"')
    add_video(repo, kind)
    assert rules(repo) == {(DECK, FLIP_THROUGH_UNLISTED)}


def test_flip_through_source_with_a_trailer_first_passes(repo: Path) -> None:
    set_card_list_source(repo, '"flip-through"')
    add_video(repo, "trailer", "artist", "https://cups.example/trailer")
    add_video(repo)
    assert check_repository(repo) == []


@pytest.mark.parametrize("kind", ["flip-through", "trailer", "partial"])
@pytest.mark.parametrize("posted_by", ["publisher", "artist", "creator"])
def test_video_passes_with_any_card_list_source(repo: Path, kind: str, posted_by: str) -> None:
    add_video(repo, kind, posted_by)
    assert check_repository(repo) == []


@pytest.mark.parametrize(
    ("kind", "posted_by"), [("review", "publisher"), ("flip-through", "someone")]
)
def test_unknown_video_value_fails(repo: Path, kind: str, posted_by: str) -> None:
    add_video(repo, kind, posted_by)
    assert (DECK, SCHEMA) in rules(repo)


@pytest.mark.parametrize("key", ["url", "posted_by", "kind"])
def test_video_needs_every_key(repo: Path, key: str) -> None:
    add_video(repo)
    lines = (repo / DECK).read_text().splitlines(keepends=True)
    (repo / DECK).write_text("".join(x for x in lines if not x.startswith(f"{key} =")))
    assert (DECK, SCHEMA) in rules(repo)


def test_unknown_video_key_fails(repo: Path) -> None:
    add_video(repo)
    append(repo, DECK, 'title = "Flip-through"\n')
    assert (DECK, SCHEMA) in rules(repo)


def test_video_without_https_fails(repo: Path) -> None:
    add_video(repo, url="http://cups.example/video")
    assert rules(repo) == {(DECK, VIDEO_NOT_HTTPS)}


def test_video_listed_twice_fails(repo: Path) -> None:
    add_video(repo)
    add_video(repo, "trailer")
    assert rules(repo) == {(DECK, VIDEO_REPEATED)}


def test_card_list_link_passes(repo: Path) -> None:
    add_to_deck(repo, 'links = [{ rel = "x_card_list", url = "https://cups.example/cards" }]')
    assert check_repository(repo) == []


# ---- rights status (DECK.md §6.9) ------------------------------------------------------------


def test_missing_rights_status_fails(repo: Path) -> None:
    edit(repo, DECK, 'rights_status = "https://rightsstatements.org/vocab/InC/1.0/"\n', "")
    assert (DECK, NO_RIGHTS_STATUS) in rules(repo)


@pytest.mark.parametrize(
    "uri",
    [
        "https://rightsstatements.org/vocab/CNE/1.0/",
        "http://rightsstatements.org/vocab/CNE/1.0/",
        "https://rightsstatements.org/vocab/CNE/1.0",
    ],
)
def test_rights_not_evaluated_fails(repo: Path, uri: str) -> None:
    edit(repo, DECK, "https://rightsstatements.org/vocab/InC/1.0/", uri)
    assert (DECK, RIGHTS_NOT_EVALUATED) in rules(repo)


def test_undetermined_rights_pass(repo: Path) -> None:
    uri = "https://rightsstatements.org/vocab/UND/1.0/"
    edit(repo, DECK, "https://rightsstatements.org/vocab/InC/1.0/", uri)
    assert check_repository(repo) == []


# ---- pattern and published date (DECK.md §4.1.2.1, §4.1.6) -----------------------------------


def test_missing_pattern_warns(repo: Path) -> None:
    edit(repo, DECK, 'rel = "pattern"', 'rel = "derived_from"')
    (found,) = check_repository(repo)
    assert (found.rule, found.is_warning) == (NO_PATTERN, True)


def test_missing_published_date_warns(repo: Path) -> None:
    edit(repo, DECK, 'published_date = "2020"\n', "")
    (found,) = check_repository(repo)
    assert (found.rule, found.is_warning) == (NO_PUBLISHED_DATE, True)
