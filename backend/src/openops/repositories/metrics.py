"""SQL for the dashboard's read side. Aggregation happens in PostgreSQL."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

# Latest sample per server and its predecessor, each found with a backward index scan on
# the primary key (server_id, ts): the cost does not grow with the stored history.
# No rate across a gap: more than three intervals (the earlier sample's, else the server's).
LATEST = text("""
SELECT s.id AS server_id, cur.ts, cur.scope, cur.cpu_pct, cur.cpu_limit, cur.mem_used_bytes,
       cur.mem_limit_bytes, cur.mem_limit_source, cur.host_uptime_s, cur.init_uptime_s,
       CASE WHEN cur.ts > prev.ts AND cur.net_rx_bytes >= prev.net_rx_bytes AND NOT gap.yes
            THEN (cur.net_rx_bytes - prev.net_rx_bytes) / extract(epoch FROM cur.ts - prev.ts)
       END AS rx_rate,
       CASE WHEN cur.ts > prev.ts AND cur.net_tx_bytes >= prev.net_tx_bytes AND NOT gap.yes
            THEN (cur.net_tx_bytes - prev.net_tx_bytes) / extract(epoch FROM cur.ts - prev.ts)
       END AS tx_rate,
       (SELECT 100.0 * d.used_bytes / nullif(d.total_bytes, 0) FROM disk_samples d
         WHERE d.server_id = s.id AND d.ts = cur.ts AND d.mount = '/') AS disk_root_pct
FROM unnest(CAST(:ids AS uuid[])) AS s(id)
CROSS JOIN LATERAL (
    SELECT * FROM metric_samples m WHERE m.server_id = s.id ORDER BY m.ts DESC LIMIT 1
) AS cur
LEFT JOIN LATERAL (
    SELECT p.ts, p.net_rx_bytes, p.net_tx_bytes, p.interval_s FROM metric_samples p
    WHERE p.server_id = s.id AND p.ts < cur.ts ORDER BY p.ts DESC LIMIT 1
) AS prev ON true
CROSS JOIN LATERAL (
    SELECT extract(epoch FROM cur.ts - prev.ts)
           > 3 * coalesce(prev.interval_s, srv.expected_interval_s) AS yes
    FROM servers srv WHERE srv.id = s.id
) AS gap
""")

# Checks of each server's most recent check time; max(ts) per server uses the primary key.
LATEST_CHECKS = text("""
SELECT c.server_id, c.name, c.kind, c.ok, c.latency_ms, c.detail, c.ts
FROM unnest(CAST(:ids AS uuid[])) AS s(id)
CROSS JOIN LATERAL (SELECT max(x.ts) AS ts FROM service_checks x WHERE x.server_id = s.id) AS last
JOIN service_checks c ON c.server_id = s.id AND c.ts = last.ts
ORDER BY c.server_id, c.name
""")

LATEST_DISKS = text("""
SELECT d.mount, d.used_bytes, d.total_bytes
FROM (SELECT max(x.ts) AS ts FROM disk_samples x WHERE x.server_id = :sid) AS last
JOIN disk_samples d ON d.server_id = :sid AND d.ts = last.ts
ORDER BY d.mount
""")

# Rates are computed per raw sample (including the last sample before the range, so the first
# point has a predecessor) and only then averaged per bucket. Negative differences (counter
# resets), NULLs, non-positive time differences and gaps (more than three intervals of the
# earlier sample, else of the server) produce no rate.
SERIES = text("""
WITH raw AS (
    SELECT ts, cpu_pct, mem_used_bytes, mem_limit_bytes, net_rx_bytes, net_tx_bytes,
           lag(ts) OVER w AS prev_ts,
           lag(net_rx_bytes) OVER w AS prev_rx,
           lag(net_tx_bytes) OVER w AS prev_tx,
           ts - lag(ts) OVER w <= make_interval(secs => 3 * coalesce(
               lag(interval_s) OVER w,
               (SELECT expected_interval_s FROM servers WHERE id = :sid))) AS contiguous
    FROM metric_samples
    WHERE server_id = :sid
      AND ts <= :end
      AND ts >= coalesce(
          (SELECT max(ts) FROM metric_samples WHERE server_id = :sid AND ts < :start), :start)
    WINDOW w AS (ORDER BY ts)
), rated AS (
    SELECT ts, cpu_pct,
           100.0 * mem_used_bytes / nullif(mem_limit_bytes, 0) AS mem_pct,
           CASE WHEN ts > prev_ts AND net_rx_bytes >= prev_rx AND contiguous
                THEN (net_rx_bytes - prev_rx) / extract(epoch FROM ts - prev_ts) END AS rx_rate,
           CASE WHEN ts > prev_ts AND net_tx_bytes >= prev_tx AND contiguous
                THEN (net_tx_bytes - prev_tx) / extract(epoch FROM ts - prev_ts) END AS tx_rate
    FROM raw
    WHERE ts >= :start
)
SELECT date_bin(make_interval(secs => :step), ts, :origin) AS t,
       avg(cpu_pct) AS cpu_pct, avg(mem_pct) AS mem_pct,
       avg(rx_rate) AS net_rx_rate, avg(tx_rate) AS net_tx_rate
FROM rated GROUP BY 1 ORDER BY 1
""")

DISK_SERIES = text("""
SELECT date_bin(make_interval(secs => :step), ts, :origin) AS t, mount,
       avg(100.0 * used_bytes / nullif(total_bytes, 0)) AS used_pct
FROM disk_samples
WHERE server_id = :sid AND ts >= :start AND ts <= :end
GROUP BY 1, 2 ORDER BY 2, 1
""")


class MetricsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._db = session

    async def _rows(self, statement: Any, params: dict[str, Any]) -> list[dict[str, Any]]:
        result = await self._db.execute(statement, params)
        return [dict(row) for row in result.mappings()]

    async def latest(self, ids: list[uuid.UUID]) -> list[dict[str, Any]]:
        return await self._rows(LATEST, {"ids": ids})

    async def latest_checks(self, ids: list[uuid.UUID]) -> list[dict[str, Any]]:
        return await self._rows(LATEST_CHECKS, {"ids": ids})

    async def latest_disks(self, sid: uuid.UUID) -> list[dict[str, Any]]:
        return await self._rows(LATEST_DISKS, {"sid": sid})

    async def series(
        self, sid: uuid.UUID, start: datetime, end: datetime, step_s: int, origin: datetime
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        params = {"sid": sid, "start": start, "end": end, "step": step_s, "origin": origin}
        return await self._rows(SERIES, params), await self._rows(DISK_SERIES, params)
