alias reuse := lint-reuse

default: check

# Every gate: the records, lint, then tests
check: records lint test

# Check the records and the two tables
records:
    uv run --frozen tuckbox check

test:
    uv run --frozen pytest -q

# Rewrite Python, TOML and Markdown in place
fmt:
    uv run --frozen ruff format
    uv run --frozen tombi format
    uv run --frozen rumdl fmt .

lint:
    uv run --frozen ruff check
    uv run --frozen ruff format --check
    uv run --frozen tombi format --check
    uv run --frozen tombi lint --error-on-warnings
    uv run --frozen ty check
    uv run --frozen lint-imports --no-cache
    uv run --frozen rumdl check .
    ./scripts/slop-guard.sh

# Add a new record: just new "Deck Name" [year] [publisher]
new name year="" publisher="":
    uv run --frozen tuckbox new "{{name}}" "{{year}}" "{{publisher}}"

# Stamp, pack and validate records into build/ (default: all)
build *uuids:
    uv run --frozen tuckbox build {{uuids}}

# Replace a record's palettes with libarcana's, extracted from a deck package's images
surrogate package uuid:
    uv run --frozen tuckbox surrogate "{{package}}" {{uuid}}

# Export records to build/export/ for the deck-page workbench
export *uuids:
    uv run --frozen tuckbox export {{uuids}}

# REUSE compliance of every file in the repo
lint-reuse:
    uvx reuse lint
