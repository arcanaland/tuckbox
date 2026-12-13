"""The pydantic layer: a strict base model, shared value types, and errors turned into Failures.

A model names the rule its errors break: `field_rules` by top-level field, `default_rule` for
the rest. A value type that raises its own error (`rule_error`) names the rule itself.
"""

import re
from collections.abc import Callable
from typing import Annotated, ClassVar, LiteralString

from pydantic import AfterValidator, BaseModel, ConfigDict, ValidationError
from pydantic_core import ErrorDetails, PydanticCustomError

from tuckbox.check.failure import Failure
from tuckbox.records import SEGMENT_PATTERN, UUID_V4_PATTERN

_OWN_RULES: set[str] = set()


class Strict(BaseModel):
    """No coercion, no unknown keys. A format that isn't wholly tuckbox's sets extra="allow"."""

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    default_rule: ClassVar[str] = "schema"
    field_rules: ClassVar[dict[str, str]] = {}


def rule_error(
    rule: LiteralString, message: LiteralString, value: object = None
) -> PydanticCustomError:
    """An error whose type is a tuckbox rule. `{value}` in the message is `value`."""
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
        "name",
        "'{value}' isn't a DECK.md §3.5 segment (lowercase letters, digits, inner '-')",
        _matches(SEGMENT_PATTERN),
    ),
]
UuidV4 = Annotated[
    str, _validator("schema", "'{value}' isn't a lowercase UUID v4", _matches(UUID_V4_PATTERN))
]
NonEmptyStr = Annotated[
    str, _validator("schema", "must not be blank", lambda v: bool(v.strip()))
]


def parse[M: Strict](
    model: type[M], data: object, path: str, label: str = ""
) -> tuple[M | None, list[Failure]]:
    """Validate `data` as `model`, or say every way it isn't one."""
    try:
        return model.model_validate(data), []
    except ValidationError as error:
        return None, [
            Failure(path, _rule(model, e), _message(label, e)) for e in error.errors()
        ]


def _rule(model: type[Strict], error: ErrorDetails) -> str:
    if error["type"] in _OWN_RULES:
        return error["type"]
    field = str(error["loc"][0]) if error["loc"] else ""
    return model.field_rules.get(field, model.default_rule)


def _message(label: str, error: ErrorDetails) -> str:
    where = ".".join(str(part) for part in error["loc"])
    if error["type"] == "extra_forbidden":
        text = f"unknown key '{where}'"
    elif error["type"] == "model_type":
        text = "must be a table"
    else:
        text = f"{where}: {error['msg']}" if where else error["msg"]
    return f"{label}: {text}" if label else text
