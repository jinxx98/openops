.PHONY: check check-docs check-agent check-backend check-frontend api-types demo demo-down demo-reset demo-check demo-logs

check: check-docs check-agent check-backend check-frontend

# Links, anchors, images and version numbers in README.md, CHANGELOG.md and docs/.
check-docs:
	python3 -m unittest discover -s scripts -p 'test_*.py'
	python3 scripts/check_docs.py

check-agent:
	$(MAKE) -C agent lint typecheck test

check-backend:
	$(MAKE) -C backend lint typecheck test

check-frontend:
	$(MAKE) -C frontend lint typecheck test build

# Regenerate the API contract used by the frontend (commit both files).
api-types:
	cd backend && uv run python scripts/dump_openapi.py ../frontend/openapi.json
	npm --prefix frontend run api:types

# ---------------------------------------------------------------- demo
DEMO = docker compose -f deploy/compose.demo.yaml
SERVER ?= api-01
SCENARIOS = cpu memory network disk disk-clear service-down service-up stop offline online backend-restart

demo:
	$(DEMO) --profile build build agent-base
	$(DEMO) build
	deploy/scripts/bootstrap-admin.sh
	$(DEMO) up -d --wait db backend
	deploy/scripts/bootstrap-demo.sh
	$(DEMO) up -d --force-recreate web-01 api-01 db-01
	$(DEMO) up -d --wait frontend
	$(DEMO) ps --format "table {{.Name}}\t{{.Status}}"
	@echo "Dashboard: http://127.0.0.1:8080 (sign-in details in deploy/.demo/admin.txt)."
	@echo "Check it with 'make demo-check'; stop it with 'make demo-down'."

demo-check:
	deploy/scripts/demo-check.sh

demo-logs:
	$(DEMO) logs --tail 50

demo-down:
	$(DEMO) --profile build down

demo-reset:
	$(DEMO) --profile build down --volumes
	rm -rf deploy/.demo

$(addprefix scenario-,$(SCENARIOS)): scenario-%:
	SERVER=$(SERVER) deploy/scenarios/$*.sh
