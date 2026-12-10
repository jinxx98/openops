"""Disk usage per configured mount point."""

import os

from openops_agent.model import DiskUsage


def disk_usage_from_statvfs(mount: str, st: os.statvfs_result) -> DiskUsage:
    return DiskUsage(
        mount=mount,
        used_bytes=(st.f_blocks - st.f_bfree) * st.f_frsize,
        total_bytes=st.f_blocks * st.f_frsize,
    )


def read_disk_usage(mount: str) -> DiskUsage:
    return disk_usage_from_statvfs(mount, os.statvfs(mount))
