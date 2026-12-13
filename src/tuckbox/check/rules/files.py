"""Rules about which files exist: no images anywhere, and records laid out as records."""

import re
from collections.abc import Iterator
from pathlib import PurePosixPath

from tuckbox.check.failure import Failure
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
            yield Failure(f, "image", message)
        elif image_root is not None:
            message = (
                f"inside an image root '{image_root}/' (DECK.md §6.7.1); "
                "records carry no artwork"
            )
            yield Failure(f, "image", message)


def records_laid_out(snapshot: Snapshot) -> Iterator[Failure]:
    for f in snapshot.tree.under("records/"):
        if (message := _layout_problem(record_path(f))) is not None:
            yield Failure(f, "layout", message)


def _layout_problem(p: RecordPath | None) -> str | None:
    if p is None:
        return "a file under records/ must be in records/<xx>/<uuid>/"
    if not p.well_placed:
        return f"{p.directory}/ isn't records/<first two hex digits>/<lowercase UUID v4>/"
    if not _belongs_in_record(p.rest):
        return "a record holds only deck.toml, names/*.toml and surrogate/**/*.toml"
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
            yield Failure(directory, "layout", "record has no deck.toml")


RULES = (no_images, records_laid_out, records_have_deck_toml)
