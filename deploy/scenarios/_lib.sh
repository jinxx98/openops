# Shared helpers for demo scenarios. Usage: source from a scenario script.
set -euo pipefail
cd "$(dirname "$0")/.."
compose=(docker compose -f compose.demo.yaml)
SERVER="${SERVER:-${1:-api-01}}"
case "$SERVER" in web-01|api-01|db-01) ;; *) echo "SERVER must be web-01, api-01 or db-01" >&2; exit 2;; esac
in_server() { "${compose[@]}" exec -T "$SERVER" "$@"; }
