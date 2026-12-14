# tuckbox

> MusicBrainz for Tarot

Tuckbox is an open database for tarot decks.

Related projects:

- [Deck Gallery](https://decks.arcana.land): The web page showcasing this database.
- [cardstock](https://github.com/arcanaland/cardstock): Tools to work with this database.

## Usage

How to add a new tarot deck from a [Tarot Canvas](https://docs.arcana.land/tarot-canvas)-compatible deck or .tarotdeck file:

```bash
# Generate a new record for your deck
$ tuckbox new "My Tarot Deck"
$ tuckbox new /path/to/deck --swatches owned
records/65/65526734-9d22-43e4-ad58-b0c858621238/deck.toml
decks.arcana.land/my-tarot-deck -> 65526734-9d22-43e4-ad58-b0c858621238
```

## Notice to Rights Holders

Note that this database contains only metadata and no artwork.

The Arcana Land organization respects the rights of anyone who creates or publishes tarot artwork. We developed a comprehensive framework for copyright and licensing based on [RightsStatements.org](https://rightsstatements.org/page/1.0/?language=en) statements and [SPDX](https://spdx.dev) standards and we go out of our way to ensure that we follow all applicable laws in jurisdictions in which we operate.

However, we understand that not everyone appreciates their work being cataloged in any form. For this reason, if you would like to request that a record be removed from this database, please send an email to [contact@arcana.land](mailto:contact@arcana.land) or create a GitHub issue on this repository.
