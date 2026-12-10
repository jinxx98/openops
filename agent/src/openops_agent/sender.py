"""Deliver buffered samples to the backend with retry and backoff.

Response handling:
- any 2xx: delivered, continue with the next batch;
- 413: the batch is too large, halve it and retry; one sample still too large is dropped;
- 422: the backend will never accept this batch (poison), drop it and log the reason;
- 401/403: the key is rejected, keep the samples and back off;
- 429, 5xx, network errors and timeouts: keep the samples and back off.
The API key is never written to logs.
"""

import http.client
import json
import logging
import random
import ssl
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

import openops_agent
from openops_agent.buffer import SampleBuffer
from openops_agent.config import AgentConfig

log = logging.getLogger("openops_agent")
Opener = Callable[[urllib.request.Request, float], tuple[int, bytes]]
INITIAL_DELAY_S = 5.0
MAX_DELAY_S = 300.0


@dataclass(frozen=True)
class FlushResult:
    sent: int
    rejected: int
    status: Literal["ok", "retry", "idle"]


def urllib_opener(context: ssl.SSLContext) -> Opener:
    def open_request(request: urllib.request.Request, timeout: float) -> tuple[int, bytes]:
        try:
            with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
                return int(response.status), response.read()
        except urllib.error.HTTPError as exc:
            # urllib raises for 4xx/5xx; the status decides what to do, not the exception.
            return exc.code, exc.read()

    return open_request


def _detail(body: bytes) -> str:
    try:
        detail = json.loads(body).get("detail")
    except (ValueError, AttributeError):
        return ""
    return str(detail)[:300] if detail else ""


class Sender:
    def __init__(
        self,
        config: AgentConfig,
        opener: Opener | None = None,
        clock: Callable[[], float] = time.monotonic,
        rng: Callable[[], float] = random.random,
    ) -> None:
        self._config = config
        self._url = config.backend_url + "/api/v1/ingest"
        self._open = opener or urllib_opener(ssl.create_default_context(cafile=config.ca_bundle))
        self._clock = clock
        self._rng = rng
        self._failures = 0
        self._key_rejected = False
        self.next_attempt = 0.0

    def ready(self) -> bool:
        return self._clock() >= self.next_attempt

    def _request(self, batch: list[dict[str, Any]]) -> urllib.request.Request:
        return urllib.request.Request(
            self._url,
            data=json.dumps({"samples": batch}).encode(),
            method="POST",
            headers={
                "Authorization": f"Bearer {self._config.api_key}",
                "Content-Type": "application/json",
                "User-Agent": f"openops-agent/{openops_agent.__version__}",
            },
        )

    def _back_off(self, reason: str) -> None:
        self._failures += 1
        delay = min(MAX_DELAY_S, INITIAL_DELAY_S * 2 ** (self._failures - 1))
        delay *= 0.8 + 0.4 * self._rng()  # ±20 % jitter so agents do not retry in lockstep
        self.next_attempt = self._clock() + delay
        log.warning("delivery failed (%s); next attempt in %.0f s", reason, delay)

    def _succeeded(self) -> None:
        if self._key_rejected:
            log.info("API key accepted again")
        self._failures = 0
        self._key_rejected = False
        self.next_attempt = 0.0

    def flush(self, buffer: SampleBuffer, stop: threading.Event | None = None) -> FlushResult:
        """Send buffered samples. Stops between batches as soon as `stop` is set; a request
        already in flight is bounded by `read_timeout_s`."""
        if not len(buffer):
            return FlushResult(0, 0, "idle")
        sent = rejected = 0
        size = self._config.batch_size
        while len(buffer) and not (stop is not None and stop.is_set()):
            batch = buffer.peek(size)
            try:
                status, body = self._open(self._request(batch), self._config.read_timeout_s)
            # http.client errors (bad status line, truncated body) are not OSError subclasses.
            except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as exc:
                reason = getattr(exc, "reason", exc)
                self._back_off(f"network error: {type(reason).__name__}: {reason}")
                return FlushResult(sent, rejected, "retry")

            if 200 <= status < 300:
                buffer.drop(len(batch))
                sent += len(batch)
                self._succeeded()
                size = self._config.batch_size
            elif status == 413 and len(batch) > 1:
                size = max(1, len(batch) // 2)
            elif status == 413:
                log.error(
                    "sample %s is larger than the backend accepts; dropped", batch[0].get("ts")
                )
                buffer.drop(1)
                rejected += 1
            elif status == 422:
                log.error(
                    "backend rejected a batch of %d samples; dropped: %s",
                    len(batch),
                    _detail(body) or "no detail",
                )
                buffer.drop(len(batch))
                rejected += len(batch)
            elif status in (401, 403):
                if not self._key_rejected:
                    log.error("API key rejected by the backend (HTTP %d); samples kept", status)
                    self._key_rejected = True
                self._back_off(f"HTTP {status}")
                return FlushResult(sent, rejected, "retry")
            else:
                self._back_off(f"HTTP {status}")
                return FlushResult(sent, rejected, "retry")
        return FlushResult(sent, rejected, "ok")
