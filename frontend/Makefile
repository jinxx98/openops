.PHONY: lint typecheck test build

lint:
	npm run lint
	npm run format:check

typecheck:
	npm run typecheck

test:
	npm test
	npm run test:scripts

build:
	npm run build
	@# Fonts and images must be bundled, never loaded from a remote host.
	@! grep -Eo 'url\(("|'\'')?https?://[^)]*' dist/assets/*.css || (echo 'remote URL in CSS' >&2; exit 1)
	npm run bundle:check
