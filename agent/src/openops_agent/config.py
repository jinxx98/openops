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
# Limits enforced by the backend's ingest schema; a config beyond them would make every
# batch fail validation, so it is rejected here instead.
MAX_CHECKS = 32
MAX_CHECK_NAME = 64
MAX_MOUNTS = 32
MAX_MOUNT_PATH = 255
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
    read_timeout_s: float = 5.0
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


def _number(value: Any, field: str, *, cast_to: type[float] | type[int] = float) -> Any:
    if isinstance(value, bool):
        raise ConfigError(f"{field} must be a number")
    try:
        return cast_to(value)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{field} must be a number") from exc


def _check(raw: Mapping[str, Any]) -> CheckConfig:
    if not isinstance(raw, Mapping):
        raise ConfigError("checks must be written as [[checks]] entries")
    name = str(raw.get("name", "")).strip()
    kind = raw.get("kind")
    target = str(raw.get("target", "")).strip()
    if not name:
        raise ConfigError("checks: every check needs a name")
    if len(name) > MAX_CHECK_NAME:
        raise ConfigError(f"checks: name {name[:20]}… is longer than {MAX_CHECK_NAME} characters")
    if kind not in CHECK_KINDS:
        raise ConfigError(f"checks.{name}.kind must be one of {', '.join(CHECK_KINDS)}")
    if not target:
        raise ConfigError(f"checks.{name}.target is required")
    if kind == "tcp":
        host, _, port = target.rpartition(":")
        if not host or not port.isdigit():
            raise ConfigError(f"checks.{name}.target must be host:port")
    timeout = _number(raw.get("timeout_s", 2.0), f"checks.{name}.timeout_s")
    if timeout <= 0:
        raise ConfigError(f"checks.{name}.timeout_s must be positive")
    return CheckConfig(
        name=name,
        kind=cast(CheckKind, kind),
        target=target,
        timeout_s=timeout,
        expect_status=_number(
            raw.get("expect_status", 200), f"checks.{name}.expect_status", cast_to=int
        ),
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
    # Key precedence, highest first: OPENOPS_API_KEY, OPENOPS_API_KEY_FILE,
    # then the file's api_key_file, then the file's api_key.
    key_file = agent.pop("api_key_file", None)
    if "OPENOPS_API_KEY_FILE" in env:
        key_file = env["OPENOPS_API_KEY_FILE"]
    if "OPENOPS_API_KEY" in env:
        agent["api_key"] = env["OPENOPS_API_KEY"]
    elif key_file:
        try:
            agent["api_key"] = Path(key_file).read_text().strip()
        except OSError as exc:
            raise ConfigError(f"api_key_file: cannot read {key_file}: {exc}") from exc

    url = str(agent.get("backend_url", "")).rstrip("/")
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ConfigError("backend_url must be an http:// or https:// URL")
    insecure = agent.get("allow_insecure_http", False)
    if not isinstance(insecure, bool):
        raise ConfigError("allow_insecure_http must be true or false (without quotes)")
    if parts.scheme == "http" and not _is_loopback(parts.hostname) and not insecure:
        raise ConfigError(
            "backend_url must use https for non-local hosts (the API key would travel in "
            "clear text); set allow_insecure_http = true only on a trusted private network"
        )
    key = str(agent.get("api_key", "")).strip()
    if not key:
        raise ConfigError("api_key (or api_key_file / OPENOPS_API_KEY) is required")

    interval = _number(agent.get("interval_s", 15.0), "interval_s")
    buffer_size = _number(agent.get("buffer_size", 240), "buffer_size", cast_to=int)
    batch_size = _number(agent.get("batch_size", 100), "batch_size", cast_to=int)
    read_timeout = _number(agent.get("read_timeout_s", 5.0), "read_timeout_s")
    if read_timeout <= 0:
        raise ConfigError("read_timeout_s must be positive")
    if not 1 <= interval <= 3600:
        # The backend accepts intervals of up to one hour; longer ones would be rejected.
        raise ConfigError("interval_s must be between 1 and 3600 seconds")
    if buffer_size < 1:
        raise ConfigError("buffer_size must be at least 1")
    if not 1 <= batch_size <= 500:
        raise ConfigError("batch_size must be between 1 and 500")

    mounts = agent.get("mounts", ["/"])
    if not isinstance(mounts, list) or not all(isinstance(m, str) and m for m in mounts):
        raise ConfigError('mounts must be a list of paths, for example ["/", "/data"]')
    if len(mounts) > MAX_MOUNTS or any(len(m) > MAX_MOUNT_PATH for m in mounts):
        raise ConfigError(
            f"mounts: at most {MAX_MOUNTS} paths of up to {MAX_MOUNT_PATH} characters"
        )

    raw_checks = data.get("checks", [])
    if not isinstance(raw_checks, list):
        raise ConfigError("checks must be written as [[checks]] entries")
    if len(raw_checks) > MAX_CHECKS:
        raise ConfigError(f"checks: at most {MAX_CHECKS} checks are allowed")
    checks = tuple(_check(raw) for raw in raw_checks)
    names = [c.name for c in checks]
    if len(names) != len(set(names)):
        raise ConfigError("checks: duplicate check names")

    return AgentConfig(
        backend_url=url,
        api_key=key,
        interval_s=interval,
        mounts=tuple(mounts),
        checks=checks,
        buffer_size=buffer_size,
        batch_size=batch_size,
        read_timeout_s=read_timeout,
        ca_bundle=agent.get("ca_bundle"),
        allow_insecure_http=insecure,
    )
