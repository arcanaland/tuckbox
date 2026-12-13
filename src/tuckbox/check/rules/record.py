"""Rules about one record: tuckbox's policy on top of DECK.md's surrogate deck (§6.9).

Each rule reads a well-formed `Record`. A rule that needs `[app."land.arcana.decks"]` waits
while that table is ill-shaped, because building the snapshot has already said so.
"""

from collections.abc import Iterator

from tuckbox.check.failure import (
    IDENTIFIER_MISMATCH,
    NO_RIGHTS_STATUS,
    OPEN_PACKAGE_UNNAMED,
    PALETTE_WITHOUT_SOURCE,
    PUBLISHED_WITHOUT_URL,
    URL_WITHOUT_PUBLISHED,
    VERSION_IN_SOURCE,
    Failure,
)
from tuckbox.check.model import Record
from tuckbox.records import REALM, deck_identifier

APP = f'[app."{REALM}"]'


def identifier_is_directory(r: Record) -> Iterator[Failure]:
    expected = deck_identifier(r.uid)
    if r.deck.identifier != expected:
        message = f"identifier is {r.deck.identifier!r}, expected '{expected}' (the directory)"
        yield r.fail(IDENTIFIER_MISMATCH, message)


def no_version(r: Record) -> Iterator[Failure]:
    if "version" in r.deck.model_fields_set:
        message = "[deck].version is stamped by `just build` and must not be in the source"
        yield r.fail(VERSION_IN_SOURCE, message)


def has_rights_status(r: Record) -> Iterator[Failure]:
    if r.deck.rights_status is None:
        message = "a record states [deck].rights_status for the artwork (DECK.md §6.9, §8.4)"
        yield r.fail(NO_RIGHTS_STATUS, message)


def palette_has_source(r: Record) -> Iterator[Failure]:
    if r.app is None or not any(s.has_palette for s in r.surrogates):
        return
    if r.app.swatch_source in (None, "none"):
        message = (
            f"a surrogate file has a palette, so {APP}.swatch_source "
            "must say where it came from"
        )
        yield r.fail(PALETTE_WITHOUT_SOURCE, message)


def published_source_has_url(r: Record) -> Iterator[Failure]:
    if r.app is None or r.app.swatch_source != "rights-holder-published":
        return
    if not (r.app.swatch_source_url or "").startswith("https://"):
        message = "swatch_source = 'rights-holder-published' needs an https swatch_source_url"
        yield r.fail(PUBLISHED_WITHOUT_URL, message)


def url_only_for_published_source(r: Record) -> Iterator[Failure]:
    if r.app is None or r.app.swatch_source == "rights-holder-published":
        return
    if r.app.swatch_source_url is not None:
        message = "swatch_source_url only goes with swatch_source = 'rights-holder-published'"
        yield r.fail(URL_WITHOUT_PUBLISHED, message)


def open_package_is_named(r: Record) -> Iterator[Failure]:
    if r.app is not None and r.app.swatch_source == "open-package" and not r.deck.surrogate_for:
        message = (
            "swatch_source = 'open-package' needs a surrogate_for relation naming the package"
        )
        yield r.fail(OPEN_PACKAGE_UNNAMED, message)


RULES = (
    identifier_is_directory,
    no_version,
    has_rights_status,
    palette_has_source,
    published_source_has_url,
    url_only_for_published_source,
    open_package_is_named,
)
