"""One failing case per check rule, against copies of fixtures/good.

The fixtures hold no image files. The image checks create zero-byte files in a temp dir.
"""

import shutil
from pathlib import Path

import pytest
from conftest import MERGED_UID, UID, git

from tuckbox.check import check_repository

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
    assert (rel, "image") in rules(repo)


@pytest.mark.parametrize("root_dir", ["h750", "scalable", "ansi32"])
def test_image_root_fails(repo: Path, root_dir: str) -> None:
    rel = f"{RDIR}/{root_dir}/major_arcana/00.txt"
    touch(repo, rel)
    assert (rel, "image") in rules(repo)


def test_image_in_git_untracked_file_fails(git_repo: Path) -> None:
    touch(git_repo, f"{RDIR}/h750/major_arcana/00.png")
    assert (f"{RDIR}/h750/major_arcana/00.png", "image") in rules(git_repo)


def test_thumbhash_fails(repo: Path) -> None:
    append(
        repo,
        f"{RDIR}/surrogate/major_arcana/00.toml",
        'thumbhash = "1QcSHQRnh493V4dIh4eXh1h4kJUI"\n',
    )
    assert (f"{RDIR}/surrogate/major_arcana/00.toml", "thumbhash") in rules(repo)


# ---- layout and identity ---------------------------------------------------------------------


def move_record(repo: Path, uid: str, shard: str | None = None) -> Path:
    dest = repo / "records" / (shard or uid[:2]) / uid
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(repo / RDIR, dest)
    return dest


def test_wrong_shard_fails(repo: Path) -> None:
    move_record(repo, UID, shard="12")
    assert (f"records/12/{UID}/deck.toml", "layout") in rules(repo)


def test_uppercase_uuid_fails(repo: Path) -> None:
    upper = "ABCDEF11-1111-4111-8111-111111111111"
    move_record(repo, upper, shard="ab")
    assert (f"records/ab/{upper}/deck.toml", "layout") in rules(repo)


def test_non_v4_uuid_fails(repo: Path) -> None:
    v1 = "11111111-1111-1111-8111-111111111111"
    move_record(repo, v1)
    assert (f"records/11/{v1}/deck.toml", "layout") in rules(repo)


def test_stray_file_in_record_fails(repo: Path) -> None:
    touch(repo, f"{RDIR}/README.md")
    assert (f"{RDIR}/README.md", "layout") in rules(repo)


def test_top_level_card_backs_fails(repo: Path) -> None:
    touch(repo, f"{RDIR}/card_backs/default.toml")
    assert (f"{RDIR}/card_backs/default.toml", "layout") in rules(repo)


def test_file_loose_in_shard_fails(repo: Path) -> None:
    touch(repo, "records/11/notes.toml")
    assert ("records/11/notes.toml", "layout") in rules(repo)


def test_record_without_deck_toml_fails(repo: Path) -> None:
    (repo / DECK).unlink()
    assert (RDIR, "layout") in rules(repo)


def test_identifier_mismatch_fails(repo: Path) -> None:
    edit(repo, DECK, f"deck/{UID}", "deck/33333333-3333-4333-8333-333333333333")
    assert (DECK, "identifier") in rules(repo)


def test_version_in_source_fails(repo: Path) -> None:
    edit(
        repo,
        DECK,
        'name = "The Example Tarot"\n',
        'name = "The Example Tarot"\nversion = "1"\n',
    )
    assert (DECK, "version") in rules(repo)


def test_bad_toml_fails(repo: Path) -> None:
    append(repo, DECK, "this is not toml\n")
    assert (DECK, "toml") in rules(repo)


# ---- decks.toml ------------------------------------------------------------------------------


def add_name(repo: Path, name: str, uid: str = UID, added: str = "2026-12-13") -> None:
    append(repo, "decks.toml", f'\n[[deck]]\nname = "{name}"\nid = "{uid}"\nadded = {added}\n')


@pytest.mark.parametrize(
    "name", ["Example", "-example", "example-", "ex_ample", "", "ex ample"]
)
def test_ungrammatical_name_fails(repo: Path, name: str) -> None:
    add_name(repo, name)
    assert ("decks.toml", "name") in rules(repo)


def test_reserved_name_fails(repo: Path) -> None:
    add_name(repo, "about")
    assert ("decks.toml", "name") in rules(repo)


