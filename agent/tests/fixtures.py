"""Helpers to build fake /proc, /etc and cgroup trees for tests."""

from pathlib import Path


def write_tree(root: Path, files: dict[str, str]) -> Path:
    for relative, content in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    return root
