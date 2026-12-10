"""SQL for the dashboard's read side. Aggregation happens in PostgreSQL."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

# Latest sample per server with network rates from its predecessor and root disk usage.
LATEST = text("""
WITH ranked AS (
    SELECT m.*,
           lag(m.ts) OVER w AS prev_ts,
           lag(m.net_rx_bytes) OVER w AS prev_rx,
           lag(m.net_tx_bytes) OVER w AS prev_tx,
           row_number() OVER (PARTITION BY m.server_id ORDER BY m.ts DESC) AS rn
    FROM metric_samples m
    WHERE m.server_id = ANY(:ids)
      AND m.ts >= (SELECT max(ts) FROM metric_samples x WHERE x.server_id = m.server_id)
                  - interval '1 hour'
    WINDOW w AS (PARTITION BY m.server_id ORDER BY m.ts)
)
SELECT r.server_id, r.ts, r.scope, r.cpu_pct, r.cpu_limit, r.mem_used_bytes, r.mem_limit_bytes,
       r.mem_limit_source, r.host_uptime_s, r.init_uptime_s,
       CASE WHEN r.ts > r.prev_ts AND r.net_rx_bytes >= r.prev_rx
            THEN (r.net_rx_bytes - r.prev_rx) / extract(epoch FROM r.ts - r.prev_ts) END AS rx_rate,
       CASE WHEN r.ts > r.prev_ts AND r.net_tx_bytes >= r.prev_tx
            THEN (r.net_tx_bytes - r.prev_tx) / extract(epoch FROM r.ts - r.prev_ts) END AS tx_rate,
       (SELECT 100.0 * d.used_bytes / nullif(d.total_bytes, 0) FROM disk_samples d
         WHERE d.server_id = r.server_id AND d.ts = r.ts AND d.mount = '/') AS disk_root_pct
FROM ranked r WHERE r.rn = 1
""")

LATEST_CHECKS = text("""
SELECT DISTINCT ON (c.server_id, c.name)
       c.server_id, c.name, c.kind, c.ok, c.latency_ms, c.detail, c.ts
FROM service_checks c
WHERE c.server_id = ANY(:ids)
  AND c.ts = (SELECT max(ts) FROM service_checks x WHERE x.server_id = c.server_id)
ORDER BY c.server_id, c.name, c.ts DESC
""")

LATEST_DISKS = text("""
SELECT d.mount, d.used_bytes, d.total_bytes FROM disk_samples d
WHERE d.server_id = :sid
  AND d.ts = (SELECT max(ts) FROM disk_samples x WHERE x.server_id = :sid)
ORDER BY d.mount
""")

# Rates are computed per raw sample (including the last sample before the range, so the first
# point has a predecessor) and only then averaged per bucket. Negative differences (counter
# resets), NULLs and non-positive time differences produce no rate.
SERIES = text("""
WITH raw AS (
    SELECT ts, cpu_pct, mem_used_bytes, mem_limit_bytes, net_rx_bytes, net_tx_bytes,
           lag(ts) OVER w AS prev_ts,
           lag(net_rx_bytes) OVER w AS prev_rx,
           lag(net_tx_bytes) OVER w AS prev_tx
    FROM metric_samples
    WHERE server_id = :sid
      AND ts <= :end
      AND ts >= coalesce(
          (SELECT max(ts) FROM metric_samples WHERE server_id = :sid AND ts < :start), :start)
    WINDOW w AS (ORDER BY ts)
), rated AS (
    SELECT ts, cpu_pct,
           100.0 * mem_used_bytes / nullif(mem_limit_bytes, 0) AS mem_pct,
           CASE WHEN ts > prev_ts AND net_rx_bytes >= prev_rx
                THEN (net_rx_bytes - prev_rx) / extract(epoch FROM ts - prev_ts) END AS rx_rate,
           CASE WHEN ts > prev_ts AND net_tx_bytes >= prev_tx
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
