import tomllib
from pathlib import Path

from packaging.version import Version

import openops_agent

PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"


def test_version_is_pep440_and_matches_pyproject() -> None:
    declared = tomllib.loads(PYPROJECT.read_text())["project"]["version"]
    assert Version(openops_agent.__version__) == Version(declared)
