.PHONY: sync lint format typecheck test check notebooks clean

UV ?= $(shell command -v uv 2>/dev/null || echo $(HOME)/.local/bin/uv)
NB := $(sort $(wildcard notebooks/[0-9]*.ipynb))

sync:
	$(UV) sync --locked

lint:
	$(UV) run --locked ruff check .
	$(UV) run --locked ruff format --check .

format:
	$(UV) run --locked ruff format .
	$(UV) run --locked ruff check --fix .

typecheck:
	$(UV) run --locked mypy

test:
	$(UV) run --locked pytest -m "not network" --cov --cov-report=term-missing:skip-covered

## The gate every contribution (Claude, Codex, Gemini, Grok) must pass.
check: lint typecheck test

## Execute every numbered notebook in place, top to bottom (fails on any error).
notebooks:
	$(UV) run --locked python scripts/run_notebooks.py $(NB)

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache .coverage htmlcov
