"""Local service checks. A check never raises: failures become results with a reason."""

import socket
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import replace
from pathlib import Path

from openops_agent.config import CheckConfig
from openops_agent.model import CheckResult
from openops_agent.procfs import PROC

RUN = Path("/run")


def _elapsed_ms(started: float) -> float:
    return round((time.monotonic() - started) * 1000, 1)


def _reason(exc: BaseException) -> str:
    if isinstance(exc, urllib.error.URLError) and isinstance(exc.reason, BaseException):
        exc = exc.reason
    if isinstance(exc, TimeoutError | socket.timeout):
        return "timed out"
    if isinstance(exc, ConnectionRefusedError):
        return "connection refused"
    return f"{type(exc).__name__}: {exc}"[:200]


def _process(check: CheckConfig, proc_root: Path) -> CheckResult:
    for entry in proc_root.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            comm = (entry / "comm").read_text().strip()
            argv0 = (entry / "cmdline").read_bytes().split(b"\0", 1)[0].decode(errors="replace")
            stat = entry / "stat"
            state = stat.read_text().rsplit(")", 1)[1].split()[0] if stat.exists() else "R"
        except (OSError, IndexError):
            continue  # the process exited while we were looking
        if state in ("Z", "X"):
            continue  # a zombie or dead process is not a running service
        names = {comm, Path(argv0.split(":", 1)[0].split(" ", 1)[0]).name}
        if check.target in names:
            return CheckResult(check.name, check.kind, True, None, f"pid {entry.name}")
    return CheckResult(check.name, check.kind, False, None, f"no process named {check.target}")


def _tcp(check: CheckConfig) -> CheckResult:
    host, _, port = check.target.rpartition(":")
    started = time.monotonic()
    try:
        with socket.create_connection((host.strip("[]"), int(port)), timeout=check.timeout_s):
            return CheckResult(check.name, check.kind, True, _elapsed_ms(started), "connected")
    except OSError as exc:
        return CheckResult(check.name, check.kind, False, None, _reason(exc))


def _http(check: CheckConfig) -> CheckResult:
    started = time.monotonic()
    try:
        with urllib.request.urlopen(check.target, timeout=check.timeout_s) as response:
            status = response.status
    except urllib.error.HTTPError as exc:
        # urllib raises for 4xx/5xx; for a check that is a status, not an error.
        status = exc.code
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return CheckResult(check.name, check.kind, False, None, _reason(exc))
    ok = status == check.expect_status
    return CheckResult(check.name, check.kind, ok, _elapsed_ms(started), f"status {status}")


def _systemd(check: CheckConfig, run_root: Path) -> CheckResult:
    if not (run_root / "systemd" / "system").is_dir():
        return CheckResult(check.name, check.kind, False, None, "systemd not available")
    started = time.monotonic()
    try:
        done = subprocess.run(
            ["systemctl", "is-active", check.target],
            capture_output=True,
            text=True,
            timeout=check.timeout_s,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return CheckResult(check.name, check.kind, False, None, _reason(exc))
    state = done.stdout.strip() or "unknown"
    return CheckResult(check.name, check.kind, state == "active", _elapsed_ms(started), state)


MAX_DETAIL = 255  # the backend stores at most 255 characters


def run_check(check: CheckConfig, proc_root: Path = PROC, run_root: Path = RUN) -> CheckResult:
    result = _run(check, proc_root, run_root)
    if len(result.detail) > MAX_DETAIL:
        result = replace(result, detail=result.detail[: MAX_DETAIL - 1] + "…")
    return result


def _run(check: CheckConfig, proc_root: Path, run_root: Path) -> CheckResult:
    try:
        if check.kind == "process":
            return _process(check, proc_root)
        if check.kind == "tcp":
            return _tcp(check)
        if check.kind == "http":
            return _http(check)
        return _systemd(check, run_root)
    except Exception as exc:  # a check must never break collection
        return CheckResult(check.name, check.kind, False, None, _reason(exc))
