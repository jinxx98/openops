#!/usr/bin/env bash
# Registers the three demo servers and writes their API keys to deploy/.demo/<name>.env.
# Idempotent: a server that already has a key file and exists in the database is left alone;
# a server that exists without a usable key file gets its key rotated.
set -euo pipefail
cd "$(dirname "$0")/.."
compose=(docker compose -f compose.demo.yaml)
mkdir -p .demo
chmod 700 .demo

server_exists() {
  [ "$("${compose[@]}" exec -T db psql -U openops -d openops -tAc \
    "SELECT 1 FROM servers WHERE name = '$1'")" = "1" ]
}

for name in web-01 api-01 db-01; do
  file=".demo/$name.env"
  if grep -q '^OPENOPS_API_KEY=oo_' "$file" 2>/dev/null && server_exists "$name"; then
    chmod 600 "$file"
    echo "$name: already registered, key kept"
    continue
  fi
  if server_exists "$name"; then action=rotate-key; else action=create-server; fi
  output="$("${compose[@]}" run --rm -T backend openops-admin "$action" "$name")"
  key="$(printf '%s\n' "$output" | sed -n 's/^API key: //p')"
  if [ -z "$key" ]; then
    echo "$name: no key in openops-admin output" >&2
    exit 1
  fi
  (umask 077 && printf 'OPENOPS_API_KEY=%s\n' "$key" > "$file")
  chmod 600 "$file"  # umask does not change the mode of a file that already existed
  echo "$name: $action done, key written to deploy/$file"
done
