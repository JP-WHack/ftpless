from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    import tomllib
except ImportError:
    try:
        import tomli as tomllib
    except ImportError:
        tomllib = None

APP_NAME = "ftpless"
IS_WINDOWS = os.name == "nt"
METHODS = ("auto", "rsync", "scp")
METHOD_LABELS = {"auto": "AUTO (rsync優先)", "rsync": "rsync", "scp": "scp"}
REMOTE_HISTORY_MAX = 10


@dataclass(frozen=True)
class Preset:
    label: str
    port: int
    host_hint: str = ""
    docroot_hint: str = ""


PRESETS: list[Preset] = [
    Preset("一般的な SSH サーバー / VPS / クラウド", 22, "example.com や IP アドレス", ""),
    Preset("ConoHa WING", 8022, "wwwNNNN.conoha.ne.jp", "public_html/<ドメイン>/"),
    Preset("エックスサーバー (Xserver)", 10022, "svNNNN.xserver.jp", "<ドメイン>/public_html/"),
    Preset("さくらのレンタルサーバ", 22, "<アカウント名>.sakura.ne.jp", "www/"),
    Preset("ロリポップ！", 2222, "ssh.lolipop.jp", "web/"),
    Preset("SiteGround", 18765, "ssh.<ドメイン> または サーバーの IP", "www/<ドメイン>/public_html/"),
    Preset("Hostinger", 65002, "サーバーの IP アドレス", "domains/<ドメイン>/public_html/"),
]


class ConfigError(Exception):
    pass


def config_dir() -> Path:
    env = os.environ.get("FTPLESS_CONFIG_DIR")
    if env:
        return Path(env).expanduser()
    if IS_WINDOWS:
        base = os.environ.get("APPDATA")
        if base:
            return Path(base) / APP_NAME
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        return Path(xdg).expanduser() / APP_NAME
    return Path.home() / ".config" / APP_NAME


def config_path() -> Path:
    return config_dir() / "config.toml"


def history_path() -> Path:
    return config_dir() / "history.jsonl"


def logs_dir() -> Path:
    return config_dir() / "logs"


def default_identity_file() -> str:
    for name in ("id_ed25519", "id_ecdsa", "id_rsa"):
        p = Path.home() / ".ssh" / name
        if p.is_file():
            return str(p)
    return ""


