import shutil
import subprocess
from pathlib import Path

import pytest

GOOD = Path(__file__).resolve().parent / "fixtures" / "good"
UID = "11111111-1111-4111-8111-111111111111"
MERGED_UID = "22222222-2222-4222-8222-222222222222"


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
