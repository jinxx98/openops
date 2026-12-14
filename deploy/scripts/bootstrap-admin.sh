#!/usr/bin/env bash
# Creates the demo administrator once: a random password in deploy/.demo/admin.txt (0600)
# and its argon2id hash for the backend in deploy/.demo/admin.env (0600).
# Runs before the backend starts; hashing needs no database.
set -euo pipefail
cd "$(dirname "$0")/.."
compose=(docker compose -f compose.demo.yaml)
mkdir -p .demo
chmod 700 .demo

if [ -f .demo/admin.txt ] && [ -f .demo/admin.env ]; then
  echo "admin: already set up (password in deploy/.demo/admin.txt)"
  exit 0
fi

password="$(python3 -c 'import secrets; print(secrets.token_urlsafe(18))')"
hash="$(printf '%s\n' "$password" | "${compose[@]}" run --rm --no-deps -T backend openops-admin hash-password --stdin)"
case "$hash" in '$argon2id$'*) ;; *) echo "unexpected hash output" >&2; exit 1 ;; esac

umask 077
# Compose interpolates env files: escape "$" as "$$".
printf 'OPENOPS_ADMIN_USER=admin\nOPENOPS_ADMIN_PASSWORD_HASH=%s\n' "${hash//\$/\$\$}" > .demo/admin.env
printf 'Dashboard: http://127.0.0.1:8080\nusername: admin\npassword: %s\n' "$password" > .demo/admin.txt
chmod 600 .demo/admin.env .demo/admin.txt
echo "admin: created, password in deploy/.demo/admin.txt"
