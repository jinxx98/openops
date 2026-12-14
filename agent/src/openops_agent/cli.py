"""Command-line entry point: `openops-agent collect --once`."""

import argparse
import json
import logging
import math
import os
import signal
import sys
import threading
import time
from collections.abc import Sequence
from pathlib import Path

from openops_agent.cgroup import CGROUP_ROOT
from openops_agent.collector import Collector
from openops_agent.config import ConfigError, load_config
from openops_agent.procfs import ETC, PROC
from openops_agent.runner import run
from openops_agent.sender import Sender

DEFAULT_CONFIG = Path("/etc/openops/agent.toml")
EX_CONFIG = 78


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="openops-agent")
    commands = parser.add_subparsers(dest="command", required=True)
    collect = commands.add_parser("collect", help="collect metrics and print them as JSON")
    collect.add_argument("--once", action="store_true", required=True, help="print one sample")
    collect.add_argument(
        "--mount", action="append", dest="mounts", metavar="PATH", help="mount point (repeatable)"
    )
    collect.add_argument(
        "--interval", type=float, default=1.0, help="seconds between the two CPU readings"
    )
    runner = commands.add_parser("run", help="collect and send samples until stopped")
    runner.add_argument(
        "--config",
        type=Path,
        help=f"TOML configuration file (default: {DEFAULT_CONFIG} if it exists)",
    )
    for sub in (collect, runner):
        for name, default in (("proc", PROC), ("cgroup", CGROUP_ROOT), ("etc", ETC)):
            sub.add_argument(f"--{name}-root", type=Path, default=default, help=argparse.SUPPRESS)
    return parser


def _run(args: argparse.Namespace) -> int:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stderr
    )
    path = args.config or (DEFAULT_CONFIG if DEFAULT_CONFIG.exists() else None)
    try:
        config = load_config(path, os.environ)
    except ConfigError as exc:
        print(f"openops-agent: configuration error: {exc}", file=sys.stderr)
        return EX_CONFIG
    collector = Collector(
        mounts=config.mounts,
        proc_root=args.proc_root,
        cgroup_root=args.cgroup_root,
        etc_root=args.etc_root,
        checks=config.checks,
        interval_s=math.ceil(config.interval_s),
    )
    stop = threading.Event()
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, lambda *_: stop.set())
    return run(config, collector, Sender(config), stop)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if not (args.proc_root / "stat").exists():
        print("openops-agent requires Linux (/proc not found)", file=sys.stderr)
        return 2
    if args.command == "run":
        return _run(args)
    collector = Collector(
        mounts=args.mounts or ["/"],
        proc_root=args.proc_root,
        cgroup_root=args.cgroup_root,
        etc_root=args.etc_root,
    )
    collector.collect()  # priming read: CPU needs two readings
    time.sleep(args.interval)
    print(json.dumps(collector.collect().to_dict(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
