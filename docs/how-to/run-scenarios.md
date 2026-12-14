# Run demo scenarios

The scenarios create real conditions on the demo servers; nothing is simulated.
Start the demo first (see [Run the demo](../tutorials/run-the-demo.md)). `SERVER`
is `web-01`, `api-01` (default) or `db-01`.

| Command | What happens | What the samples show | Alert (default rules) |
|---|---|---|---|
| `make scenario-cpu SERVER=…` | `stress-ng` runs two busy workers for 120 s against the 1-CPU limit | `cpu_pct` near 100 | *CPU above 90%* (warning) after 3 samples; resolves after the load |
| `make scenario-memory SERVER=…` | allocates up to 300 MiB for 120 s, sized from the container's free memory with a 128 MiB margin so the service is never killed; refuses to start with less than 150 MiB of room | `mem_used_bytes` rises by about the printed amount | *Memory above 90%* only if usage passes 90 % of the limit |
| `make scenario-network` | `web-01` downloads 50 MB payloads from `api-01` for 60 s | received bytes on `web-01` and sent bytes on `api-01` grow quickly | none by default; add a rule on `net_rx_rate` or `net_tx_rate` |
| `make scenario-disk SERVER=…` | fills `/data` to 95 % | disk usage of `/data` at 95 % | *Disk on /data above 90%* (critical) from the first sample |
| `make scenario-disk-clear SERVER=…` | removes the file | `/data` back to empty | the disk alert resolves |
| `make scenario-service-down SERVER=…` | stops nginx, the API or PostgreSQL; the agent keeps running | the server's checks fail with a reason such as `connection refused` | *Service check … failing* (warning), one per check, after two failed results |
| `make scenario-service-up SERVER=…` | starts the service again | checks pass again | the service alerts resolve |
| `make scenario-offline SERVER=…` | stops the whole container | no new samples from that server | *No data received* (critical) after three intervals; the server's other open alerts become *Unverified* |
| `make scenario-online SERVER=…` | starts it again | samples resume | the offline alert resolves; the others are decided by the new samples (`/data` is a memory disk, emptied by the restart) |
| `make scenario-backend-restart` | stops the backend for 45 s | agents buffer samples and deliver them when it returns, without gaps | events decided by the buffered samples are marked *Reported late* |
| `make scenario-stop SERVER=…` | stops any running load generator | | |

Watch the effects in the dashboard: a notice appears when an alert opens, the
**Alerts** page lists open and resolved alerts and lets you change the rules,
and **Events** keeps the history. The stored samples can also be queried
directly, for example:

```sh
docker compose -f deploy/compose.demo.yaml exec db psql -U openops -d openops -c \
  "SELECT s.name, m.ts, m.cpu_pct FROM metric_samples m JOIN servers s ON s.id = m.server_id
   ORDER BY m.ts DESC LIMIT 6"
```