@dataclass
class Config:
    host: str = ""
    port: int = 22
    user: str = ""
    identity_file: str = ""
    local_dir: str = ""
    remote_dir: str = ""
    default_remote_dir: str = ""
    remote_base: str = ""
    method: str = "auto"
    last_local_dir: str = ""
    last_remote_dir: str = ""
    remote_history: list[str] = field(default_factory=list)

    STATE_KEYS = ("last_local_dir", "last_remote_dir", "remote_history")

    def missing(self) -> list[str]:
        labels = {
            "host": "接続先ホスト",
            "user": "SSHユーザー名",
            "remote_dir": "アップロード先",
            "local_dir": "ローカルフォルダ（転送元）",
        }
        return [label for key, label in labels.items() if not getattr(self, key)]

    @property
    def effective_remote_base(self) -> str:
        return self.remote_base.rstrip("/") + "/" if self.remote_base else ""

    def remember_remote(self, remote_dir: str) -> None:
        self.last_remote_dir = remote_dir
        hist = [d for d in self.remote_history if d != remote_dir]
        self.remote_history = ([remote_dir] + hist)[:REMOTE_HISTORY_MAX]

    def copy_state_from(self, other: "Config") -> None:
        for key in self.STATE_KEYS:
            value = getattr(other, key)
            setattr(self, key, list(value) if isinstance(value, list) else value)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Config":
        cfg = cls()
        section = data.get("default", {}) or {}
        state = data.get("state", {}) or {}
        for key in ("host", "user", "identity_file", "local_dir", "remote_dir", "default_remote_dir", "remote_base"):
            value = section.get(key)
            if isinstance(value, str):
                setattr(cfg, key, value.strip())
        port = section.get("port")
        try:
            port_int = int(port) if port is not None else 22
            cfg.port = port_int if 1 <= port_int <= 65535 else 22
        except (TypeError, ValueError):
            cfg.port = 22
        method = str(section.get("method", "auto")).lower()
        cfg.method = method if method in METHODS else "auto"
        if not cfg.default_remote_dir:
            cfg.default_remote_dir = cfg.remote_dir
        for key in ("last_local_dir", "last_remote_dir"):
            value = state.get(key)
            if isinstance(value, str):
                setattr(cfg, key, value)
        hist = state.get("remote_history", [])
        if isinstance(hist, list):
            cfg.remote_history = [h for h in hist if isinstance(h, str)][:REMOTE_HISTORY_MAX]
        return cfg

    def to_toml(self) -> str:
        def s(value: str) -> str:
            return json.dumps(value, ensure_ascii=False)

        lines = [
            "# ftpless 設定ファイル",
            "# 秘密鍵の内容は保存せず、ファイルのパスのみを記録しています。",
            "",
            "[default]",
            f"host = {s(self.host)}",
            f"port = {int(self.port)}",
            f"user = {s(self.user)}",
            "# 空なら ssh-agent / ~/.ssh の既定の鍵を使用",
            f"identity_file = {s(self.identity_file)}",
            f"local_dir = {s(self.local_dir)}",
            f"remote_dir = {s(self.remote_dir)}",
            f"default_remote_dir = {s(self.default_remote_dir)}",
            "# アップロード先として指定できる範囲（このフォルダ以下のみ）。空ならサーバーのホームを自動検出",
            f"remote_base = {s(self.remote_base)}",
            f"method = {s(self.method)}",
            "",
            "# 前回使用したフォルダ・アップロード先（自動で更新されます）",
            "[state]",
            f"last_local_dir = {s(self.last_local_dir)}",
            f"last_remote_dir = {s(self.last_remote_dir)}",
            "remote_history = [" + ", ".join(s(h) for h in self.remote_history) + "]",
            "",
        ]
        return "\n".join(lines)


def parse_toml_subset(text: str) -> dict[str, Any]:
    data: dict[str, Any] = {}
    table = data
    decoder = json.JSONDecoder()
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("["):
            end = line.find("]")
            if end < 0 or line[end + 1:].strip()[:1] not in ("", "#"):
                raise ValueError(f"{n} 行目: テーブル名の書式が正しくありません")
            table = data.setdefault(line[1:end].strip(), {})
            continue
        key, sep, value = line.partition("=")
        if not sep or not key.strip():
            raise ValueError(f"{n} 行目: key = value の形式ではありません")
        value = value.strip()
        try:
            parsed, idx = decoder.raw_decode(value)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{n} 行目: 値を読み取れません ({exc.msg})") from exc
        rest = value[idx:].strip()
        if rest and not rest.startswith("#"):
            raise ValueError(f"{n} 行目: 値の後ろに余分な文字があります")
        table[key.strip().strip('"')] = parsed
    return data


def load(path: Path | None = None) -> tuple[Config, bool]:
    path = path or config_path()
    if not path.exists():
        return Config(), False
    try:
        text = path.read_text(encoding="utf-8")
        if tomllib is not None:
            data = tomllib.loads(text)
        else:
            data = parse_toml_subset(text)
    except (OSError, ValueError) as exc:
        raise ConfigError(f"設定ファイルを読み込めません: {path}\n  {exc}") from exc
    return Config.from_dict(data), True


def save(cfg: Config, path: Path | None = None) -> Path:
    path = path or config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path.parent, 0o700)
    except OSError:
        pass
    fd, tmp = tempfile.mkstemp(prefix=".config-", suffix=".toml", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(cfg.to_toml())
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return path


def save_state(cfg: Config, path: Path | None = None) -> None:
    path = path or config_path()
    try:
        disk, exists = load(path)
    except ConfigError:
        return
    if not exists:
        return
    disk.copy_state_from(cfg)
    save(disk, path)
