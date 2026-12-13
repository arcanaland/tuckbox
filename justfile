alias reuse := lint-reuse

default: check

# Every gate: the records, lint, then tests
check: records lint test

# Check the records and the two tables (stdlib only)
records:
    python3 -I tools/check.py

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
    uv run --frozen rumdl check .
    ./scripts/slop-guard.sh

# Mint a record: just new "Deck Name" [year] [publisher]
new name year="" publisher="":
    python3 -I tools/new.py "{{name}}" "{{year}}" "{{publisher}}"

# Stamp, pack and validate records into build/ (default: all)
build *uuids:
    python3 -I tools/build.py {{uuids}}

# REUSE compliance of every file in the repo
lint-reuse:
    uvx reuse lint
