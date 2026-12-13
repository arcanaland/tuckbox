"""generate_surrogates and `tuckbox surrogate`, against a package made at test time.

The package's images are drawn in a temp dir: no image file is kept in the repository.
"""

import tomllib
from pathlib import Path

import pytest
from conftest import UID
from PIL import Image

from tuckbox.arcana import SurrogateSourceError, generate_surrogates
from tuckbox.cli import app

PACKAGE_ID = "land.arcana/deck/example"


def draw(path: Path, height: int, split: float = 0.75) -> None:
    """A card `height` px tall: the top `split` of it red, the rest blue."""
    path.parent.mkdir(parents=True, exist_ok=True)
    width = max(1, height * 3 // 5)
    image = Image.new("RGBA", (width, height), (200, 30, 30, 255))
    image.paste((30, 30, 200, 255), (0, round(height * split), width, height))
    image.save(path)


@pytest.fixture
def package(tmp_path: Path) -> Path:
    root = tmp_path / "package"
    root.mkdir()
    (root / "deck.toml").write_text(
        "[deck]\n"
        'schema_version = "2.0"\n'
        'name = "Example"\n'
        f'identifier = "{PACKAGE_ID}"\n'
        'version = "1"\n'
        'derivation = "full"\n'
    )
    draw(root / "h40/major_arcana/00.png", 40)
    draw(root / "h20/major_arcana/00.png", 20)
    draw(root / "h40/major_arcana/01.png", 40)
    draw(root / "h40/card_backs/default.png", 40, split=0.5)
    (root / "scalable/major_arcana").mkdir(parents=True)
    (root / "scalable/major_arcana/02.svg").write_text("<svg/>")
    return root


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
    manifest.write_text(manifest.read_text().replace('"full"', '"none"'))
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
            "[deck.product_ids]",
            'related = [{ rel = "surrogate_for", target = "land.arcana/deck/another" }]\n\n'
            "[deck.product_ids]",
        )
    )
    monkeypatch.chdir(repo)
    assert run("surrogate", str(package), UID) == 1
    manifest.write_text(manifest.read_text().replace("deck/another", "deck/example"))
    assert run("surrogate", str(package), UID) == 0
    assert run("check") == 0


def test_cli_outside_a_repo_is_a_usage_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as e:
        run("check")
    assert e.value.code == 2
