# Run demo scenarios

The scenarios create real conditions on the demo servers; nothing is simulated.
Start the demo first (see [Run the demo](../tutorials/run-the-demo.md)). `SERVER`
is `web-01`, `api-01` (default) or `db-01`.

| Command | What happens | What the samples show |
|---|---|---|
| `make scenario-cpu SERVER=…` | `stress-ng` runs two busy workers for 120 s against the 1-CPU limit | `cpu_pct` near 100 |
| `make scenario-memory SERVER=…` | allocates up to 300 MiB for 120 s, sized from the container's free memory with a 128 MiB margin so the service is never killed; refuses to start with less than 150 MiB of room | `mem_used_bytes` rises by about the printed amount |
| `make scenario-network` | `web-01` downloads 50 MB payloads from `api-01` for 60 s | received bytes on `web-01` and sent bytes on `api-01` grow quickly |
| `make scenario-disk SERVER=…` | fills `/data` to 95 % | disk usage of `/data` at 95 % |
| `make scenario-disk-clear SERVER=…` | removes the file | `/data` back to empty |
| `make scenario-service-down SERVER=…` | stops nginx, the API or PostgreSQL; the agent keeps running | the server's checks fail with a reason such as `connection refused` |
| `make scenario-service-up SERVER=…` | starts the service again | checks pass again |
| `make scenario-offline SERVER=…` | stops the whole container | no new samples from that server |
| `make scenario-online SERVER=…` | starts it again | samples resume |
| `make scenario-backend-restart` | stops the backend for 45 s | agents buffer samples and deliver them when it returns, without gaps |
| `make scenario-stop SERVER=…` | stops any running load generator | |

Alert rules and the dashboard that turn these conditions into alerts are
planned; for now the effects are visible in the stored samples, for example:

```sh
docker compose -f deploy/compose.demo.yaml exec db psql -U openops -d openops -c \
  "SELECT s.name, m.ts, m.cpu_pct FROM metric_samples m JOIN servers s ON s.id = m.server_id
   ORDER BY m.ts DESC LIMIT 6"
```