def test_reassigned_name_fails(repo: Path) -> None:
    add_name(repo, "example-tarot", uid=MERGED_UID)
    assert ("decks.toml", "name") in rules(repo)


def test_retitle_and_back_passes(repo: Path) -> None:
    add_name(repo, "example-tarot-2")
    add_name(repo, "example-tarot")
    assert check_repository(repo) == []


def test_name_for_unknown_uuid_fails(repo: Path) -> None:
    add_name(repo, "ghost", uid="33333333-3333-4333-8333-333333333333")
    assert ("decks.toml", "name") in rules(repo)


def test_record_without_name_fails(repo: Path) -> None:
    edit(
        repo,
        "decks.toml",
        f'name = "example-tarot"\nid = "{UID}"\nadded = 2026-12-12\n',
        f'name = "example-tarot"\nid = "{MERGED_UID}"\nadded = 2026-12-12\n',
    )
    assert (RDIR, "name") in rules(repo)


def test_deck_entry_extra_key_fails(repo: Path) -> None:
    append(
        repo,
        "decks.toml",
        f'\n[[deck]]\nname = "x"\nid = "{UID}"\nadded = 2026-12-13\nnote = "hi"\n',
    )
    assert ("decks.toml", "schema") in rules(repo)


def test_deck_entry_added_not_a_date_fails(repo: Path) -> None:
    add_name(repo, "example-two", added='"2026-12-13"')
    assert ("decks.toml", "schema") in rules(repo)


# ---- append-only -----------------------------------------------------------------------------


def test_append_passes(git_repo: Path) -> None:
    add_name(git_repo, "example-tarot-2026")
    append(git_repo, "merged.toml", "# a comment\n")
    edit(git_repo, "decks.toml", "reserved =", "# a comment\nreserved =")
    assert check_repository(git_repo) == []


def test_edited_entry_fails(git_repo: Path) -> None:
    edit(git_repo, "decks.toml", "added = 2026-12-12", "added = 2026-12-11")
    assert ("decks.toml", "append-only") in rules(git_repo)


def test_removed_entry_fails(git_repo: Path) -> None:
    p = git_repo / "decks.toml"
    p.write_text(p.read_text().split('\n[[deck]]\nname = "the-example-tarot"')[0])
    assert ("decks.toml", "append-only") in rules(git_repo)


def test_inserted_entry_fails(git_repo: Path) -> None:
    edit(
        git_repo,
        "decks.toml",
        '[[deck]]\nname = "the-example-tarot"',
        f'[[deck]]\nname = "inserted"\nid = "{UID}"\nadded = 2026-12-13\n\n'
        '[[deck]]\nname = "the-example-tarot"',
    )
    assert ("decks.toml", "append-only") in rules(git_repo)


def test_removed_reserved_name_fails(git_repo: Path) -> None:
    edit(git_repo, "decks.toml", '"submit"', '"submitted"')
    assert ("decks.toml", "append-only") in rules(git_repo)


def test_edited_merge_fails(git_repo: Path) -> None:
    edit(git_repo, "merged.toml", "duplicate submission", "duplicate")
    assert ("merged.toml", "append-only") in rules(git_repo)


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
    assert (f"records/22/{MERGED_UID}", "merge") in rules(repo)


def test_merge_cycle_fails(repo: Path) -> None:
    c = "33333333-3333-4333-8333-333333333333"
    add_merge(repo, c, "44444444-4444-4444-8444-444444444444")
    add_merge(repo, "44444444-4444-4444-8444-444444444444", c)
    assert ("merged.toml", "merge") in rules(repo)


def test_merge_into_dead_record_fails(repo: Path) -> None:
    add_merge(
        repo, "33333333-3333-4333-8333-333333333333", "44444444-4444-4444-8444-444444444444"
    )
    assert ("merged.toml", "merge") in rules(repo)


def test_merge_chain_to_live_record_passes(repo: Path) -> None:
    add_merge(repo, "33333333-3333-4333-8333-333333333333", MERGED_UID)
    assert check_repository(repo) == []


def test_self_merge_fails(repo: Path) -> None:
    add_merge(
        repo, "33333333-3333-4333-8333-333333333333", "33333333-3333-4333-8333-333333333333"
    )
    assert ("merged.toml", "merge") in rules(repo)


