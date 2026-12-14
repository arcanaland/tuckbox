import shutil
import subprocess
from pathlib import Path

import pytest
from PIL import Image

GOOD = Path(__file__).resolve().parent / "fixtures" / "good"
UID = "11111111-1111-4111-8111-111111111111"
MERGED_UID = "22222222-2222-4222-8222-222222222222"
PACKAGE_ID = "land.arcana/deck/example"


def git(root: Path, *args: str) -> None:
    subprocess.run(
        [
            "git",
            "-C",
            str(root),
            "-c",
            "user.name=test",
            "-c",
            "user.email=test@example.invalid",
            "-c",
            "commit.gpgsign=false",
            *args,
        ],
        check=True,
        capture_output=True,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A copy of the passing fixture in a fresh git work tree, with nothing committed."""
    root = tmp_path / "repo"
    shutil.copytree(GOOD, root)
    git(root, "init", "-q", "-b", "main")
    return root


@pytest.fixture
def git_repo(repo: Path) -> Path:
    """The passing fixture committed on a `main` branch."""
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "fixture")
    return repo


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
