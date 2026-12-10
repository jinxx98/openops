import io

import pytest

from openops.admin import main
from openops.core.passwords import verify_password


def test_hash_password_from_stdin(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("s3cret-pass\n"))
    assert main(["hash-password", "--stdin"]) == 0
    out = capsys.readouterr()
    hashed = out.out.strip()
    assert verify_password(hashed, "s3cret-pass")
    assert "s3cret-pass" not in out.out + out.err


def test_empty_password_rejected(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("\n"))
    assert main(["hash-password", "--stdin"]) == 1
    assert "empty" in capsys.readouterr().err
