from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import IO

from .ssh import Target, scp_options, ssh_e_string


@dataclass
class Plan:
    source: Path
    remote_dir: str
    method: str
    target: Target

    @property
    def is_dir(self) -> bool:
        return self.source.is_dir()

    @property
    def source_arg(self) -> str:
        s = str(self.source)
        return s.rstrip("/") + "/" if self.is_dir else s

    @property
    def remote_arg(self) -> str:
        return f"{self.target.dest}:{self.remote_dir}"

    def key(self) -> tuple:
        t = self.target
        return (str(self.source), self.remote_dir, self.method, t.host, t.user, t.port)


def resolve_method(pref: str, local_rsync: bool, remote_rsync: bool) -> tuple[str | None, str]:
    if pref == "scp":
        return "scp", ""
    if local_rsync and remote_rsync:
        return "rsync", ""
    if not local_rsync and not remote_rsync:
        reason = "この端末とサーバーの両方で rsync が使えません。"
    elif not local_rsync:
        reason = "この端末で rsync が使えません（Windows では scp を使ってください。WSL なら rsync を使えます）。"
    else:
        reason = "サーバー側で rsync コマンドが見つかりません。"
    return None, reason


def build_rsync_cmd(
    plan: Plan,
    dry_run: bool,
    version: tuple[int, int, int] | None = None,
    rsync_path: str = "rsync",
) -> list[str]:
    cmd = [rsync_path, "-rlpt"]
    if dry_run:
        cmd += ["-n", "-v"]
    elif version and version >= (3, 1, 0):
        cmd += ["--info=progress2"]
    else:
        cmd += ["-v", "--progress"]
    cmd += ["-e", ssh_e_string(plan.target), plan.source_arg, plan.remote_arg]
    assert "--delete" not in cmd
    return cmd


def scp_sources(source: Path) -> list[str]:
    if source.is_file():
        return [str(source)]
    return [str(p) for p in sorted(source.iterdir(), key=lambda p: p.name)]


def scp_legacy() -> bool:
    return os.environ.get("FTPLESS_SCP_LEGACY", "").lower() in ("1", "true", "yes")


def build_scp_cmd(plan: Plan) -> list[str] | None:
    sources = scp_sources(plan.source)
    if not sources:
        return None
    legacy = ["-O"] if scp_legacy() else []
    return ["scp", *legacy, "-r", "-p", *scp_options(plan.target), *sources, plan.remote_arg]


_DRY_RUN_SKIP_PREFIXES = (
    "sending incremental file list", "building file list", "sent ", "total size",
    "Transfer starting", "created directory",
)


def parse_rsync_dry_run(stdout: str) -> list[str]:
    items = []
    for line in stdout.splitlines():
        s = line.strip()
        if not s or s == "./" or s.startswith(_DRY_RUN_SKIP_PREFIXES):
            continue
        if "(DRY RUN)" in s:
            continue
        items.append(s)
    return items


@dataclass
class RunResult:
    returncode: int | None
    stdout: str
    stderr: str
    interrupted: bool
    elapsed: float

    @property
    def ok(self) -> bool:
        return not self.interrupted and self.returncode == 0


def _pump(stream: IO[bytes], sink: list[str], echo: IO[str] | None) -> None:
    for raw in iter(stream.readline, b""):
        text = raw.decode("utf-8", "replace")
        sink.append(text)
        if echo is not None:
            echo.write(text)
            echo.flush()


def _terminate(proc: subprocess.Popen) -> None:
    steps = ((None, 3), (proc.terminate, 5), (proc.kill, 5))
    for action, timeout in steps:
        try:
            if action is not None:
                action()
            proc.wait(timeout=timeout)
            return
        except subprocess.TimeoutExpired:
            continue
        except KeyboardInterrupt:
            continue
        except ProcessLookupError:
            return


def run_process(
    cmd: list[str],
    capture_stdout: bool = False,
    echo_stdout: bool = True,
    err_echo: IO[str] | None = None,
    out_echo: IO[str] | None = None,
) -> RunResult:
    err_echo = err_echo if err_echo is not None else sys.stderr
    out_echo = out_echo if out_echo is not None else sys.stdout
    start = time.monotonic()
    try:
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE if capture_stdout else None,
            stderr=subprocess.PIPE,
        )
    except FileNotFoundError:
        return RunResult(127, "", f"{cmd[0]}: command not found\n", False, 0.0)

    out_buf: list[str] = []
    err_buf: list[str] = []
    threads = [threading.Thread(target=_pump, args=(proc.stderr, err_buf, err_echo), daemon=True)]
    if capture_stdout:
        threads.append(
            threading.Thread(
                target=_pump, args=(proc.stdout, out_buf, out_echo if echo_stdout else None), daemon=True
            )
        )
    for th in threads:
        th.start()

    interrupted = False
    try:
        proc.wait()
    except KeyboardInterrupt:
        interrupted = True
        _terminate(proc)
    for th in threads:
        th.join(timeout=5)
    return RunResult(proc.returncode, "".join(out_buf), "".join(err_buf), interrupted, time.monotonic() - start)
