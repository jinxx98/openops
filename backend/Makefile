.PHONY: lint typecheck test run

lint:
	uv run ruff check .
	uv run ruff format --check .

typecheck:
	uv run mypy src tests

test:
	uv run pytest -q

run:
	uv run uvicorn openops.main:app --reload
