.PHONY: lint typecheck test verify-container

lint:
	uv run ruff check .
	uv run ruff format --check .

typecheck:
	uv run mypy src tests

test:
	uv run pytest -q

verify-container:
	./scripts/verify-container.sh
