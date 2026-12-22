.DEFAULT_GOAL := help
.PHONY: help setup install check run health migrate lint format test coverage shell

help:
	@printf '%s\n' 'setup   Install locked dependencies and run quality checks' 'run     Run local development API' 'health  Check CLI service identity' 'migrate Apply existing migrations to configured database' 'check   Run lint, formatting check and tests' 'test    Run tests' 'coverage Run tests with coverage report' 'format  Format Python source' 'shell   Open Python REPL'

setup: install
	$(MAKE) check

install:
	uv sync --locked

check:
	uv run --locked ruff check .
	uv run --locked ruff format --check .
	$(MAKE) coverage

run:
	uv run --locked uvicorn bootstrap.app:app --reload --host 127.0.0.1

health:
	uv run --locked toda health

migrate:
	uv run --locked toda migrate

lint:
	uv run --locked ruff check .

format:
	uv run --locked ruff format .

test:
	uv run --locked --all-extras pytest

coverage:
	uv run --locked --all-extras pytest --cov=apps --cov=bootstrap --cov=config --cov=database --cov=routes --cov-report=term-missing

shell:
	uv run --locked python
