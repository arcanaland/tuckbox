"""A problem discovered via validation"""

from dataclasses import dataclass
from typing import Final, override

# Section 1: The repository
MISSING_TABLE: Final = "DB101"
INVALID_TOML: Final = "DB102"
SCHEMA: Final = "DB103"
IMAGE_FILE: Final = "DB104"
IMAGE_ROOT: Final = "DB105"

# Section 2: Records
OUTSIDE_RECORD: Final = "DB201"
MISPLACED_RECORD: Final = "DB202"
FOREIGN_FILE: Final = "DB203"
NO_DECK_TOML: Final = "DB204"
IDENTIFIER_MISMATCH: Final = "DB205"
VERSION_IN_SOURCE: Final = "DB206"
NO_RIGHTS_STATUS: Final = "DB207"
PALETTE_WITHOUT_SOURCE: Final = "DB208"
PUBLISHED_WITHOUT_URL: Final = "DB209"
URL_WITHOUT_PUBLISHED: Final = "DB210"
OPEN_PACKAGE_UNNAMED: Final = "DB211"
RIGHTS_NOT_EVALUATED: Final = "DB212"
FLIP_THROUGH_UNLISTED: Final = "DB213"
NO_CARD_LIST_SOURCE: Final = "DB214"
# DB215 and DB216 are spoken for
VIDEO_NOT_HTTPS: Final = "DB217"
VIDEO_REPEATED: Final = "DB218"
# DB219 is retired
NO_PATTERN: Final = "DB220"
NO_PUBLISHED_DATE: Final = "DB221"

# Section 3: decks.toml
NAME_NOT_SEGMENT: Final = "DB301"
NAME_RESERVED: Final = "DB302"
NAME_REASSIGNED: Final = "DB303"
NAME_DANGLING: Final = "DB304"
RECORD_UNNAMED: Final = "DB305"
RESERVED_NOT_SEGMENT: Final = "DB306"

# Section 4: merged.toml
SELF_MERGE: Final = "DB401"
MERGED_TWICE: Final = "DB402"
MERGED_DIRECTORY_KEPT: Final = "DB403"
MERGE_CYCLE: Final = "DB404"
MERGE_DANGLING: Final = "DB405"
MERGED_UNKNOWN: Final = "DB406"

# Section 5: append-only log
ENTRY_CHANGED: Final = "DB501"
RESERVED_REMOVED: Final = "DB502"

# Reported, but they don't fail the check
WARNINGS: Final = frozenset({NO_PATTERN, NO_PUBLISHED_DATE})


@dataclass(frozen=True, order=True)
class Failure:
    path: str
    rule: str
    message: str

    @property
    def is_warning(self) -> bool:
        return self.rule in WARNINGS

    @override
    def __str__(self) -> str:
        level = "warning: " if self.is_warning else ""
        return f"{self.path}: {level}{self.rule} {self.message}"
