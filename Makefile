.PHONY: sync lint format typecheck test check notebooks notebooks-ci ideas ideas-check usage site site-serve clean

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
## Notebooks declare needs (local data, network) in metadata; unmet needs are skipped loudly.
notebooks:
	$(UV) run --locked python scripts/run_notebooks.py $(NB)

## CI: execute the notebooks that need neither the network nor local vendor data; write nothing.
notebooks-ci:
	$(UV) run --locked python scripts/run_notebooks.py --offline --check $(NB)

## Rebuild every generated file in research/ideas/ from the committed raw answers and reviews.
ideas:
	$(UV) run --locked python scripts/build_idea_catalog.py
	$(UV) run --locked python scripts/idea_review.py tally
	$(UV) run --locked python scripts/build_final_list.py

## CI: fail if the committed research/ideas/ outputs differ from a fresh rebuild.
ideas-check: ideas
	git diff --exit-code -- research/ideas/

## Token use and 5-hour / weekly limits for Codex, Grok, Gemini and Claude (local files; starts grok
## for ~1s to refresh its weekly reading when older than 30 min).
usage:
	@python3 .claude/skills/ai-fleet/scripts/usage.py

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache .coverage htmlcov

## Website (published by .github/workflows/pages.yml on every push to main)
site:
	$(UV) run --locked python scripts/build_site.py
	NO_MKDOCS_2_WARNING=1 $(UV) run --locked mkdocs build --strict
	python3 scripts/check_math.py site
	python3 scripts/check_translation.py
	python3 scripts/build_site_zh.py
	NO_MKDOCS_2_WARNING=1 $(UV) run --locked mkdocs build --strict -f build/mkdocs.zh.yml
	python3 scripts/check_math.py site/zh

site-serve:
	$(UV) run --locked python scripts/build_site.py
	NO_MKDOCS_2_WARNING=1 $(UV) run --locked mkdocs serve -a 127.0.0.1:8765
