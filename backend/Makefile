.PHONY: lint typecheck test test-integration benchmark run db-up db-down

lint:
	uv run ruff check .
	uv run ruff format --check .

typecheck:
	uv run mypy src tests

test:
	uv run pytest -q

test-integration:
	uv run pytest -q -m "integration and not benchmark"

benchmark:
	uv run pytest -q -s -m benchmark

run:
	uv run uvicorn openops.main:app --reload

db-up:
	docker compose -f ../deploy/compose.yaml up -d --wait db

db-down:
	docker compose -f ../deploy/compose.yaml down
