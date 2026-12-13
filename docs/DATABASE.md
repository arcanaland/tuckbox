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
- [4. `decks.toml`](#4-deckstoml)
- [5. `merged.toml`](#5-mergedtoml)
- [6. Append-Only Tables](#6-append-only-tables)
- [7. Building (Informative)](#7-building-informative)
- [8. Checking (Informative)](#8-checking-informative)
- [Appendix A: Open Questions](#appendix-a-open-questions)
- [Appendix B: Examples](#appendix-b-examples)

## 1. Introduction

### 1.1 Scope and Design Goals

The *Arcana Land deck database* is a git repository that catalogues published tarot decks. Each deck product gets one *record*: a [surrogate deck](https://github.com/arcanaland/specifications/blob/main/DECK.md#69-surrogate-decks) holding the deck's names, facts, product identifiers and rights status, and optionally its swatches. A record does not contain artwork.

This document defines the repository's source tree including where each record lives, the two tables that name and merge records, and the rules a tree MUST satisfy. A record's `deck.toml` is a `DECK.md`.

The format is designed for:

- **Stable identity.** A record's identifier is minted once and its directory does not move.
- **Review by pull request.** Validation rules can be checked from in CI.
- **Packages without conversion.** A record directory is a valid surrogate deck.

### 1.2 Document Conventions

The key words "MUST", "MUST NOT", "REQUIRED", "SHALL", "SHALL NOT", "SHOULD", "SHOULD NOT", "RECOMMENDED", "NOT RECOMMENDED", "MAY" and "OPTIONAL" in this document are to be interpreted as described in BCP 14 ([RFC 2119](https://www.rfc-editor.org/rfc/rfc2119), [RFC 8174](https://www.rfc-editor.org/rfc/rfc8174)) when, and only when, they appear in all capitals.

Sections titled (Informative) contain no requirements, and all Notes and Examples are informative. Everything else is normative. Where an example appears to conflict with a rule, the rule governs.

Each requirement ends with a rule id in brackets, such as **[layout]**. It is the id a checker reports when the requirement is broken ([§8](#8-checking-informative)).

This document addresses two actors. **Contributors** add and correct records by pull request. **Checkers** judge a tree, and the change that produced it, against this document. `tuckbox check` is a checker.

### 1.3 Terminology

| Term                | Meaning                                                                                                                          |
| ------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| **record**          | One published deck product, stored as a surrogate deck under `records/` ([§3](#3-records)).                                      |
| **UUID**            | A record's key as a lowercase UUID version 4 in its canonical 8-4-4-4-12 form.                                                     |
| **deck identifier** | `land.arcana.decks/deck/<UUID>`, the record's `[deck].identifier`..                 |
| **shard**           | The first two hexadecimal digits of a UUID.                                                                                      |
| **live record**     | A record whose directory exists under `records/`.                                                                                |
| **merged record**   | A record named as a `from` in `merged.toml` ([§5](#5-mergedtoml)). Its directory no longer exists.                               |
| **base**            | The commit a change is compared with to enforce [§6](#6-append-only-tables), normally the tip of `main`.                         |

### 1.4 References

| Reference                    | Title                                                                                                  | Where used                                                       |
| ---------------------------- | ------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------- |
| **BCP 14**                   | [RFC 2119](https://www.rfc-editor.org/rfc/rfc2119), [RFC 8174](https://www.rfc-editor.org/rfc/rfc8174) | [§1.2](#12-document-conventions)                                 |
| **TOML 1.0.0**               | [toml.io/en/v1.0.0](https://toml.io/en/v1.0.0)                                                         | [§2.2](#22-file-format-and-encoding)                             |
| **RFC 9562**                 | [Universally Unique IDentifiers (UUIDs)](https://www.rfc-editor.org/rfc/rfc9562)                       | [§1.3](#13-terminology), [§3.1](#31-the-record-directory)        |
| **Tarot Deck Specification** | [DECK.md](https://github.com/arcanaland/specifications/blob/main/DECK.md) 2.0                          | [§2.4](#23-no-artwork), [§3](#3-records), [§4](#4-deckstoml)     |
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

`decks.toml` and `merged.toml` MUST both exist at the root **[missing]**.

### 2.2 File Format and Encoding

Every file in the `records/`, and `decks.toml` and `merged.toml`, MUST be valid TOML 1.0.0 encoded as UTF-8 **[toml]**.

The tables this document defines are closed: a checker MUST refuse a key they don't define **[schema]**. `[deck]` and the rest of `deck.toml` are `DECK.md`'s, and this document constrains only the keys it names.

Values have the TOML type given for them. A checker MUST NOT coerce between types.

### 2.3 No Artwork

The database does not contain any artwork:

- A file MUST NOT have the extension `.png`, `.jpg`, `.jpeg`, `.webp`, `.gif`, `.avif`, `.svg` or `.ansi`, matched without regard to case **[image]**.
- A path MUST NOT pass through a directory named for a `DECK.md` image root other than `surrogate/`: `scalable`, `h<digits>` or `ansi<digits>` **[image]**.

## 3. Records

### 3.1 The Record Directory

A record lives at `records/<shard>/<UUID>/`, where `<UUID>` is a lowercase UUID version 4 and `<shard>` is its first two characters **[layout]**.

The directory is the record's identity. It MUST NOT be renamed or moved. A retitle adds a URL name ([§4](#4-deckstoml)) and a merge deletes the directory and adds a line to `merged.toml` ([§5](#5-mergedtoml)).

Every file in the `records/` directory MUST be inside a well-placed record directory, and MUST be one of **[layout]**:

| Path in the record      | What it is                                                   |
| ----------------------- | ------------------------------------------------------------ |
| `deck.toml`             | The manifest ([§3.2](#32-decktoml))                          |
| `names/<file>.toml`     | A card name file ([§3.5](#35-name-files))                    |
| `surrogate/<path>.toml` | A surrogate file ([§3.4](#34-surrogate-files)), at any depth |

Every record directory MUST contain `deck.toml` **[layout]**.

### 3.2 `deck.toml`

`deck.toml` is a `DECK.md` manifest for a surrogate deck. On top of `DECK.md`'s rules, which [§7](#7-building-informative) applies to the built package:

- `[deck].identifier` MUST be the deck identifier formed from the directory's UUID, `land.arcana.decks/deck/<UUID>` **[identifier]**.
- `[deck].version` MUST NOT be present. The build stamps it ([§7](#7-building-informative)) **[version]**.
- `[deck].rights_status` MUST be present. It states the rights in the artwork, which `license` doesn't cover (`DECK.md` §6.9, §8.4) **[rights-status]**.
- The record MUST correspond to something: at least one of a non-empty `[deck.product_ids]` (`DECK.md` §4.1.4), `product_ids_none = true` ([§3.3](#33-applandarcanadecks)), or a `[deck].related` entry with `rel = "surrogate_for"` (`DECK.md` §4.1.2.2) **[correspondence]**.

Other `[app]` tables MAY be present and are not validated.

> [[NOTE]]
> `license` covers what the record itself contains, normally the palettes as `CC0-1.0`. `rights_status` covers the deck's artwork, which the database does not store.

### 3.3 `[app."land.arcana.decks"]`

This table holds the facts the database needs that `DECK.md` has no field for yet. It lives in the `[app]` table so that it travels inside the built package. It is OPTIONAL, and closed **[app]**.

| Key                 | Type    | Meaning                                                                                        |
| ------------------- | ------- | ---------------------------------------------------------------------------------------------- |
| `swatch_source`     | string  | Where the record's palettes came from. One of the values below **[swatch-source]**             |
| `swatch_source_url` | string  | The page a `rights-holder-published` palette came from **[swatch-source]**                     |
| `product_ids_none`  | boolean | `true` when the product carries no identifier at all. `false` is not allowed **[product-ids]** |

| `swatch_source`           | Meaning                                                                                  |
| ------------------------- | ---------------------------------------------------------------------------------------- |
| `packager-owned-copy`     | Extracted from a copy the record's packager owns                                         |
| `rights-holder-published` | Extracted from images the rights holder published, at `swatch_source_url`                |
| `open-package`            | Extracted from the images of the package the record's `surrogate_for` names              |
| `none`                    | The record has no palettes                                                               |

The rules **[swatch-source]**:

- If any surrogate file in the record has a non-empty `palette`, `swatch_source` MUST be present and MUST NOT be `none`.
- `rights-holder-published` MUST have a `swatch_source_url` starting `https://`.
- `swatch_source_url` MUST NOT be present with any other `swatch_source`.
- `open-package` MUST have a `surrogate_for` relation in `[deck].related`.

And **[product-ids]**: `product_ids_none = true` MUST NOT appear alongside a non-empty `[deck.product_ids]`.

> [[NOTE]]
> These keys should move into `[deck]` once in a later `DECK.md` version.

### 3.4 Surrogate Files

A surrogate file is defined by the deck specification as a TOML file in the `surrogate/` directory.

A record MAY have no surrogate files. A surrogate file MAY be empty (`DECK.md` §6.8).

### 3.5 Name Files

`names/<file>.toml` is a `DECK.md` §7.2 name file: the deck's card names in one language. Its content is `DECK.md`'s and is judged only as TOML here.

## 4. `decks.toml`

`decks.toml` maps URL names to records. Its top level has two keys and no others **[schema]**:

| Key        | Type             | Meaning                                                         |
| ---------- | ---------------- | --------------------------------------------------------------- |
| `reserved` | array of strings | Names no record may take, because the site uses them            |
| `deck`     | array of tables  | One `[[deck]]` entry per URL name, in the order they were added |

Each `[[deck]]` entry has exactly these keys **[schema]**:

| Key     | Type     | Meaning                                                    |
| ------- | -------- | ---------------------------------------------------------- |
| `name`  | string   | The URL name: a `DECK.md` §3.5 segment **[name]**          |
| `id`    | string   | The UUID of the record it names **[schema]**               |
| `added` | date     | The day the entry was added, as a TOML local date          |

The rules **[name]**:

- A `name` MUST NOT be in `reserved`.
- A `name` MUST NOT be given to two different `id`s. Once given, it is never reassigned, even after its record is merged.
- Every `id` MUST be a live record or a merged record.
- Every live record MUST be the `id` of at least one entry.

A record MAY have several entries. Its **current name** is the last entry with its `id`, and every earlier name redirects to it. A merged record's names stay, and resolve through `merged.toml`.

`decks.toml` is append-only ([§6](#6-append-only-tables)).

## 5. `merged.toml`

`merged.toml` records that one record was a duplicate of another. Its top level has one key, `merge`, an array of tables **[schema]**. Each `[[merge]]` entry has exactly these keys **[schema]**:

| Key      | Type   | Meaning                                |
| -------- | ------ | -------------------------------------- |
| `from`   | string | The UUID of the record merged away     |
| `into`   | string | The UUID of the record it merged into  |
| `date`   | date   | The day of the merge                   |
| `reason` | string | Why, in a few words. MUST NOT be blank |

The rules **[merge]**:

- `from` and `into` MUST differ.
- A UUID MUST NOT be a `from` more than once.
- A `from` MUST NOT have a directory under `records/`. The merge deletes it in the same change.
- Following `into` from any `from`, through further merges, MUST reach a live record and MUST NOT loop.

A chain (A into B, then B into C) stays as two entries. Consumers resolve it: A's successor is C.

`merged.toml` is append-only ([§6](#6-append-only-tables)).

## 6. Append-Only Tables

A change MUST NOT edit, remove or reorder the `[[deck]]` entries of `decks.toml` or the `[[merge]]` entries of `merged.toml` that the base has. New entries go after them. A change MUST NOT remove a name from `reserved`; it MAY add one **[append-only]**.

This rule reads git history, not the tree. It passes when there is no base, or the base has no such file or one that isn't valid TOML: a broken base isn't the change's to fix.

> [[NOTE]]
> Two open pull requests that each add a name conflict at the end of `decks.toml`. The conflict is always two appended blocks, and the second rebases.

## 7. Building (Informative)

`tuckbox build` turns each live record into a `.tarotdeck` package in `build/`, which is never committed. It stamps `[deck].version` with the number of commits on `main` that touched the record's directory, an integer string such as `"7"`, and validates the result against `DECK.md` §10.4. Nothing else about the record changes, so the source tree is the package tree.

A record whose source passes [§2](#2-the-repository)–[§6](#6-append-only-tables) can still fail the build, because `DECK.md`'s own rules for `[deck]`, surrogate files and name files are applied only to the built package.

## 8. Checking (Informative)

`tuckbox check` judges the tree against [§2](#2-the-repository)–[§6](#6-append-only-tables) and reports one line per failure: the path, the rule id and a message. It reads no pixels.

| Rule id          | Section                                                                       |
| ---------------- | ----------------------------------------------------------------------------- |
| `missing`        | [§2.1](#21-layout)                                                            |
| `toml`           | [§2.2](#22-file-format-and-encoding)                                          |
| `schema`         | [§2.2](#22-file-format-and-encoding), [§4](#4-deckstoml), [§5](#5-mergedtoml) |
| `image`          | [§2.4](#23-no-artwork)                                                        |
| `layout`         | [§3.1](#31-the-record-directory)                                              |
| `identifier`     | [§3.2](#32-decktoml)                                                          |
| `version`        | [§3.2](#32-decktoml)                                                          |
| `rights-status`  | [§3.2](#32-decktoml)                                                          |
| `correspondence` | [§3.2](#32-decktoml)                                                          |
| `app`            | [§3.3](#33-applandarcanadecks)                                                |
| `swatch-source`  | [§3.3](#33-applandarcanadecks)                                                |
| `product-ids`    | [§3.3](#33-applandarcanadecks)                                                |
| `name`           | [§4](#4-deckstoml)                                                            |
| `merge`          | [§5](#5-mergedtoml)                                                           |
| `append-only`    | [§6](#6-append-only-tables)                                                   |

A file whose shape is wrong is reported once and left out of the rules that judge its content, so a contributor fixes the shape first and the rules then run on it.

## Appendix A: Open Questions

| Question                                                                                                                          | Where it's decided                          |
| --------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------- |
| Whether the tree carries a format version (a `format` key in `decks.toml`, say), so a checker can refuse a tree newer than itself | This document                               |
| Whether a `reserved` name must itself be a `DECK.md` §3.5 segment                                                                 | This document ([§4](#4-deckstoml))          |
| Whether a `from` must once have been a record, or appear in `decks.toml`                                                          | This document ([§5](#5-mergedtoml))         |
| Whether `added` and `date` must be non-decreasing down their tables                                                               | This document ([§6](#6-append-only-tables)) |
| The swatch-source field and "no product identifier" in `DECK.md`, which would retire [§3.3](#33-applandarcanadecks)               | specifications                              |
| How a merged record's Catalog entry names its successor                                                                           | specifications, reliquary                   |

## Appendix B: Examples

UUIDs in these examples are invented.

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

`decks.toml`, after a second record turned out to be a duplicate of the first:

```toml
reserved = ["id", "major", "minor", "about", "submit"]

[[deck]]
name = "example-tarot"
id = "11111111-1111-4111-8111-111111111111"
added = 2026-12-12

[[deck]]
name = "the-example-tarot"
id = "22222222-2222-4222-8222-222222222222"
added = 2026-12-12
```

`merged.toml`, with `records/22/22222222-2222-4222-8222-222222222222/` deleted in the same change:

```toml
[[merge]]
from = "22222222-2222-4222-8222-222222222222"
into = "11111111-1111-4111-8111-111111111111"
date = 2026-12-12
reason = "same GTIN, duplicate submission"
```

Both names now reach the first record: `example-tarot` directly, `the-example-tarot` through the merge.
