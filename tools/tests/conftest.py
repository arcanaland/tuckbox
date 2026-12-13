import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

GOOD = Path(__file__).resolve().parent / "fixtures" / "good"
UID = "11111111-1111-4111-8111-111111111111"
MERGED_UID = "22222222-2222-4222-8222-222222222222"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A copy of the passing fixture, not a git work tree."""
    root = tmp_path / "repo"
    shutil.copytree(GOOD, root)
    return root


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
def git_repo(repo: Path) -> Path:
    """The passing fixture committed on a `main` branch."""
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "fixture")
    return repo
