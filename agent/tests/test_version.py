from packaging.version import Version

import openops_agent


def test_version_is_pep440() -> None:
    assert Version(openops_agent.__version__) == Version("0.1.0.dev0")
