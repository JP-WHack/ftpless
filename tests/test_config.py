import os
import stat

import pytest

from ftpless import config
from ftpless.config import Config


def sample():
    return Config(
        host="ssh.example.com", port=2222, user="alice",
        identity_file="/Users/alice/.ssh/id_ed25519",
        local_dir="/Users/alice/Desktop/hi", remote_dir="/home/alice/public_html/x/",
        default_remote_dir="/home/alice/public_html/x/", method="rsync",
    )


def test_roundtrip(isolated_config):
    cfg = sample()
    cfg.remember_remote("/home/alice/a/")
    cfg.last_local_dir = '/Users/alice/デスクトップ/"quoted"'
    path = config.save(cfg)
    loaded, exists = config.load(path)
    assert exists
    assert loaded == cfg
    if os.name != "nt":
        assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    assert path == isolated_config / "config.toml"


def test_missing_file_returns_default():
    cfg, exists = config.load()
    assert not exists
    assert cfg.method == "auto"


def test_invalid_values_fallback(isolated_config):
    isolated_config.mkdir(parents=True)
    (isolated_config / "config.toml").write_text('[default]\nport = "abc"\nmethod = "ftp"\n', encoding="utf-8")
    cfg, _ = config.load()
    assert cfg.port == 22 and cfg.method == "auto"


def test_broken_file_raises(isolated_config):
    isolated_config.mkdir(parents=True)
    (isolated_config / "config.toml").write_text("[default\n", encoding="utf-8")
    with pytest.raises(config.ConfigError):
        config.load()


def test_spec_example_format_is_readable(isolated_config):
    isolated_config.mkdir(parents=True)
    (isolated_config / "config.toml").write_text(
        '[default]\nhost = "ssh.example.com"\nport = 2222\nuser = "alice"\n'
        'identity_file = "/Users/alice/.ssh/id_ed25519"\n'
        'remote_dir = "/home/alice/public_html/example.com/sys/"\nmethod = "auto"\n',
        encoding="utf-8",
    )
    cfg, _ = config.load()
    assert cfg.port == 2222
    assert cfg.default_remote_dir == cfg.remote_dir


def test_save_state_keeps_unsaved_settings_out(isolated_config):
    config.save(sample())
    cfg = sample()
    cfg.host = "changed.example.com"
    cfg.remember_remote("/home/alice/b/")
    config.save_state(cfg)
    disk, _ = config.load()
    assert disk.host == "ssh.example.com"
    assert disk.last_remote_dir == "/home/alice/b/"


def test_remote_history_dedup_and_limit():
    cfg = Config()
    for i in range(15):
        cfg.remember_remote(f"/home/u/{i}/")
    cfg.remember_remote("/home/u/5/")
    assert cfg.remote_history[0] == "/home/u/5/"
    assert len(cfg.remote_history) == config.REMOTE_HISTORY_MAX
    assert len(set(cfg.remote_history)) == len(cfg.remote_history)


def test_default_identity_file(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    assert config.default_identity_file() == ""
    (tmp_path / ".ssh").mkdir()
    (tmp_path / ".ssh" / "id_rsa").write_text("x")
    (tmp_path / ".ssh" / "id_ed25519").write_text("x")
    assert config.default_identity_file() == str(tmp_path / ".ssh" / "id_ed25519")


def test_subset_parser_reads_own_output():
    cfg = sample()
    cfg.remember_remote("/home/alice/a/")
    cfg.last_local_dir = 'C:\\Users\\alice\\"サイト"'
    data = config.parse_toml_subset(cfg.to_toml())
    assert Config.from_dict(data) == cfg


def test_subset_parser_comments_and_errors():
    data = config.parse_toml_subset('[default]\nport = 22   # comment\nmethod = "scp"\n')
    assert data == {"default": {"port": 22, "method": "scp"}}
    for bad in ("[default\n", "port 22\n", "host = 'single'\n", 'host = "a" x\n'):
        with pytest.raises(ValueError):
            config.parse_toml_subset(bad)


def test_presets_have_valid_ports():
    assert config.PRESETS[0].port == 22
    assert all(1 <= p.port <= 65535 and p.label for p in config.PRESETS)


def test_config_dir_env_and_xdg(tmp_path, monkeypatch):
    monkeypatch.delenv("FTPLESS_CONFIG_DIR")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    if not config.IS_WINDOWS:
        assert config.config_dir() == tmp_path / "ftpless"
