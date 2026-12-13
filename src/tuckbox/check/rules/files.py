"""Rules about which files exist: no images anywhere, and records laid out as records."""

import re
from collections.abc import Iterator
from pathlib import PurePosixPath

from tuckbox.check.failure import (
    FOREIGN_FILE,
    IMAGE_FILE,
    IMAGE_ROOT,
    MISPLACED_RECORD,
    NO_DECK_TOML,
    OUTSIDE_RECORD,
    Failure,
)
from tuckbox.check.model import RecordPath, Snapshot, record_path

# No artwork at any size. Extensions are matched case-insensitively.
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif", ".svg", ".ansi"}
# DECK.md §6.7.1's image roots other than surrogate/, matched as any path segment.
IMAGE_ROOT_PATTERN = re.compile(r"scalable|h[0-9]+|ansi[0-9]+")


def no_images(snapshot: Snapshot) -> Iterator[Failure]:
    for f in snapshot.tree.files:
        p = PurePosixPath(f)
        image_root = next((d for d in p.parts[:-1] if IMAGE_ROOT_PATTERN.fullmatch(d)), None)
        if p.suffix.lower() in IMAGE_EXTENSIONS:
            message = f"image file ({p.suffix}) in the tree; records carry no artwork"
            yield Failure(f, IMAGE_FILE, message)
        elif image_root is not None:
            message = (
                f"inside an image root '{image_root}/' (DECK.md §6.7.1); "
                "records carry no artwork"
            )
            yield Failure(f, IMAGE_ROOT, message)


def records_laid_out(snapshot: Snapshot) -> Iterator[Failure]:
    for f in snapshot.tree.under("records/"):
        if (problem := _layout_problem(record_path(f))) is not None:
            yield Failure(f, *problem)


def _layout_problem(p: RecordPath | None) -> tuple[str, str] | None:
    if p is None:
        return OUTSIDE_RECORD, "a file under records/ must be in records/<xx>/<uuid>/"
    if not p.well_placed:
        message = f"{p.directory}/ isn't records/<first two hex digits>/<lowercase UUID v4>/"
        return MISPLACED_RECORD, message
    if not _belongs_in_record(p.rest):
        return (
            FOREIGN_FILE,
            "a record holds only deck.toml, names/*.toml and surrogate/**/*.toml",
        )
    return None


def _belongs_in_record(rest: tuple[str, ...]) -> bool:
    return (
        rest == ("deck.toml",)
        or (len(rest) == 2 and rest[0] == "names" and rest[1].endswith(".toml"))
        or (len(rest) >= 2 and rest[0] == "surrogate" and rest[-1].endswith(".toml"))
    )


def records_have_deck_toml(snapshot: Snapshot) -> Iterator[Failure]:
    for directory in sorted(snapshot.record_dirs.values()):
        if f"{directory}/deck.toml" not in snapshot.tree:
            yield Failure(directory, NO_DECK_TOML, "record has no deck.toml")


RULES = (no_images, records_laid_out, records_have_deck_toml)
