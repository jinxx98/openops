#!/bin/sh
# Without arguments: apply migrations (a no-op when up to date), then serve the API.
# With arguments: run that command directly (e.g. openops-admin), without touching
# the database, so `openops-admin --help` works offline.
set -e
if [ "$#" -eq 0 ]; then
  alembic upgrade head
  exec uvicorn openops.main:app --host 0.0.0.0 --port 8000
fi
exec "$@"
