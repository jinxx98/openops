"""Command-line entry point: `openops-agent collect --once`."""

import argparse
import json
import sys
import time
from collections.abc import Sequence
from pathlib import Path

from openops_agent.cgroup import CGROUP_ROOT
from openops_agent.collector import Collector
from openops_agent.procfs import ETC, PROC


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
    for name, default in (("proc", PROC), ("cgroup", CGROUP_ROOT), ("etc", ETC)):
        collect.add_argument(f"--{name}-root", type=Path, default=default, help=argparse.SUPPRESS)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if not (args.proc_root / "stat").exists():
        print("openops-agent requires Linux (/proc not found)", file=sys.stderr)
        return 2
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
