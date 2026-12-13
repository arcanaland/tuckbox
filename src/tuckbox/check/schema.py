"""Pydantic schema stuff"""

import re
from collections.abc import Callable
from typing import Annotated, LiteralString

from pydantic import AfterValidator, BaseModel, ConfigDict, ValidationError
from pydantic_core import ErrorDetails, PydanticCustomError

from tuckbox.check.failure import NAME_NOT_SEGMENT, SCHEMA, Failure
from tuckbox.records import SEGMENT_PATTERN, UUID_V4_PATTERN

_OWN_RULES: set[str] = set()


class Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


def rule_error(
    rule: LiteralString, message: LiteralString, value: object = None
) -> PydanticCustomError:
    """An error whose type is a tuckbox rule."""
    _OWN_RULES.add(rule)
    return PydanticCustomError(rule, message, {"value": value})


def _validator(
    rule: LiteralString, message: LiteralString, ok: Callable[[str], bool]
) -> AfterValidator:
    def check(value: str) -> str:
        if not ok(value):
            raise rule_error(rule, message, value)
        return value

    _OWN_RULES.add(rule)

    return AfterValidator(check)


def _matches(pattern: re.Pattern[str]) -> Callable[[str], bool]:
    return lambda value: pattern.fullmatch(value) is not None


Segment = Annotated[
    str,
    _validator(
        NAME_NOT_SEGMENT,
        "'{value}' isn't a valid segment name (lowercase letters, digits, inner '-')",
        _matches(SEGMENT_PATTERN),
    ),
]

UuidV4 = Annotated[
    str, _validator(SCHEMA, "'{value}' isn't a lowercase UUID v4", _matches(UUID_V4_PATTERN))
]

NonEmptyStr = Annotated[str, _validator(SCHEMA, "must not be blank", lambda v: bool(v.strip()))]


def parse[M: Strict](
    model: type[M], data: object, path: str, label: str = ""
) -> tuple[M | None, list[Failure]]:
    """Validate data as model."""
    try:
        return model.model_validate(data), []
    except ValidationError as error:
        return None, [Failure(path, _rule(e), _message(label, e)) for e in error.errors()]


def _rule(error: ErrorDetails) -> str:
    return error["type"] if error["type"] in _OWN_RULES else SCHEMA


def _message(label: str, error: ErrorDetails) -> str:
    where = ".".join(str(part) for part in error["loc"])
    if error["type"] == "extra_forbidden":
        text = f"unknown key '{where}'"
    elif error["type"] == "model_type":
        text = "must be a table"
    else:
        text = f"{where}: {error['msg']}" if where else error["msg"]
    return f"{label}: {text}" if label else text
