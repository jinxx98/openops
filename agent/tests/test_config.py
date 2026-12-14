from pathlib import Path

import pytest

from openops_agent.config import AgentConfig, CheckConfig, ConfigError, load_config

KEY = "oo_" + "k" * 43

FILE = f"""
[agent]
backend_url = "https://openops.example.com"
api_key = "{KEY}"
interval_s = 30
mounts = ["/", "/data"]

[[checks]]
name = "web"
kind = "http"
target = "http://127.0.0.1/"

[[checks]]
name = "nginx"
kind = "process"
target = "nginx"
"""


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "agent.toml"
    path.write_text(text)
    return path


def test_load_from_file(tmp_path: Path) -> None:
    config = load_config(write(tmp_path, FILE), {})
    assert config.backend_url == "https://openops.example.com"
    assert config.api_key == KEY
    assert config.interval_s == 30
    assert config.mounts == ("/", "/data")
    assert config.checks == (
        CheckConfig(name="web", kind="http", target="http://127.0.0.1/"),
        CheckConfig(name="nginx", kind="process", target="nginx"),
    )
    assert config.buffer_size == 240 and config.batch_size == 100


def test_env_overrides_file(tmp_path: Path) -> None:
    env = {
        "OPENOPS_BACKEND_URL": "https://other.example.com",
        "OPENOPS_INTERVAL_S": "10",
        "OPENOPS_MOUNTS": "/,/srv",
    }
    config = load_config(write(tmp_path, FILE), env)
    assert config.backend_url == "https://other.example.com"
    assert config.interval_s == 10
    assert config.mounts == ("/", "/srv")


def test_key_from_file(tmp_path: Path) -> None:
    key_file = tmp_path / "key"
    key_file.write_text(KEY + "\n")
    env = {"OPENOPS_BACKEND_URL": "https://x.example.com", "OPENOPS_API_KEY_FILE": str(key_file)}
    assert load_config(None, env).api_key == KEY


def test_missing_key_is_error() -> None:
    with pytest.raises(ConfigError, match="api_key"):
        load_config(None, {"OPENOPS_BACKEND_URL": "https://x.example.com"})


@pytest.mark.parametrize(
    ("text", "field"),
    [
        ('backend_url = "ftp://x"', "backend_url"),
        ("interval_s = 0.5", "interval_s"),
        ("buffer_size = 0", "buffer_size"),
        ('[[checks]]\nname = "a"\nkind = "ping"\ntarget = "x"', "kind"),
        (
            '[[checks]]\nname = "a"\nkind = "tcp"\ntarget = "x:1"\n[[checks]]\nname = "a"\nkind = "tcp"\ntarget = "y:1"',
            "duplicate",
        ),
        ('[[checks]]\nname = "a"\nkind = "tcp"\ntarget = "no-port"', "host:port"),
    ],
)
def test_invalid_values_are_errors(tmp_path: Path, text: str, field: str) -> None:
    url = "" if "backend_url" in text else 'backend_url = "https://x.example.com"\n'
    agent = f'[agent]\n{url}api_key = "{KEY}"\n'
    body = agent + text if text.startswith("[[checks]]") else agent + text + "\n"
    with pytest.raises(ConfigError, match=field):
        load_config(write(tmp_path, body), {})


def test_repr_masks_key(tmp_path: Path) -> None:
    config = load_config(write(tmp_path, FILE), {})
    assert KEY not in repr(config)
    assert "oo_…" in repr(config)


def remote_http(tmp_path: Path, url: str, extra: str = "") -> AgentConfig:
    return load_config(
        write(tmp_path, f'[agent]\nbackend_url = "{url}"\napi_key = "{KEY}"\n{extra}'), {}
    )


def test_remote_http_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="https"):
        remote_http(tmp_path, "http://openops.example.com")


@pytest.mark.parametrize(
    "url",
    ["http://localhost:8000", "http://127.0.0.1:8000", "http://127.9.9.9", "http://[::1]:8000"],
)
def test_loopback_http_is_allowed(tmp_path: Path, url: str) -> None:
    assert remote_http(tmp_path, url).backend_url == url


def test_remote_http_allowed_with_explicit_flag(tmp_path: Path) -> None:
    config = remote_http(tmp_path, "http://backend:8000", "allow_insecure_http = true\n")
    assert config.allow_insecure_http


def test_https_always_allowed(tmp_path: Path) -> None:
    assert remote_http(tmp_path, "https://10.0.0.5").backend_url == "https://10.0.0.5"


def test_env_key_overrides_key_file_from_toml(tmp_path: Path) -> None:
    old = tmp_path / "old-key"
    old.write_text("oo_old\n")
    path = write(
        tmp_path, f'[agent]\nbackend_url = "https://x.example.com"\napi_key_file = "{old}"\n'
    )
    assert load_config(path, {"OPENOPS_API_KEY": KEY}).api_key == KEY


def test_insecure_flag_must_be_boolean(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="allow_insecure_http"):
        remote_http(tmp_path, "http://backend:8000", 'allow_insecure_http = "false"\n')


AGENT = f'[agent]\nbackend_url = "https://x.example.com"\napi_key = "{KEY}"\n'


@pytest.mark.parametrize(
    ("extra", "field"),
    [
        ("read_timeout_s = 0\n", "read_timeout_s"),
        ('read_timeout_s = "soon"\n', "read_timeout_s"),
        ('mounts = "/"\n', "mounts"),
        ("mounts = [" + ", ".join(f'"/m{i}"' for i in range(33)) + "]\n", "mounts"),
        ('[checks]\nname = "a"\n', "checks"),
        ('[[checks]]\nname = "' + "n" * 65 + '"\nkind = "tcp"\ntarget = "h:1"\n', "name"),
        ('[[checks]]\nname = "a"\nkind = "tcp"\ntarget = "h:1"\ntimeout_s = "x"\n', "timeout_s"),
        (
            "".join(
                f'[[checks]]\nname = "c{i}"\nkind = "tcp"\ntarget = "h:1"\n' for i in range(33)
            ),
            "32 checks",
        ),
    ],
)
def test_values_the_backend_would_reject_are_config_errors(
    tmp_path: Path, extra: str, field: str
) -> None:
    with pytest.raises(ConfigError, match=field):
        load_config(write(tmp_path, AGENT + extra), {})


def test_interval_above_one_hour_is_a_config_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="interval_s"):
        load_config(write(tmp_path, AGENT + "interval_s = 3601\n"), {})
