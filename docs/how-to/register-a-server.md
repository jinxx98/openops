# Register a server

Each monitored server has its own API key. Until the dashboard can manage
servers, keys are issued with the `openops-admin` command, which runs against
the database configured in `OPENOPS_DATABASE_URL`.

## Create a server and its key

```sh
cd backend
uv run openops-admin create-server web-01
```

```text
Created server 'web-01'.
API key: oo_…
Store this key now: it is shown only once and cannot be recovered.
```

Only a SHA-256 hash of the key is stored. If the key is lost, rotate it.

## Rotate a key

```sh
uv run openops-admin rotate-key web-01
```

The previous key stops working immediately; configure the agent with the new one.

Names must be unique: creating a server that already exists, or rotating the key
of a server that does not, exits with status `1` and an explanation.
