"""The agent's main loop: collect, buffer, send, sleep."""

import logging
import threading
import time
from collections.abc import Callable
from datetime import datetime
from typing import Protocol

from openops_agent.buffer import SampleBuffer
from openops_agent.config import AgentConfig
from openops_agent.model import Sample
from openops_agent.sender import Sender

log = logging.getLogger("openops_agent")


class SampleSource(Protocol):
    def collect(self) -> Sample: ...


def run(
    config: AgentConfig,
    collector: SampleSource,
    sender: Sender,
    stop: threading.Event,
    sleep: Callable[[float], bool] | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> int:
    """Run until `stop` is set. A failing collection or delivery never ends the loop."""
    wait = sleep or stop.wait
    buffer = SampleBuffer(config.buffer_size)
    last_ts: datetime | None = None
    log.info(
        "agent started: backend %s, every %.0f s, %d checks",
        config.backend_url,
        config.interval_s,
        len(config.checks),
    )
    while not stop.is_set():
        started = clock()
        try:
            sample = collector.collect()
        except Exception:
            log.exception("collection failed; will try again next interval")
        else:
            # Compare at the precision sent on the wire (whole seconds): two samples within
            # the same second would be rejected by the backend as duplicates.
            sent_ts = sample.ts.replace(microsecond=0)
            if last_ts is not None and sent_ts <= last_ts:
                # The backend rejects a batch with repeated timestamps, so a clock that
                # stepped back must not produce one.
                log.warning(
                    "sample time %s is not later than the previous sample (%s); skipped",
                    sample.ts.isoformat(),
                    last_ts.isoformat(),
                )
            else:
                buffer.add(sample.to_dict())
                last_ts = sent_ts
        if sender.ready():
            try:
                sender.flush(buffer, stop)
            except Exception:
                log.exception("delivery failed unexpectedly; samples kept for the next attempt")
        wait(max(0.0, config.interval_s - (clock() - started)))
    log.info("agent stopped; %d samples were still buffered", len(buffer))
    return 0
