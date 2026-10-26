from __future__ import annotations

import os
import re
import shlex
import shutil
import stat
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .paths import normalize_remote_dir

CONNECT_TIMEOUT = 15
IS_WINDOWS = os.name == "nt"


@dataclass(frozen=True)
class Target:
    host: str
    port: int
    user: str
    identity_file: str

    @classmethod
    def from_config(cls, cfg) -> "Target":
        return cls(cfg.host, int(cfg.port), cfg.user, cfg.identity_file)

    @property
    def dest(self) -> str:
        return f"{self.user}@{self.host}"

    @property
    def display(self) -> str:
        return f"{self.user}@{self.host}:{self.port}"

    @property
    def identity_path(self) -> str:
        return str(Path(self.identity_file).expanduser()) if self.identity_file else ""


def common_options(t: Target) -> list[str]:
    opts: list[str] = []
    if t.identity_file:
        opts += ["-i", t.identity_path, "-o", "IdentitiesOnly=yes"]
    opts += [
        "-o", "PreferredAuthentications=publickey",
        "-o", f"ConnectTimeout={CONNECT_TIMEOUT}",
        "-o", "ServerAliveInterval=15",
        "-o", "ServerAliveCountMax=4",
    ]
    return opts


def ssh_command(t: Target, remote_cmd: str | None = None) -> list[str]:
    cmd = ["ssh", "-p", str(t.port), *common_options(t), t.dest]
    if remote_cmd:
        cmd.append(remote_cmd)
    return cmd


def ssh_e_string(t: Target) -> str:
    return shlex.join(["ssh", "-p", str(t.port), *common_options(t)])


def scp_options(t: Target) -> list[str]:
    return ["-P", str(t.port), *common_options(t)]


@dataclass
class KeyCheck:
    path: Path
    exists: bool
    is_file: bool
    mode: int | None

    @property
    def too_open(self) -> bool:
        return not IS_WINDOWS and self.mode is not None and bool(self.mode & 0o077)

    @property
    def mode_str(self) -> str:
        return f"{self.mode:03o}" if self.mode is not None else "-"


def check_key(path_str: str) -> KeyCheck:
    p = Path(path_str).expanduser()
    if not p.exists():
        return KeyCheck(p, False, False, None)
    st = p.stat()
    return KeyCheck(p, True, p.is_file(), stat.S_IMODE(st.st_mode))


def fix_command(path: Path) -> str:
    if IS_WINDOWS:
        return f'icacls "{path}" /inheritance:r /grant:r "{os.environ.get("USERNAME", "<ユーザー名>")}:R"'
    return f"chmod 600 {shlex.quote(str(path))}"


def fix_key_permissions(path: Path) -> None:
    if IS_WINDOWS:
        user = os.environ.get("USERNAME", "")
        cp = subprocess.run(
            ["icacls", str(path), "/inheritance:r", "/grant:r", f"{user}:R"],
            capture_output=True, text=True, errors="replace",
        )
        if cp.returncode != 0:
            raise OSError(cp.stderr.strip() or cp.stdout.strip() or "icacls failed")
        return
    os.chmod(path, 0o600)


def local_tool(name: str) -> str | None:
    return shutil.which(name)


def local_rsync() -> str | None:
    if IS_WINDOWS:
        return None
    return local_tool("rsync")


def rsync_version(rsync_path: str = "rsync") -> tuple[tuple[int, int, int] | None, str]:
    try:
        out = subprocess.run(
            [rsync_path, "--version"], capture_output=True, text=True, timeout=10
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None, ""
    first = out.strip().splitlines()[0] if out.strip() else ""
    m = re.search(r"version\s+(\d+)\.(\d+)\.(\d+)", out)
    ver = (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None
    label = "openrsync" if "openrsync" in out else first
    return ver, label


@dataclass
class Probe:
    ok: bool
    returncode: int | None
    stderr: str
    dir_exists: bool = False
    writable: bool = False
    remote_rsync: bool = False
    home: str = ""


def build_probe_script(remote_dir: str) -> str:
    d = shlex.quote(remote_dir)
    return (
        f"d={d}; "
        'if [ -d "$d" ]; then echo CD_DIR=1; else echo CD_DIR=0; fi; '
        'if [ -d "$d" ] && [ -w "$d" ]; then echo CD_WRITE=1; else echo CD_WRITE=0; fi; '
        "if command -v rsync >/dev/null 2>&1; then echo CD_RSYNC=1; else echo CD_RSYNC=0; fi; "
        "printf 'CD_HOME=%s\\n' \"$HOME\"; "
        "echo CD_END"
    )


def parse_probe(stdout: str) -> dict | None:
    values: dict[str, str] = {}
    ended = False
    for line in stdout.splitlines():
        line = line.strip()
        if line == "CD_END":
            ended = True
        elif line.startswith("CD_") and "=" in line:
            key, _, val = line.partition("=")
            values[key] = val
    if not ended:
        return None
    return {
        "dir_exists": values.get("CD_DIR") == "1",
        "writable": values.get("CD_WRITE") == "1",
        "remote_rsync": values.get("CD_RSYNC") == "1",
        "home": normalize_home(values.get("CD_HOME", "")),
    }


def normalize_home(raw: str) -> str:
    try:
        return normalize_remote_dir(raw)
    except ValueError:
        return ""


def run_remote(t: Target, remote_cmd: str, timeout: int = 300) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            ssh_command(t, remote_cmd),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except FileNotFoundError:
        return subprocess.CompletedProcess([], 127, "", "ssh: command not found")
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess([], 255, "", "ssh: Connection timed out (応答がありません)")


def probe(t: Target, remote_dir: str) -> Probe:
    cp = run_remote(t, build_probe_script(remote_dir))
    parsed = parse_probe(cp.stdout or "") if cp.returncode == 0 else None
    if parsed is None:
        return Probe(False, cp.returncode, cp.stderr or "")
    return Probe(True, cp.returncode, cp.stderr or "", **parsed)


def detect_home(t: Target) -> tuple[str, subprocess.CompletedProcess]:
    cp = run_remote(t, build_probe_script("/"))
    parsed = parse_probe(cp.stdout or "") if cp.returncode == 0 else None
    return (parsed["home"] if parsed else ""), cp


def build_list_dirs_script(base: str) -> str:
    return (
        f"cd {shlex.quote(base)} || exit 3; "
        "find . -mindepth 1 -type d 2>/dev/null | LC_ALL=C sort; "
        "echo CD_END"
    )


def parse_dir_list(stdout: str) -> list[str] | None:
    dirs: list[str] = []
    ended = False
    for line in stdout.splitlines():
        if line.strip() == "CD_END":
            ended = True
            continue
        if line.startswith("./") and len(line) > 2:
            dirs.append(line[2:].rstrip("/"))
    if not ended:
        return None
    return sorted(set(dirs))


def list_remote_dirs(t: Target, base: str) -> tuple[list[str] | None, subprocess.CompletedProcess]:
    cp = run_remote(t, build_list_dirs_script(base))
    dirs = parse_dir_list(cp.stdout or "") if cp.returncode == 0 else None
    return dirs, cp


def make_remote_dir(t: Target, remote_dir: str) -> subprocess.CompletedProcess:
    return run_remote(t, f"mkdir -p -- {shlex.quote(remote_dir)}")
