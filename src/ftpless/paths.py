from __future__ import annotations

import os
import posixpath
import re
import shlex
from pathlib import Path

IS_WINDOWS = os.name == "nt"

_UNSAFE_REMOTE = re.compile(r"[\s'\"`$;&|<>*?()\[\]{}!#\\]")


def normalize_remote_dir(raw: str) -> str:
    s = (raw or "").strip()
    if not s:
        raise ValueError("パスが入力されていません。")
    if s.startswith("~"):
        raise ValueError("リモートパスは /home/... のような絶対パスで入力してください（~ は使えません）。")
    if not s.startswith("/"):
        raise ValueError("リモートパスは / で始まる絶対パスで入力してください。")
    if _UNSAFE_REMOTE.search(s):
        raise ValueError("空白や記号（' \" ` $ ; & | < > * ? ( ) など）を含むパスは指定できません。")
    norm = posixpath.normpath(s)
    norm = "/" + norm.lstrip("/")
    if norm == "/":
        raise ValueError("ルートディレクトリ (/) は指定できません。")
    return norm.rstrip("/") + "/"


def is_selectable_name(rel: str) -> bool:
    return not _UNSAFE_REMOTE.search(rel)


def is_under(path: str, base: str) -> bool:
    if not base:
        return True
    b = base.rstrip("/") + "/"
    p = path.rstrip("/") + "/"
    return p.startswith(b)


def resolve_remote_input(raw: str, base: str) -> str:
    s = (raw or "").strip()
    if s and base and not s.startswith(("/", "~")):
        s = base.rstrip("/") + "/" + s
    norm = normalize_remote_dir(s)
    if base and not is_under(norm, base):
        raise ValueError(f"アップロード先は {base} 以下で指定してください。")
    return norm


def parse_local_input(raw: str) -> str:
    s = (raw or "").strip()
    if not s:
        return ""
    if IS_WINDOWS:
        if s.startswith("& "):
            s = s[2:].strip()
        if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
            s = s[1:-1]
        return s
    if s[0] in "'\"" or "\\" in s:
        try:
            parts = shlex.split(s)
        except ValueError:
            parts = []
        if len(parts) == 1:
            return parts[0]
    return s


def resolve_local(raw: str, allow_relative: bool = False) -> Path:
    text = parse_local_input(raw)
    if not text:
        raise ValueError("パスが入力されていません。")
    p = Path(text).expanduser()
    if not p.is_absolute():
        if not allow_relative:
            example = "C:\\ や ~" if IS_WINDOWS else "/ や ~"
            raise ValueError(f"絶対パス（{example} で始まるパス）で入力してください。")
        p = Path.cwd() / p
    p = Path(os.path.normpath(str(p)))
    if not p.exists():
        raise FileNotFoundError(f"見つかりません: {p}")
    if not (p.is_file() or p.is_dir()):
        raise ValueError(f"通常のファイルまたはフォルダではありません: {p}")
    return p


def list_local_files(path: Path) -> list[tuple[str, int]]:
    if path.is_file():
        return [(path.name, path.stat().st_size)]
    result: list[tuple[str, int]] = []
    for root, dirs, files in os.walk(path):
        dirs.sort()
        for name in sorted(files):
            full = Path(root) / name
            try:
                size = full.lstat().st_size
            except OSError:
                size = 0
            result.append((full.relative_to(path).as_posix(), size))
    return result


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def display_local(path: str | Path) -> str:
    p = Path(path).expanduser()
    s = str(p)
    if p.is_dir() and not s.endswith(os.sep):
        s += os.sep
    return s
