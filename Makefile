.PHONY: check check-agent check-backend check-frontend

check: check-agent check-backend check-frontend

check-agent:
	$(MAKE) -C agent lint typecheck test

check-backend:
	$(MAKE) -C backend lint typecheck test

check-frontend:
	$(MAKE) -C frontend lint typecheck test build
