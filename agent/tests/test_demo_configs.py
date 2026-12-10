from pathlib import Path

import pytest

from openops_agent.config import load_config

IMAGES = Path(__file__).resolve().parents[2] / "deploy" / "images"
CONFIGS = sorted(IMAGES.glob("*/agent.toml"))


def test_three_demo_configs_exist() -> None:
    assert [p.parent.name for p in CONFIGS] == ["api", "db", "web"]


@pytest.mark.parametrize("path", CONFIGS, ids=lambda p: p.parent.name)
def test_demo_configs_monitor_data(path: Path) -> None:
    config = load_config(path, {"OPENOPS_API_KEY": "oo_" + "d" * 43})
    assert "/data" in config.mounts
    assert len(config.checks) == 2
