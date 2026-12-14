import json
from importlib.metadata import entry_points
from pathlib import Path

import pytest

from openops_agent.cli import main

from .test_collector import UNLIMITED, host_tree


def test_collect_once_prints_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    proc, cg, etc = host_tree(tmp_path, cgroup=UNLIMITED)
    argv = ["collect", "--once", "--interval", "0", "--mount", str(tmp_path)]
    roots = ["--proc-root", str(proc), "--cgroup-root", str(cg), "--etc-root", str(etc)]
    assert main(argv + roots) == 0
    data = json.loads(capsys.readouterr().out)
    assert {"ts", "scope", "cpu_pct", "cpu_limit", "disks", "system", "errors"} <= data.keys()
    assert data["scope"] == "host"
    assert data["disks"][0]["mount"] == str(tmp_path)


def test_non_linux_exit_code(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["collect", "--once", "--proc-root", str(tmp_path)]) == 2
    assert capsys.readouterr().err.strip() == "openops-agent requires Linux (/proc not found)"


def test_entry_point_declared() -> None:
    scripts = entry_points(group="console_scripts")
    assert any(ep.name == "openops-agent" for ep in scripts)
