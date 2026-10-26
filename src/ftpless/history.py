from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from . import config

KEY_PLACEHOLDER = "<秘密鍵ファイル>"


def redact(cmd: list[str], identity_path: str) -> list[str]:
    if not identity_path:
        return list(cmd)
    return [part.replace(identity_path, KEY_PLACEHOLDER) for part in cmd]


def write_log(kind: str, cmd: list[str], identity_path: str, result_label: str,
              returncode: int | None, stdout: str, stderr: str, elapsed: float) -> Path:
    d = config.logs_dir()
    d.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    path = d / f"{now:%Y%m%d-%H%M%S}-{kind}.log"
    n = 1
    while path.exists():
        path = d / f"{now:%Y%m%d-%H%M%S}-{kind}-{n}.log"
        n += 1
    safe_cmd = " ".join(redact(cmd, identity_path))
    body = [
        f"日時: {now:%Y-%m-%d %H:%M:%S}",
        f"種別: {kind}",
        f"結果: {result_label} (終了コード {returncode})",
        f"所要時間: {elapsed:.1f} 秒",
        f"コマンド: {safe_cmd}",
        "",
        "---- 標準出力 ----",
        stdout.replace(identity_path, KEY_PLACEHOLDER) if identity_path else stdout,
        "---- エラー出力 ----",
        stderr.replace(identity_path, KEY_PLACEHOLDER) if identity_path else stderr,
    ]
    path.write_text("\n".join(body), encoding="utf-8")
    return path


def append(entry: dict) -> None:
    path = config.history_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {"time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), **entry}
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def read(limit: int = 20) -> list[dict]:
    path = config.history_path()
    if not path.exists():
        return []
    entries = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return entries[-limit:]


def latest_log() -> Path | None:
    d = config.logs_dir()
    if not d.exists():
        return None
    logs = sorted(d.glob("*.log"), key=lambda p: p.stat().st_mtime)
    return logs[-1] if logs else None
