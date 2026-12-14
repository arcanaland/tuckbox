import shutil
import subprocess
from pathlib import Path

import pytest
from PIL import Image

FIXTURES = Path(__file__).resolve().parent / "fixtures"
GOOD = FIXTURES / "good"
PACKAGES = FIXTURES / "packages"
UID = "11111111-1111-4111-8111-111111111111"
MERGED_UID = "22222222-2222-4222-8222-222222222222"
PACKAGE_ID = "land.arcana/deck/example-tarot"

# The package fixtures' images, drawn at test time so that the repository holds no image file
# (no artwork in this tree). The h<N> root is the height. A card back is half red and half blue.
PACKAGE_IMAGES: dict[str, list[str]] = {
    "example-tarot": [
        "h40/major_arcana/00.png",
        "h20/major_arcana/00.png",
        "h40/major_arcana/01.png",
        "h40/card_backs/default.png",
        "scalable/major_arcana/02.svg",
    ],
    "standard-tarot": [
        "h40/major_arcana/00.png",
        "h40/major_arcana/01.png",
        "h40/major_arcana/extra.png",
        "h40/card_backs/default.png",
    ],
    "invalid-tarot": ["h40/major_arcana/00.png"],
}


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


def unpack(name: str, tmp_path: Path, *, images: bool = True) -> Path:
    """A copy of the package fixture `name`, with its images drawn unless `images` is false."""
    root = tmp_path / name
    shutil.copytree(PACKAGES / name, root)
    for rel in PACKAGE_IMAGES[name] if images else []:
        path = root / rel
        if path.suffix == ".svg":
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("<svg/>")
        else:
            split = 0.5 if path.parent.name == "card_backs" else 0.75
            draw(path, int(Path(rel).parts[0][1:]), split)
    return root


@pytest.fixture
def package(tmp_path: Path) -> Path:
    """Independent Artist: Pixie Harris's open package, Example Tarot."""
    return unpack("example-tarot", tmp_path)


@pytest.fixture
def standard(tmp_path: Path) -> Path:
    """Large Publisher: Standard Tarot, a commercial deck with an extra card and a name file."""
    return unpack("standard-tarot", tmp_path)


@pytest.fixture
def invalid(tmp_path: Path) -> Path:
    """Clumsy Packager: Invalid Tarot, with no identifier and derivation "none"."""
    return unpack("invalid-tarot", tmp_path)
