# Arcana Land Deck Database Format

> Maintained By: [Arcana Land](https://github.com/arcanaland)
>
> Version: draft

## Table of Contents

- [1. Introduction](#1-introduction)
  - [1.1 Scope and Design Goals](#11-scope-and-design-goals)
  - [1.2 Document Conventions](#12-document-conventions)
  - [1.3 Terminology](#13-terminology)
  - [1.4 References](#14-references)
- [2. The Repository](#2-the-repository)
  - [2.1 Layout](#21-layout)
  - [2.2 File Format and Encoding](#22-file-format-and-encoding)
  - [2.3 No Artwork](#23-no-artwork)
- [3. Records](#3-records)
  - [3.1 The Record Directory](#31-the-record-directory)
  - [3.2 `deck.toml`](#32-decktoml)
  - [3.3 `[app."land.arcana.decks"]`](#33-applandarcanadecks)
  - [3.4 Surrogate Files](#34-surrogate-files)
  - [3.5 Name Files](#35-name-files)
  - [3.6 The Card List](#36-the-card-list)
  - [3.7 Videos](#37-videos)
- [4. `decks.toml`](#4-deckstoml)
- [5. `merged.toml`](#5-mergedtoml)
- [6. Append-Only Tables](#6-append-only-tables)
- [7. Building (Informative)](#7-building-informative)
- [8. Checking (Informative)](#8-checking-informative)
- [Appendix A: Open Questions](#appendix-a-open-questions)
- [Appendix B: Examples](#appendix-b-examples)

## 1. Introduction

### 1.1 Scope and Design Goals

The *Arcana Land deck database* is a git repository that catalogues published tarot decks. Each record is stored as a [surrogate deck](https://github.com/arcanaland/specifications/blob/main/DECK.md#69-surrogate-decks), which contains the tarot deck's names, facts, product identifiers, rights status and color swatches. A record does not contain artwork.

This document defines the repository's source tree including where each record lives, the auxiliary files that identify and merge records, and the rules a tree MUST satisfy. A record's `deck.toml` is a `DECK.md` manifest.

The format is designed for:

- **Stable identity.** A record's identifier is minted once and its directory does not move.
- **Review by pull request.** Validation rules can be checked from in CI.
- **Packages without conversion.** A record directory is a valid surrogate deck.

### 1.2 Document Conventions

The key words "MUST", "MUST NOT", "REQUIRED", "SHALL", "SHALL NOT", "SHOULD", "SHOULD NOT", "RECOMMENDED", "NOT RECOMMENDED", "MAY" and "OPTIONAL" in this document are to be interpreted as described in BCP 14 ([RFC 2119](https://www.rfc-editor.org/rfc/rfc2119), [RFC 8174](https://www.rfc-editor.org/rfc/rfc8174)) when, and only when, they appear in all capitals.

Sections titled (Informative) contain no requirements, and all Notes and Examples are informative. Everything else is normative. Where an example appears to conflict with a rule, the rule governs.

Each requirement ends with a rule code, such as **DB202**: the code a checker reports when the requirement is broken. The hundreds digit is the section that states the rule: DB1xx for [§2](#2-the-repository), DB2xx for [§3](#3-records), and so on. A code never changes meaning, and a retired code is never reused ([§8](#8-checking-informative)).

This document addresses two actors. **Contributors** add and correct records by pull request. **Checkers** judge a tree, and the change that produced it, against this document. `tuckbox check` is a checker.

### 1.3 Terminology

| Term                | Meaning                                                                                                  |
| ------------------- | -------------------------------------------------------------------------------------------------------- |
| **record**          | One published deck product, stored as a surrogate deck under `records/` ([§3](#3-records)).              |
| **UUID**            | A record's key as a lowercase UUID version 4 in its canonical 8-4-4-4-12 form.                           |
| **deck identifier** | `land.arcana.decks/deck/<UUID>`, the record's `[deck].identifier`.                                       |
| **shard**           | The first two hexadecimal digits of a UUID.                                                              |
| **card list**       | The cards in a deck, in order, each with its number and name ([§3.6](#36-the-card-list)).                |
| **live record**     | A record whose directory exists under `records/`.                                                        |
| **merged record**   | A record named as a `from` in `merged.toml` ([§5](#5-mergedtoml)). Its directory no longer exists.       |
| **base**            | The commit a change is compared with to enforce [§6](#6-append-only-tables), normally the tip of `main`. |

### 1.4 References

| Reference                    | Title                                                                                                  | Where used                                                       |
| ---------------------------- | ------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------- |
| **BCP 14**                   | [RFC 2119](https://www.rfc-editor.org/rfc/rfc2119), [RFC 8174](https://www.rfc-editor.org/rfc/rfc8174) | [§1.2](#12-document-conventions)                                 |
| **TOML 1.0.0**               | [toml.io/en/v1.0.0](https://toml.io/en/v1.0.0)                                                         | [§2.2](#22-file-format-and-encoding)                             |
| **RFC 9562**                 | [Universally Unique IDentifiers (UUIDs)](https://www.rfc-editor.org/rfc/rfc9562)                       | [§1.3](#13-terminology), [§3.1](#31-the-record-directory)        |
| **Tarot Deck Specification** | [DECK.md](https://github.com/arcanaland/specifications/blob/main/DECK.md) 2.0                          | [§2.3](#23-no-artwork), [§3](#3-records), [§4](#4-deckstoml)     |
| **RightsStatements.org**     | [rightsstatements.org](https://rightsstatements.org/), as `DECK.md` §8.4 uses it                       | [§3.2](#32-decktoml)                                             |

## 2. The Repository

### 2.1 Layout

```text
tuckbox/
├── records/
│   └── ca/
│       └── cab18a41-fdb6-49d3-9481-a3a643a80d01/   # one record (§3)
│           ├── deck.toml                          # REQUIRED
│           ├── names/en.toml                      # OPTIONAL: DECK.md card names
│           └── surrogate/**/*.toml                # OPTIONAL: DECK.md surrogate files
├── decks.toml                                     # URL names → UUIDs (§4)
└── merged.toml                                    # UUID → UUID (§5)
```

`records/`, `decks.toml` and `merged.toml` are the database. Everything else in the repository (the tools, CI, licences) is outside this document.

`decks.toml` and `merged.toml` MUST both exist at the root **DB101**.

The tree carries no format version. The checker ships in the same repository as the data, so the two change together; consumers outside the repository read the export, which is versioned on its own.

### 2.2 File Format and Encoding

Every file in the `records/`, and `decks.toml` and `merged.toml`, MUST be valid TOML 1.0.0 encoded as UTF-8 **DB102**.

The tables this document defines are closed: a checker MUST refuse a key they don't define **DB103**. `[deck]` and the rest of `deck.toml` are `DECK.md`'s, and this document constrains only the keys it names.

Values have the TOML type given for them. A checker MUST NOT coerce between types **DB103**.

### 2.3 No Artwork

The database does not contain any artwork:

- A file MUST NOT have the extension `.png`, `.jpg`, `.jpeg`, `.webp`, `.gif`, `.avif`, `.svg` or `.ansi`, matched without regard to case **DB104**.
- A path MUST NOT pass through a directory named for a `DECK.md` image root other than `surrogate/`: `scalable`, `h<digits>` or `ansi<digits>` **DB105**.

## 3. Records

### 3.1 The Record Directory

A record lives at `records/<shard>/<UUID>/`, where `<UUID>` is a lowercase UUID version 4 and `<shard>` is its first two characters **DB202**.

The directory is the record's identity. It MUST NOT be renamed or moved. A retitle adds a URL name ([§4](#4-deckstoml)) and a merge deletes the directory and adds a line to `merged.toml` ([§5](#5-mergedtoml)).

Every file in the `records/` directory MUST be inside a record directory **DB201**, and MUST be one of **DB203**:

| Path in the record      | What it is                                                   |
| ----------------------- | ------------------------------------------------------------ |
| `deck.toml`             | The manifest ([§3.2](#32-decktoml))                          |
| `names/<file>.toml`     | A card name file ([§3.5](#35-name-files))                    |
| `surrogate/<path>.toml` | A surrogate file ([§3.4](#34-surrogate-files)), at any depth |

Every record directory MUST contain `deck.toml` **DB204**.

### 3.2 `deck.toml`

`deck.toml` is a `DECK.md` manifest for a surrogate deck. On top of `DECK.md`'s rules, which [§7](#7-building-informative) applies to the built package:

- `[deck].identifier` MUST be the deck identifier formed from the directory's UUID, `land.arcana.decks/deck/<UUID>` **DB205**.
- `[deck].version` MUST NOT be present. The build stamps it ([§7](#7-building-informative)) **DB206**.
- `[deck].rights_status` MUST be present. It states the rights in the artwork, which `license` doesn't cover (`DECK.md` §6.9, §8.4) **DB207**.
- `[deck].rights_status` MUST NOT be RightsStatements.org's *Copyright Not Evaluated*, `http://rightsstatements.org/vocab/CNE/1.0/` or the same with `https`. A new record starts with it as a placeholder, and the contributor replaces it with what they found **DB212**.
- `[deck].related` SHOULD have a `pattern` relation (`DECK.md` §4.1.2.1) **DB220**. A deck that follows no named pattern has none.
- `[deck].published_date` SHOULD be present (`DECK.md` §4.1.6) **DB221**. A year is enough.

Other `[app]` tables MAY be present and are not validated.

> [[NOTE]]
> `license` covers what the record itself contains, normally the palettes as `CC0-1.0`. `rights_status` covers the deck's artwork, which the database does not store.

### 3.3 `[app."land.arcana.decks"]`

This table holds the facts the database needs that `DECK.md` has no field for yet. It lives in the `[app]` table so that it travels inside the built package. Every record MUST have it, and it is closed **DB103**.

| Key                 | Type            | Meaning                                                        |
| ------------------- | --------------- | -------------------------------------------------------------- |
| `swatch_source`     | string          | Where the record's palettes came from. One of the values below |
| `swatch_source_url` | string          | The page a `rights-holder-published` palette came from         |
| `card_list_source`  | string          | What the [card list](#36-the-card-list) was checked against    |
| `videos`            | array of tables | [Videos](#37-videos) of the deck                               |

| `swatch_source`           | Meaning                                                                                  |
| ------------------------- | ---------------------------------------------------------------------------------------- |
| `packager-owned-copy`     | Extracted from a copy the record's packager owns                                         |
| `rights-holder-published` | Extracted from images the rights holder published, at `swatch_source_url`                |
| `open-package`            | Extracted from the images of the package the record's `surrogate_for` names              |
| `none`                    | The record has no palettes                                                               |

| `card_list_source`    | The card list was checked against                       |
| --------------------- | ------------------------------------------------------- |
| `flip-through`        | A [flip-through](#37-videos) of the deck                |
| `packager-owned-copy` | A copy the record's packager owns                       |
| `open-package`        | The package the record's `surrogate_for` names          |

The rules:

- If any surrogate file in the record has a non-empty `palette`, `swatch_source` MUST be present and MUST NOT be `none` **DB208**.
- `rights-holder-published` MUST have a `swatch_source_url` starting `https://` **DB209**.
- `swatch_source_url` MUST NOT be present with any other `swatch_source` **DB210**.
- `open-package`, in either key, MUST have a `surrogate_for` relation in `[deck].related` **DB211**.
- `card_list_source` MUST be present **DB214**.
- `flip-through` MUST have a video with a `kind` of `flip-through` in `videos` **DB213**.

`card_list_source` is a claim that a person made the check. Records in older releases don't have it, and for those an application MUST NOT infer a value from `swatch_source` or the links.

> [[NOTE]]
> These keys should move into `[deck]` once in a later `DECK.md` version.

### 3.4 Surrogate Files

A surrogate file is defined by the deck specification as a TOML file in the `surrogate/` directory.

A record MAY have no surrogate files. A surrogate file MAY be empty (`DECK.md` §6.8).

### 3.5 Name Files

`names/<file>.toml` is a `DECK.md` §7.2 name file: the deck's card names in one language. Its content is `DECK.md`'s and is judged only as TOML here.

### 3.6 The Card List

A deck's card list is the canonical 78 cards, less any in `[excluded_cards]`, plus any extra cards and variants. Card backs, booklets and inserts such as blank cards or advertisements are not part of it.

A record's card list MUST be complete. A canonical card that the record neither excludes nor renames is included in the deck with its standard name.

A record MAY link to a page, such as a gallery, that shows or lists the whole card list. `x_card_list` extends the `rel` registry in `DECK.md` §4.1.1:

| `rel`         | The target is                                                       |
| ------------- | ------------------------------------------------------------------- |
| `x_card_list` | A page that shows or lists the whole card list, and isn't a video   |

- A record SHOULD have at most one.
- The link's `title` SHOULD be a user-written label.

### 3.7 Videos

A record MAY list videos of its deck, each as an entry in `[[app."land.arcana.decks".videos]]`:

```toml
[[app."land.arcana.decks".videos]]
url = "https://www.youtube.com/watch?v=uXoKUzngUls"
posted_by = "publisher"
kind = "flip-through"
```

Each entry has exactly these keys **DB103**:

| Key         | Type   | Meaning                                       |
| ----------- | ------ | --------------------------------------------- |
| `url`       | string | The video's page                              |
| `posted_by` | string | Who posted the video. One of the values below |
| `kind`      | string | What the video is. One of the values below    |

| `posted_by` | The video was posted by                                                                            |
| ----------- | -------------------------------------------------------------------------------------------------- |
| `publisher` | The deck's publisher, in any edition, or another rights holder who isn't the artist                |
| `artist`    | The deck's artist or creator, including one who publishes the deck themselves                      |
| `creator`   | Anyone else                                                                                        |

| `kind`         | The video                                                          |
| -------------- | ------------------------------------------------------------------ |
| `flip-through` | Shows every card in the deck                                       |
| `trailer`      | Was made to present the deck, such as a stylized or campaign video |
| `partial`      | Is anything else                                                   |

The rules:

- `url` MUST start with `https://` **DB217**.
- A record MUST NOT list the same `url` twice **DB218**.
- A video SHOULD show the edition that the record describes.
- The entries are in order of preference. Every `flip-through` SHOULD come before the other kinds.
- For a `card_list_source` of `flip-through`, the source is the first `flip-through`.
- An application MAY embed a video with its host's own player. It SHOULD NOT present a `creator` video as the publisher's or artist's own.

`posted_by` and `kind` are claims that a person checked who posted the video and, unless it's `partial`, watched all of it.

## 4. `decks.toml`

`decks.toml` maps URL names to records. Its top level has two keys and no others **DB103**:

| Key        | Type             | Meaning                                                         |
| ---------- | ---------------- | --------------------------------------------------------------- |
| `reserved` | array of strings | Names that are reserved such `id` and web asset paths           |
| `deck`     | array of tables  | One `[[deck]]` entry per URL name, in the order they were added |

Each `[[deck]]` entry has exactly these keys **DB103**:

| Key     | Type   | Meaning                                           |
| ------- | ------ | ------------------------------------------------- |
| `name`  | string | The URL name: a `DECK.md` §3.5 segment **DB301**  |
| `id`    | string | The UUID of the record it names **DB103**         |
| `added` | date   | The day the entry was added, as a TOML local date |

The rules:

- A `name` MUST NOT be in `reserved` **DB302**.
- A `name` MUST NOT be given to two different `id`s. Once given, it is never reassigned, even after its record is merged **DB303**.
- Every `id` MUST be a live record or a merged record **DB304**.
- Every live record MUST be the `id` of at least one entry **DB305**.
- Every `reserved` name MUST be a `DECK.md` §3.5 segment, since only a segment can be a URL name **DB306**.

`reserved` contains `id`, which is the permalink, and the pages a person visits, such as `about` and `major`.

A record MAY have several entries. Its **current name** is the last entry with its `id`, and every earlier name redirects to it. A merged record's names stay, and resolve through `merged.toml`.

`decks.toml` is append-only ([§6](#6-append-only-tables)).

## 5. `merged.toml`

`merged.toml` records that one record was a duplicate of another. Its top level has one key, `merge`, an array of tables **DB103**. Each `[[merge]]` entry has exactly these keys **DB103**:

| Key      | Type   | Meaning                                |
| -------- | ------ | -------------------------------------- |
| `from`   | string | The UUID of the record merged away     |
| `into`   | string | The UUID of the record it merged into  |
| `date`   | date   | The day of the merge                   |
| `reason` | string | Why, in a few words. MUST NOT be blank |

The rules:

- `from` and `into` MUST differ **DB401**.
- A UUID MUST NOT be a `from` more than once **DB402**.
- A `from` MUST NOT have a directory under `records/`. The merge deletes it in the same change **DB403**.
- Following `into` from any `from`, through further merges, MUST NOT loop **DB404** and MUST reach a live record **DB405**.
- A `from` MUST be the `id` of a `[[deck]]` entry **DB406**. Every record was named and names are never removed ([§6](#6-append-only-tables)), so this means the `from` was once a record.

A chain (A into B, then B into C) stays as two entries. The build resolves it in `names.json` ([§7](#7-building-informative)) such that A's successor is C.

`merged.toml` is append-only ([§6](#6-append-only-tables)).

## 6. Append-Only Tables

A change MUST NOT edit, remove or reorder the `[[deck]]` entries of `decks.toml` or the `[[merge]]` entries of `merged.toml` that the base has. New entries go after them **DB501**. A change MUST NOT remove a name from `reserved` **DB502**; it MAY add one. The exceptions are `art`, `look`, `pagefind` and `static`, which were reserved for site files before those moved under `/_/`.

The order of entries is the order they were added. `added` and `date` are informational and need not increase down a table: pull requests merge out of order, so an entry written earlier can land after one written later.

This rule reads git history, not the tree. It passes when there is no base, or the base has no such file or one that isn't valid TOML: a broken base isn't the change's to fix.

> [[NOTE]]
> Two open pull requests that each add a name conflict at the end of `decks.toml`. The conflict is always two appended blocks, and the second rebases.

## 7. Building (Informative)

`tuckbox build` copies each live record to `build/records/<shard>/<UUID>/`. It writes `[deck].version` with the number of commits on `main` as an integer and validates the resulting deck. Nothing else about the record changes, so a built record is a deck directory. With `--pack`, each record is also written as a `.tarotdeck` package for use in other apps.

A record whose source passes [§2](#2-the-repository)–[§6](#6-append-only-tables) can still fail the build, because `DECK.md`'s own rules for `[deck]`, surrogate files and name files are applied only to the built record.

A build of every record also writes a `build/names.json` file which resolves merges:

| Key          | Value                                                            |
| ------------ | ---------------------------------------------------------------- |
| `format`     | A fixed value of `land.arcana.decks/names/1`.                    |
| `decks`      | The live records for decks as UUID to name mappings              |
| `names`      | Every live name in `decks.toml`                                  |
| `merged`     | Every merged record's mapping to its live record                 |
| `tombstones` | Withdrawn records as UUID to date mappings. Always empty for now |
| `reserved`   | The reserved names                                               |

This file is useful for not needing to evaluate chains of merged records:

- For a name, `uid = names[name]`. If `decks[uid]` is a different name, redirect to that one.
- For a UUID, `uid = merged[uuid]` if it's there, otherwise the UUID itself. Its page is `decks[uid]`.
- In both cases, a `uid` in `tombstones` is a record that was withdrawn, and it isn't in `decks`.

A release is a full build of one commit on `main`, without packages, published as `tuckbox-<tag>.tar.gz` with its SHA-256 checksum. The tag is the date, such as `2027-01-31`, and a second release on the same day is `2027-01-31.2`. A tag never moves.

## 8. Checking (Informative)

`tuckbox check` judges the tree against [§2](#2-the-repository)–[§6](#6-append-only-tables) and reports one line per failure: the path, the rule code and a message. It reads no pixels.

A broken SHOULD is a warning. It's reported the same way, marked `warning:`, and doesn't fail the check.

| Code    | Failure                                            | Section                              |
| ------- | -------------------------------------------------- | ------------------------------------ |
| `DB101` | A table file is missing                            | [§2.1](#21-layout)                   |
| `DB102` | A file isn't valid TOML or UTF-8                   | [§2.2](#22-file-format-and-encoding) |
| `DB103` | An unknown key, a wrong type or a malformed value  | [§2.2](#22-file-format-and-encoding) |
| `DB104` | An image file                                      | [§2.3](#23-no-artwork)               |
| `DB105` | A file inside an image root                        | [§2.3](#23-no-artwork)               |
| `DB201` | A file under `records/` outside a record directory | [§3.1](#31-the-record-directory)     |
| `DB202` | A record directory isn't `records/<shard>/<UUID>/` | [§3.1](#31-the-record-directory)     |
| `DB203` | A file a record can't hold                         | [§3.1](#31-the-record-directory)     |
| `DB204` | A record without `deck.toml`                       | [§3.1](#31-the-record-directory)     |
| `DB205` | `identifier` doesn't match the directory           | [§3.2](#32-decktoml)                 |
| `DB206` | `version` in the source                            | [§3.2](#32-decktoml)                 |
| `DB207` | No `rights_status`                                 | [§3.2](#32-decktoml)                 |
| `DB208` | A palette with no `swatch_source`                  | [§3.3](#33-applandarcanadecks)       |
| `DB209` | `rights-holder-published` without an https URL     | [§3.3](#33-applandarcanadecks)       |
| `DB210` | `swatch_source_url` with another source            | [§3.3](#33-applandarcanadecks)       |
| `DB211` | `open-package` without `surrogate_for`             | [§3.3](#33-applandarcanadecks)       |
| `DB212` | `rights_status` is *Copyright Not Evaluated*       | [§3.2](#32-decktoml)                 |
| `DB213` | `flip-through` without its video                   | [§3.3](#33-applandarcanadecks)       |
| `DB214` | No `card_list_source`                              | [§3.3](#33-applandarcanadecks)       |
| `DB217` | A video without an https URL                       | [§3.7](#37-videos)                   |
| `DB218` | A video listed twice                               | [§3.7](#37-videos)                   |
| `DB220` | No `pattern` relation (warning)                    | [§3.2](#32-decktoml)                 |
| `DB221` | No `published_date` (warning)                      | [§3.2](#32-decktoml)                 |
| `DB301` | A URL name isn't a segment                         | [§4](#4-deckstoml)                   |
| `DB302` | A reserved URL name                                | [§4](#4-deckstoml)                   |
| `DB303` | A URL name given to two records                    | [§4](#4-deckstoml)                   |
| `DB304` | A URL name for an unknown record                   | [§4](#4-deckstoml)                   |
| `DB305` | A live record with no URL name                     | [§4](#4-deckstoml)                   |
| `DB306` | A reserved name isn't a segment                    | [§4](#4-deckstoml)                   |
| `DB401` | A record merged into itself                        | [§5](#5-mergedtoml)                  |
| `DB402` | A record merged twice                              | [§5](#5-mergedtoml)                  |
| `DB403` | A merged record's directory still exists           | [§5](#5-mergedtoml)                  |
| `DB404` | A merge chain loops                                | [§5](#5-mergedtoml)                  |
| `DB405` | A merge chain doesn't end at a live record         | [§5](#5-mergedtoml)                  |
| `DB406` | A merged `from` was never a record                 | [§5](#5-mergedtoml)                  |
| `DB501` | A table entry edited, removed or reordered         | [§6](#6-append-only-tables)          |
| `DB502` | A reserved name removed                            | [§6](#6-append-only-tables)          |

A file whose shape is wrong is reported once and left out of the rules that judge its content, so a contributor fixes the shape first and the rules then run on it.

## Appendix A: Open Questions

| Question                                                                                                                                                            | Where it's decided        |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------- |
| A top-level `[surrogates]` table in `DECK.md` 2.1 that records the swatch source, which would retire the two `swatch_source` keys of [§3.3](#33-applandarcanadecks) | specifications            |
| How a merged record's Catalog entry names its successor                                                                                                             | specifications, reliquary |

## Appendix B: Examples

UUIDs in these examples are invented.

### Personal Scan

A record with a product identifier and palettes from an owned copy, at `records/11/11111111-1111-4111-8111-111111111111/deck.toml`:

```toml
[deck]
schema_version = "2.0"
name = "The Example Tarot"
identifier = "land.arcana.decks/deck/11111111-1111-4111-8111-111111111111"
license = "CC0-1.0"
rights_status = "https://rightsstatements.org/vocab/InC/1.0/"
redistribution = "none"
derivation = "surrogate"

[deck.product_ids]
isbn = "9780000000002"

[app."land.arcana.decks"]
swatch_source = "packager-owned-copy"
```

One of its surrogate files, `surrogate/major_arcana/00.toml`:

```toml
palette = ["#e8d5a3", "#2b4a6f"]
palette_weights = [0.6, 0.4]
```

### Open Package

A record for an open deck that Arcana Land already packages, with palettes taken from that package:

```toml
[deck]
schema_version = "2.0"
name = "Aquatic Tarot"
identifier = "land.arcana.decks/deck/a66a83f2-cf27-4308-ba57-8c13890e4885"
related = [{ rel = "surrogate_for", target = "land.arcana/deck/aquatic-tarot" }]
license = "CC0-1.0"
rights_status = "https://creativecommons.org/licenses/by-nc-sa/3.0/"

[app."land.arcana.decks"]
swatch_source = "open-package"
```

### Merged Recrods

This is the root `decks.toml` with the second record as a duplicate of the first:

```toml
[[deck]]
name = "example-tarot"
id = "11111111-1111-4111-8111-111111111111"
added = 2026-12-01

[[deck]]
name = "the-example-tarot"
id = "22222222-2222-4222-8222-222222222222"
added = 2026-12-12
```

And `merged.toml`:

```toml
[[merge]]
from = "22222222-2222-4222-8222-222222222222"
into = "11111111-1111-4111-8111-111111111111"
date = 2026-12-12
reason = "same GTIN, duplicate submission"
```

Both `example-tarot` and `the-example-tarot` now point to the first record.
