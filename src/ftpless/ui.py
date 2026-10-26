from __future__ import annotations

import os
import sys
from typing import Callable, Iterable, TextIO

try:
    from rich.console import Console

    HAS_RICH = True
except ImportError:
    Console = None
    HAS_RICH = False

WIDTH = 52
LINE = "=" * WIDTH
SUBLINE = "-" * WIDTH


def display_width(text: str) -> int:
    import unicodedata

    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in text)


def is_interactive() -> bool:
    try:
        return sys.stdin.isatty()
    except (AttributeError, ValueError):
        return False


class UI:
    def __init__(self, plain: bool = False, input_func: Callable[[str], str] | None = None,
                 out: TextIO | None = None, clear_screen: bool = True):
        self.out = out or sys.stdout
        self.clear_screen = clear_screen
        self._input = input_func or input
        self.plain = plain or not HAS_RICH
        self.console = None
        if not self.plain:
            self.console = Console(file=self.out, highlight=False, soft_wrap=True)

    def _emit(self, text: str = "", style: str | None = None) -> None:
        if self.console is not None:
            self.console.print(text, style=style, markup=False, highlight=False)
        else:
            print(text, file=self.out, flush=True)

    def print(self, text: str = "") -> None:
        self._emit(text)

    def banner(self, text: str) -> None:
        pad = max(0, (WIDTH - display_width(text)) // 2)
        self._emit(LINE, "cyan")
        self._emit(" " * pad + text, "bold cyan")
        self._emit(LINE, "cyan")

    def title(self, text: str) -> None:
        self._emit(LINE, "cyan")
        self._emit(f" {text}", "bold cyan")
        self._emit(LINE, "cyan")
        self._emit()

    def section(self, text: str) -> None:
        self._emit(SUBLINE, "cyan")
        self._emit(f" {text}", "bold")
        self._emit(SUBLINE, "cyan")

    def info(self, text: str) -> None:
        for line in str(text).splitlines() or [""]:
            self._emit(f" {line}")

    def kv(self, label: str, value: str) -> None:
        self._emit(f" {label}：", "bold")
        self._emit(f" {value}")
        self._emit()

    def ok(self, text: str) -> None:
        self._emit(f" [OK]   {text}", "green")

    def ng(self, text: str) -> None:
        self._emit(f" [NG]   {text}", "bold red")

    def caution(self, text: str) -> None:
        self._emit(f" [注意] {text}", "yellow")

    def warn(self, text: str) -> None:
        for line in str(text).splitlines():
            self._emit(f" {line}", "yellow")

    def error(self, text: str) -> None:
        for line in str(text).splitlines():
            self._emit(f" {line}", "bold red")

    def success(self, text: str) -> None:
        self._emit(f" {text}", "bold green")

    def menu(self, items: Iterable[tuple[str, str]]) -> None:
        for key, label in items:
            self._emit(f" {key}. {label}")
        self._emit()

    def clear(self) -> None:
        if not self.clear_screen:
            return
        try:
            tty = self.out.isatty()
        except (AttributeError, ValueError):
            tty = False
        if tty and os.environ.get("TERM", "") != "dumb":
            self.out.write("\033[2J\033[H")
            self.out.flush()

    def ask(self, prompt: str) -> str:
        try:
            self.out.flush()
        except (AttributeError, ValueError):
            pass
        return self._input(prompt).strip()

    def choose(self, prompt: str, valid: Iterable[str]) -> str:
        valid = [v for v in valid]
        while True:
            ans = self.ask(prompt)
            if ans in valid:
                return ans
            self.warn(f"{' / '.join(valid)} のいずれかを入力してください。")

    def confirm(self, question: str, default: bool = False) -> bool:
        suffix = "(Y/n)" if default else "(y/N)"
        while True:
            ans = self.ask(f" {question} {suffix} > ").lower()
            if not ans:
                return default
            if ans in ("y", "yes", "はい"):
                return True
            if ans in ("n", "no", "いいえ"):
                return False
            self.warn("y または n を入力してください。")

    def pause(self, message: str = "Enterキーを押すとメインメニューに戻ります") -> None:
        self._emit()
        self.ask(f" {message} ")