def test_merge_twice_fails(repo: Path) -> None:
    add_merge(repo, MERGED_UID, UID)
    assert ("merged.toml", "merge") in rules(repo)


def test_merge_missing_reason_fails(repo: Path) -> None:
    append(
        repo,
        "merged.toml",
        f'\n[[merge]]\nfrom = "33333333-3333-4333-8333-333333333333"\n'
        f'into = "{UID}"\ndate = 2026-12-13\n',
    )
    assert ("merged.toml", "schema") in rules(repo)


# ---- swatch source ---------------------------------------------------------------------------


def set_app(repo: Path, body: str) -> None:
    edit(repo, DECK, 'swatch_source = "packager-owned-copy"\n', body)


def test_palette_without_swatch_source_fails(repo: Path) -> None:
    set_app(repo, "")
    assert (DECK, "swatch-source") in rules(repo)


def test_palette_with_swatch_source_none_fails(repo: Path) -> None:
    set_app(repo, 'swatch_source = "none"\n')
    assert (DECK, "swatch-source") in rules(repo)


def test_no_palette_needs_no_swatch_source(repo: Path) -> None:
    (repo / RDIR / "surrogate/major_arcana/00.toml").write_text("")
    set_app(repo, "")
    assert check_repository(repo) == []


def test_unknown_swatch_source_fails(repo: Path) -> None:
    set_app(repo, 'swatch_source = "found-online"\n')
    assert (DECK, "swatch-source") in rules(repo)


def test_rights_holder_published_needs_url(repo: Path) -> None:
    set_app(repo, 'swatch_source = "rights-holder-published"\n')
    assert (DECK, "swatch-source") in rules(repo)


def test_rights_holder_published_with_url_passes(repo: Path) -> None:
    set_app(
        repo,
        'swatch_source = "rights-holder-published"\n'
        'swatch_source_url = "https://example.com/deck"\n',
    )
    assert check_repository(repo) == []


def test_url_without_rights_holder_published_fails(repo: Path) -> None:
    set_app(
        repo,
        'swatch_source = "packager-owned-copy"\nswatch_source_url = "https://example.com"\n',
    )
    assert (DECK, "swatch-source") in rules(repo)


def test_open_package_needs_surrogate_for(repo: Path) -> None:
    set_app(repo, 'swatch_source = "open-package"\n')
    assert (DECK, "swatch-source") in rules(repo)


def test_open_package_with_surrogate_for_passes(repo: Path) -> None:
    set_app(repo, 'swatch_source = "open-package"\n')
    edit(
        repo,
        DECK,
        "[deck.product_ids]",
        'related = [{ rel = "surrogate_for", target = "land.arcana/deck/example" }]\n\n'
        "[deck.product_ids]",
    )
    assert check_repository(repo) == []


def test_unknown_app_key_fails(repo: Path) -> None:
    set_app(repo, 'swatch_source = "packager-owned-copy"\nswatch_source_note = "scanned"\n')
    assert (DECK, "app") in rules(repo)


# ---- rights status and correspondence (DECK.md §6.9) -----------------------------------------


def test_missing_rights_status_fails(repo: Path) -> None:
    edit(repo, DECK, 'rights_status = "https://rightsstatements.org/vocab/InC/1.0/"\n', "")
    assert (DECK, "rights-status") in rules(repo)


def drop_product_ids(repo: Path) -> None:
    edit(repo, DECK, '[deck.product_ids]\nisbn = "9780000000002"\n', "")


def test_no_correspondence_fails(repo: Path) -> None:
    drop_product_ids(repo)
    assert (DECK, "correspondence") in rules(repo)


def test_product_ids_none_passes(repo: Path) -> None:
    drop_product_ids(repo)
    set_app(repo, 'swatch_source = "packager-owned-copy"\nproduct_ids_none = true\n')
    assert check_repository(repo) == []


def test_product_ids_none_false_fails(repo: Path) -> None:
    drop_product_ids(repo)
    set_app(repo, 'swatch_source = "packager-owned-copy"\nproduct_ids_none = false\n')
    assert (DECK, "product-ids") in rules(repo)


def test_product_ids_none_with_product_ids_fails(repo: Path) -> None:
    set_app(repo, 'swatch_source = "packager-owned-copy"\nproduct_ids_none = true\n')
    assert (DECK, "product-ids") in rules(repo)
