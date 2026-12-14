alias reuse := lint-reuse

default: check

check: records lint test

# Check the records and the two tables
records:
    uv run --frozen tuckbox check

test:
    uv run --frozen pytest -q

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

# Add a new record from a deck you have: its facts, and palettes from its images
new deck swatches="":
    uv run --frozen tuckbox new "{{deck}}" {{ if swatches != "" { "--swatches '" + swatches + "'" } else { "" } }}

# Add a new record for a deck you have no package of, from a skeleton
new-title title:
    uv run --frozen tuckbox new --title "{{title}}"

# Build and package records into build/ (default: all records)
build *uuids:
    uv run --frozen tuckbox build {{uuids}}

# Generate a surrogate deck from an actual deck
surrogate package uuid:
    uv run --frozen tuckbox surrogate "{{package}}" {{uuid}}

# REUSE compliance of every file in the repo
lint-reuse:
    uvx reuse lint
