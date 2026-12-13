"""A problem the checks found, and the rule it broke."""

from dataclasses import dataclass
from typing import override


@dataclass(frozen=True, order=True)
class Failure:
    path: str
    rule: str
    message: str

    @override
    def __str__(self) -> str:
        return f"{self.path}: {self.rule}: {self.message}"
