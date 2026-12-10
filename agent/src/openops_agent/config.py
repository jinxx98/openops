"""Agent configuration: a TOML file, overridden by OPENOPS_* environment variables."""

import ipaddress
import logging
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, cast
from urllib.parse import urlsplit

CheckKind = Literal["process", "tcp", "http", "systemd"]
CHECK_KINDS: tuple[CheckKind, ...] = ("process", "tcp", "http", "systemd")
log = logging.getLogger("openops_agent")


class ConfigError(ValueError):
    """Invalid or incomplete configuration; the message names the field."""


@dataclass(frozen=True)
class CheckConfig:
    name: str
    kind: CheckKind
    target: str
    timeout_s: float = 2.0
    expect_status: int = 200


@dataclass(frozen=True)
class AgentConfig:
    backend_url: str
    api_key: str = field(repr=False)
    interval_s: float = 15.0
    mounts: tuple[str, ...] = ("/",)
    checks: tuple[CheckConfig, ...] = ()
    buffer_size: int = 240
    batch_size: int = 100
    connect_timeout_s: float = 5.0
    read_timeout_s: float = 10.0
    ca_bundle: str | None = None
    allow_insecure_http: bool = False

    def __repr__(self) -> str:
        shown = {k: v for k, v in vars(self).items() if k != "api_key"}
        fields = ", ".join(f"{k}={v!r}" for k, v in shown.items())
        return f"AgentConfig({fields}, api_key='oo_…')"


def _is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _check(raw: Mapping[str, Any]) -> CheckConfig:
    name = str(raw.get("name", "")).strip()
    kind = raw.get("kind")
    target = str(raw.get("target", "")).strip()
    if not name:
        raise ConfigError("checks: every check needs a name")
    if kind not in CHECK_KINDS:
        raise ConfigError(f"checks.{name}.kind must be one of {', '.join(CHECK_KINDS)}")
    if not target:
        raise ConfigError(f"checks.{name}.target is required")
    if kind == "tcp":
        host, _, port = target.rpartition(":")
        if not host or not port.isdigit():
            raise ConfigError(f"checks.{name}.target must be host:port")
    timeout = float(raw.get("timeout_s", 2.0))
    if timeout <= 0:
        raise ConfigError(f"checks.{name}.timeout_s must be positive")
    return CheckConfig(
        name=name,
        kind=cast(CheckKind, kind),
        target=target,
        timeout_s=timeout,
        expect_status=int(raw.get("expect_status", 200)),
    )


def load_config(path: Path | None, env: Mapping[str, str]) -> AgentConfig:
    data: dict[str, Any] = {}
    if path is not None:
        try:
            data = tomllib.loads(path.read_text())
        except (OSError, tomllib.TOMLDecodeError) as exc:
            raise ConfigError(f"cannot read {path}: {exc}") from exc
    agent: dict[str, Any] = dict(data.get("agent", {}))

    if "OPENOPS_BACKEND_URL" in env:
        agent["backend_url"] = env["OPENOPS_BACKEND_URL"]
    if "OPENOPS_INTERVAL_S" in env:
        agent["interval_s"] = env["OPENOPS_INTERVAL_S"]
    if "OPENOPS_MOUNTS" in env:
        agent["mounts"] = [m.strip() for m in env["OPENOPS_MOUNTS"].split(",") if m.strip()]
    if "OPENOPS_API_KEY" in env:
        agent["api_key"] = env["OPENOPS_API_KEY"]
    key_file = env.get("OPENOPS_API_KEY_FILE") or agent.pop("api_key_file", None)
    if key_file:
        try:
            agent["api_key"] = Path(key_file).read_text().strip()
        except OSError as exc:
            raise ConfigError(f"api_key_file: cannot read {key_file}: {exc}") from exc

    url = str(agent.get("backend_url", "")).rstrip("/")
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ConfigError("backend_url must be an http:// or https:// URL")
    insecure = bool(agent.get("allow_insecure_http", False))
    if parts.scheme == "http" and not _is_loopback(parts.hostname) and not insecure:
        raise ConfigError(
            "backend_url must use https for non-local hosts (the API key would travel in "
            "clear text); set allow_insecure_http = true only on a trusted private network"
        )
    key = str(agent.get("api_key", "")).strip()
    if not key:
        raise ConfigError("api_key (or api_key_file / OPENOPS_API_KEY) is required")

    try:
        interval = float(agent.get("interval_s", 15.0))
        buffer_size = int(agent.get("buffer_size", 240))
        batch_size = int(agent.get("batch_size", 100))
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"invalid number: {exc}") from exc
    if interval < 1:
        raise ConfigError("interval_s must be at least 1 second")
    if buffer_size < 1:
        raise ConfigError("buffer_size must be at least 1")
    if not 1 <= batch_size <= 500:
        raise ConfigError("batch_size must be between 1 and 500")

    checks = tuple(_check(raw) for raw in data.get("checks", []))
    names = [c.name for c in checks]
    if len(names) != len(set(names)):
        raise ConfigError("checks: duplicate check names")

    return AgentConfig(
        backend_url=url,
        api_key=key,
        interval_s=interval,
        mounts=tuple(agent.get("mounts", ["/"])),
        checks=checks,
        buffer_size=buffer_size,
        batch_size=batch_size,
        connect_timeout_s=float(agent.get("connect_timeout_s", 5.0)),
        read_timeout_s=float(agent.get("read_timeout_s", 10.0)),
        ca_bundle=agent.get("ca_bundle"),
        allow_insecure_http=insecure,
    )
