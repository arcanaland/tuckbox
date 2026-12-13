"""A problem the checks found, and the rule it broke.

Each rule has a code, numbered by the section of docs/DATABASE.md that states it: DB1xx the
repository (§2), DB2xx records (§3), DB3xx decks.toml (§4), DB4xx merged.toml (§5) and DB5xx
the append-only tables (§6). A code never changes meaning, and a retired code is never reused.
"""

from dataclasses import dataclass
from typing import Final, override

# §2 The repository
MISSING_TABLE: Final = "DB101"
INVALID_TOML: Final = "DB102"
SCHEMA: Final = "DB103"
IMAGE_FILE: Final = "DB104"
IMAGE_ROOT: Final = "DB105"

# §3 Records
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

# §4 decks.toml
NAME_NOT_SEGMENT: Final = "DB301"
NAME_RESERVED: Final = "DB302"
NAME_REASSIGNED: Final = "DB303"
NAME_DANGLING: Final = "DB304"
RECORD_UNNAMED: Final = "DB305"
RESERVED_NOT_SEGMENT: Final = "DB306"

# §5 merged.toml
SELF_MERGE: Final = "DB401"
MERGED_TWICE: Final = "DB402"
MERGED_DIRECTORY_KEPT: Final = "DB403"
MERGE_CYCLE: Final = "DB404"
MERGE_DANGLING: Final = "DB405"
MERGED_UNKNOWN: Final = "DB406"

# §6 Append-only tables
ENTRY_CHANGED: Final = "DB501"
RESERVED_REMOVED: Final = "DB502"


@dataclass(frozen=True, order=True)
class Failure:
    path: str
    rule: str
    message: str

    @override
    def __str__(self) -> str:
        return f"{self.path}: {self.rule} {self.message}"
