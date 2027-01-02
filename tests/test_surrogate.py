"""generate_surrogates and `tuckbox surrogate`, against a package made at test time.

The package's images are drawn in a temp dir: no image file is kept in the repository.
"""

import tomllib
from pathlib import Path

import pytest
from conftest import PACKAGE_ID, UID

from tuckbox.arcana import SurrogateSourceError, generate_surrogates
from tuckbox.cli import app


def record(repo: Path) -> Path:
    return repo / "records" / "11" / UID


def palette(path: Path) -> list[str]:
    return [str(c) for c in tomllib.loads(path.read_text())["palette"]]


def test_extract_writes_palettes_and_no_images(repo: Path, package: Path) -> None:
    report = generate_surrogates(package, record(repo))
    assert report.written == 3  # two cards and the back
    assert report.skipped == ["major_arcana.02"]  # SVG only: nothing to decode
    out = record(repo) / "surrogate"
    files = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
    assert files == ["card_backs/default.toml", "major_arcana/00.toml", "major_arcana/01.toml"]
    assert palette(out / "major_arcana/00.toml")[:2] == ["#c81e1e", "#1e1ec8"]
    weights = tomllib.loads((out / "card_backs/default.toml").read_text())["palette_weights"]
    assert weights[:2] == [0.5, 0.5]


def test_extract_replaces_the_old_surrogates(repo: Path, package: Path) -> None:
    stale = record(repo) / "surrogate/minor_arcana/cups/ace.toml"
    stale.parent.mkdir(parents=True)
    stale.write_text('palette = ["#000000"]\n')
    generate_surrogates(package, record(repo))
    assert not stale.exists()


def test_extract_refuses_derivation_none(repo: Path, package: Path) -> None:
    manifest = package / "deck.toml"
    manifest.write_text(
        manifest.read_text().replace('derivation = "full"', 'derivation = "none"')
    )
    before = (record(repo) / "surrogate/major_arcana/00.toml").read_text()
    with pytest.raises(SurrogateSourceError, match="derivation"):
        generate_surrogates(package, record(repo))
    assert (record(repo) / "surrogate/major_arcana/00.toml").read_text() == before


def test_extract_refuses_the_wrong_package(repo: Path, package: Path) -> None:
    with pytest.raises(SurrogateSourceError, match="surrogate_for"):
        generate_surrogates(package, record(repo), "land.arcana/deck/another")


# ---- the command ------------------------------------------------------------------------


def run(*tokens: str) -> object:
    return app(list(tokens), result_action="return_value")


def test_cli_check(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(repo / "records")
    assert run("check") == 0
    (record(repo) / "stray.png").write_bytes(b"")
    assert run("check") == 1


def test_cli_surrogate_holds_an_open_package_record_to_its_package(
    repo: Path, package: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    manifest = record(repo) / "deck.toml"
    manifest.write_text(
        manifest.read_text()
        .replace('"packager-owned-copy"', '"open-package"')
        .replace(
            'related = [{ rel = "pattern"',
            'related = [{ rel = "surrogate_for", target = "land.arcana/deck/another" }, '
            '{ rel = "pattern"',
        )
    )
    monkeypatch.chdir(repo)
    assert run("surrogate", str(package), UID) == 1
    manifest.write_text(manifest.read_text().replace("land.arcana/deck/another", PACKAGE_ID))
    assert run("surrogate", str(package), UID) == 0
    assert run("check") == 0


def test_cli_check_passes_with_warnings(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    manifest = record(repo) / "deck.toml"
    manifest.write_text(manifest.read_text().replace('published_date = "2020"\n', ""))
    monkeypatch.chdir(repo)
    assert run("check") == 0
    captured = capsys.readouterr()
    assert "warning: DB221" in captured.out
    assert "1 warning(s)" in captured.err


def test_cli_outside_a_repo_is_a_usage_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as e:
        run("check")
    assert e.value.code == 2
