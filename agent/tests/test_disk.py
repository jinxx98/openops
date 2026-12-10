import os
from pathlib import Path

import pytest

from openops_agent.disk import disk_usage_from_statvfs, read_disk_usage
from openops_agent.model import DiskUsage


def test_usage_from_statvfs() -> None:
    st = os.statvfs_result((4096, 4096, 1000, 250, 200, 0, 0, 0, 0, 255))
    assert disk_usage_from_statvfs("/", st) == DiskUsage(
        mount="/", used_bytes=3_072_000, total_bytes=4_096_000
    )


def test_read_disk_usage_real_path(tmp_path: Path) -> None:
    usage = read_disk_usage(str(tmp_path))
    assert usage.mount == str(tmp_path)
    assert usage.total_bytes > 0
    assert 0 <= usage.used_bytes <= usage.total_bytes


def test_missing_mount_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        read_disk_usage(str(tmp_path / "missing"))
