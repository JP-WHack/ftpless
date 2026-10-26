from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import __version__, config, errors, history, paths, ssh, transfer
from .config import METHOD_LABELS, PRESETS, Config
from .ui import UI, is_interactive

APP_TITLE = "ftpless SSH Deploy"

MAIN_MENU = [
    ("1", "ファイル・フォルダをアップロード"),
    ("2", "アップロード先を変更"),
    ("3", "ローカルフォルダを選択"),
    ("4", "SSH接続テスト"),
    ("5", "アップロード内容を確認（ドライラン）"),
    ("6", "転送方式の変更（AUTO / rsync / scp）"),
    ("7", "接続設定の確認・変更"),
    ("8", "転送履歴・ログを見る"),
    ("9", "設定を保存"),
    ("0", "終了"),
]

HOST_KEY_NOTE = (
    "初めて接続するサーバーでは、ホスト鍵（フィンガープリント）の確認が表示されます。\n"
    "内容を確認して問題なければ yes と入力してください。"
)

AUTO_BASE_LABEL = "サーバーのホーム（自動検出）"


class App:
    def __init__(self, ui: UI | None = None, batch: bool = False):
        self.ui = ui or UI()
        self.cfg = Config()
        self.config_exists = False
        self.dirty = False
        self.dry_run_keys: set[tuple] = set()
        self.flash: str | None = None
        self.batch = batch
        self.assume_yes = False
        self.make_dirs = False
        self.source_override = ""
        self._home_cache: dict[tuple, str] = {}

    def run(self) -> int:
        try:
            self.cfg, self.config_exists = config.load()
        except config.ConfigError as exc:
            self.ui.error(str(exc))
            self.ui.info("設定ファイルを修正するか、削除してから再度起動してください。")
            return 1

        if not self.config_exists:
            self.ui.clear()
            self.ui.banner(APP_TITLE)
            self.ui.print()
            self.ui.info("設定ファイルが見つからないため、初期設定ウィザードを開始します。")
            try:
                self.wizard(first_run=True)
            except KeyboardInterrupt:
                self.ui.print()
                self.ui.warn("初期設定を中断しました。メニュー「7. 接続設定の確認・変更」からいつでも設定できます。")
                self._safe_pause()
            except EOFError:
                return 0

        handlers = {
            "1": self.menu_upload,
            "2": self.menu_remote,
            "3": self.menu_local,
            "4": self.menu_test,
            "5": self.menu_dry_run,
            "6": self.menu_method,
            "7": self.menu_settings,
            "8": self.menu_history,
            "9": self.menu_save,
        }
        while True:
            self.render_main()
            try:
                choice = self.ui.ask("番号を入力してください > ")
            except EOFError:
                self.ui.print()
                return 0
            except KeyboardInterrupt:
                self.ui.print()
                try:
                    if self._confirm_exit():
                        return 0
                except (KeyboardInterrupt, EOFError):
                    return 0
                continue

            if choice == "0":
                try:
                    if self._confirm_exit():
                        return 0
                except (KeyboardInterrupt, EOFError):
                    return 0
                continue
            handler = handlers.get(choice)
            if handler is None:
                self.flash = "0〜9 の番号を入力してください。"
                continue
            try:
                wants_pause = handler()
            except KeyboardInterrupt:
                self.ui.print()
                self.ui.warn("操作を中断しました（ユーザーによるキャンセル）。")
                wants_pause = True
            except EOFError:
                return 0
            if wants_pause and not self._safe_pause():
                return 0

    def _safe_pause(self) -> bool:
        try:
            self.ui.pause()
        except KeyboardInterrupt:
            self.ui.print()
        except EOFError:
            return False
        return True

    def _confirm_exit(self) -> bool:
        if not self.dirty:
            self.ui.info("終了します。")
            return True
        self.ui.print()
        self.ui.warn("保存されていない設定の変更があります。")
        self.ui.menu([("1", "保存して終了"), ("2", "保存せずに終了"), ("0", "メニューに戻る")])
        c = self.ui.choose("選択 > ", ["1", "2", "0"])
        if c == "1":
            self._save()
            return True
        return c == "2"

    def render_main(self) -> None:
        c = self.cfg
        self.ui.clear()
        self.ui.banner(APP_TITLE)
        self.ui.print()
        self.ui.info("FTPを使わずSSH経由でファイルをアップロードします。")
        self.ui.print()
        self.ui.info(f"接続先 : {c.host or '(未設定)'}")
        self.ui.info(f"SSHユーザー : {c.user or '(未設定)'}")
        self.ui.info(f"ポート : {c.port}")
        self.ui.info(f"転送方式 : {METHOD_LABELS.get(c.method, c.method)}")
        self.ui.info(f"転送元 : {paths.display_local(c.local_dir) if c.local_dir else '(未設定)'}")
        self.ui.info(f"転送先 : {c.remote_dir or '(未設定)'}")
        if self.dirty:
            self.ui.warn("※ 未保存の変更があります（9. 設定を保存）")
        self.ui.print()
        self.ui.section("メニュー")
        self.ui.print()
        self.ui.menu(MAIN_MENU)
        if self.flash:
            self.ui.warn(self.flash)
            self.flash = None

    def _ask_text(self, label: str, default: str = "", allow_empty: bool = False) -> str:
        while True:
            hint = f" [{default}]" if default else ""
            ans = self.ui.ask(f" {label}{hint} > ")
            if not ans:
                ans = default
            if ans or allow_empty:
                return ans
            self.ui.warn("値を入力してください。")

    def _ask_port(self, default: int) -> int:
        while True:
            ans = self.ui.ask(f" ポート番号 [{default}] > ")
            if not ans:
                return default
            if ans.isdigit() and 1 <= int(ans) <= 65535:
                return int(ans)
            self.ui.warn("1〜65535 の数字で入力してください。")

    def _ask_remote(self, label: str, default: str, base: str | None = None) -> str:
        base = self._base() if base is None else base
        while True:
            raw = self._ask_text(label, default)
            try:
                return paths.resolve_remote_input(raw, base)
            except ValueError as exc:
                self.ui.warn(str(exc))

    def _ask_key(self, default: str) -> str:
        self.ui.info("none と入力すると鍵ファイルを指定せず、ssh-agent / ~/.ssh/config / 既定の鍵を使います。")
        while True:
            raw = paths.parse_local_input(self._ask_text("秘密鍵ファイルのパス", default, allow_empty=True))
            if raw.lower() in ("", "none", "-"):
                return ""
            kc = ssh.check_key(raw)
            if not kc.exists:
                self.ui.warn(f"秘密鍵が見つかりません: {kc.path}")
                if self.ui.confirm("このパスのまま設定しますか？", default=False):
                    return raw
                continue
            if not kc.is_file:
                self.ui.warn("ファイルではありません。秘密鍵ファイル（id_ed25519 や .pem など）を指定してください。")
                continue
            self._offer_key_fix(kc)
            return raw

    def _offer_key_fix(self, kc: ssh.KeyCheck) -> bool:
        if not kc.too_open:
            return True
        self.ui.caution(f"秘密鍵の権限が広すぎます（現在 {kc.mode_str}）。ssh は使用を拒否します。")
        self.ui.info("修正するには、ターミナルで次を実行します：")
        self.ui.info(f"   {ssh.fix_command(kc.path)}")
        if self.batch:
            return False
        if self.ui.confirm("今すぐ権限を 600 に変更しますか？", default=True):
            try:
                ssh.fix_key_permissions(kc.path)
            except OSError as exc:
                self.ui.error(f"変更できませんでした: {exc}")
                return False
            self.ui.ok("権限を 600 に変更しました。")
            return True
        return False

    def _show_explanations(self, stderr: str, returncode: int | None, method: str | None = None,
                           interrupted: bool = False) -> None:
        for ex in errors.explain(stderr, returncode, method, interrupted):
            self.ui.print()
            self.ui.error(f"■ {ex.title}")
            self.ui.info(ex.detail)

    def _ready_to_connect(self) -> bool:
        return bool(self.cfg.host and self.cfg.user)

    def _base(self, detect: bool = True) -> str:
        c = self.cfg
        if c.remote_base:
            return c.effective_remote_base
        key = (c.host, c.port, c.user)
        if key in self._home_cache:
            return self._home_cache[key]
        if not detect or not self._ready_to_connect():
            return ""
        self.ui.info(f"サーバー（{c.user}@{c.host}:{c.port}）のホームディレクトリを確認しています...")
        home, cp = ssh.detect_home(ssh.Target.from_config(c))
        if not home:
            self.ui.warn("ホームディレクトリを確認できませんでした。アップロード先は / で始まる絶対パスで指定してください。")
            if cp.returncode not in (0, None):
                self._show_explanations(cp.stderr or "", cp.returncode)
            return ""
        self._home_cache[key] = home
        return home

    def _base_label(self) -> str:
        c = self.cfg
        if c.remote_base:
            return c.effective_remote_base
        cached = self._home_cache.get((c.host, c.port, c.user))
        return f"{cached}（自動検出）" if cached else AUTO_BASE_LABEL

    def wizard(self, first_run: bool = False) -> bool:
        c = self.cfg
        self.ui.print()
        self.ui.title("初期設定ウィザード")
        self.ui.info("Enterキーだけを押すと [ ] 内の値を使用します。")
        self.ui.info("秘密鍵はファイルのパスだけを保存し、中身は保存しません。")
        self.ui.print()

        preset = self._wizard_preset()
        if preset.host_hint:
            self.ui.info(f"ホスト名の例：{preset.host_hint}")
        host = self._ask_text("接続先ホスト名", c.host)
        keep_port = self.config_exists and preset is PRESETS[0]
        port_default = c.port if keep_port else preset.port
        port = self._ask_port(port_default)
        user = self._ask_text("SSHユーザー名", c.user)
        key = self._ask_key(c.identity_file or config.default_identity_file())

        c.host, c.port, c.user, c.identity_file = host, port, user, key
        self.dirty = True

        self.ui.print()
        base = c.effective_remote_base
        if not base and self.ui.confirm("サーバーに接続して、ホームディレクトリを確認しますか？（おすすめ）", default=True):
            self.ui.info(HOST_KEY_NOTE)
            base = self._base()
            if base:
                self.ui.ok(f"ホームディレクトリ: {base}")
        if base:
            self.ui.info(f"アップロード先は {base} 以下で指定します（相対パスでも入力できます）。")
            if preset.docroot_hint:
                self.ui.info(f"このサーバーでの公開フォルダの例：{base}{preset.docroot_hint}")
        else:
            self.ui.info("アップロード先は / で始まる絶対パスで入力してください。")
        remote = self._wizard_remote(c.default_remote_dir or c.remote_dir, base)
        local = self._wizard_local(c.local_dir or "")
        if c.method == "auto" and not ssh.local_rsync():
            c.method = "scp"
            self.ui.info("この端末では rsync を使えないため、転送方式を scp にします（メニュー 6 で変更できます）。")

        self.ui.print()
        self.ui.section("設定内容の確認")
        self.ui.info(f"接続先     : {user}@{host}:{port}")
        self.ui.info(f"秘密鍵     : {key or '(指定なし：ssh-agent / 既定の鍵)'}")
        self.ui.info(f"アップロード先 : {remote or '(未設定)'}")
        self.ui.info(f"ローカルフォルダ : {local or '(未設定)'}")
        self.ui.info(f"転送方式   : {METHOD_LABELS[c.method]}")
        self.ui.print()

        if remote:
            c.remote_dir = c.default_remote_dir = remote
        if local:
            c.local_dir = local
        if self.ui.confirm("この内容で保存しますか？", default=True):
            self._save()
        else:
            self.ui.warn("設定はまだ保存されていません。メニュー「9. 設定を保存」で保存できます。")
        if first_run:
            self.ui.print()
            self.ui.info("次はメニュー「4. SSH接続テスト」で接続を確認することをおすすめします。")
            self._safe_pause()
        return True

    def _wizard_preset(self) -> config.Preset:
        self.ui.info("サーバーの種類を選んでください（ポート番号の既定値とヒントに使います）。")
        items = [(str(i + 1), f"{p.label}（ポート {p.port}）") for i, p in enumerate(PRESETS)]
        self.ui.menu(items)
        while True:
            ans = self.ui.ask(" 番号 [1] > ")
            if not ans:
                return PRESETS[0]
            if ans.isdigit() and 1 <= int(ans) <= len(PRESETS):
                return PRESETS[int(ans) - 1]
            self.ui.warn(f"1〜{len(PRESETS)} の番号を入力してください。")

    def _wizard_remote(self, default: str, base: str) -> str:
        can_browse = bool(base)
        if can_browse:
            self.ui.info("空欄のまま Enter で、サーバーのフォルダ一覧から選べます。")
        while True:
            hint = f" [{default}]" if default else ""
            raw = self.ui.ask(f" アップロード先ディレクトリ{hint} > ") or default
            if not raw:
                if can_browse:
                    picked = self._browse_remote(base)
                    if picked:
                        return picked
                    continue
                if self.ui.confirm("アップロード先をあとで設定しますか？", default=False):
                    return ""
                continue
            try:
                return paths.resolve_remote_input(raw, base)
            except ValueError as exc:
                self.ui.warn(str(exc))

    def _wizard_local(self, default: str) -> str:
        while True:
            raw = self._ask_text("ローカルフォルダ（転送元）", default, allow_empty=True)
            if not raw:
                return ""
            try:
                return str(paths.resolve_local(raw))
            except (ValueError, FileNotFoundError) as exc:
                self.ui.warn(str(exc))
                if self.ui.confirm("あとで設定しますか？", default=False):
                    return ""

    def _save(self) -> None:
        try:
            path = config.save(self.cfg)
        except OSError as exc:
            self.ui.error(f"設定を保存できませんでした: {exc}")
            return
        self.dirty = False
        self.config_exists = True
        self.ui.success(f"設定を保存しました: {path}")

    def menu_local(self) -> bool:
        c = self.cfg
        self.ui.clear()
        self.ui.title("ローカルフォルダの選択")
        self.ui.kv("現在のフォルダ", paths.display_local(c.local_dir) if c.local_dir else "(未設定)")
        last = c.last_local_dir
        self.ui.menu([
            ("1", "パスを直接入力"),
            ("2", f"今いるフォルダを指定（{Path.cwd()}）"),
            ("3", "ホームディレクトリを指定"),
            ("4", "デスクトップを指定"),
            ("5", f"前回使用したフォルダ{f'（{last}）' if last else '（履歴なし）'}"),
            ("0", "戻る"),
        ])
        choice = self.ui.choose("選択 > ", ["1", "2", "3", "4", "5", "0"])
        if choice == "0":
            return False
        if choice == "1":
            self.ui.info("絶対パスまたは ~ から始まるパスを入力してください。")
            self.ui.info("Finder / エクスプローラー などからファイル・フォルダをドラッグ＆ドロップしても入力できます。")
            raw = self.ui.ask(" パス > ")
        elif choice == "2":
            raw = str(Path.cwd())
        elif choice == "3":
            raw = "~"
        elif choice == "4":
            raw = "~/Desktop"
        else:
            if not last:
                self.ui.warn("前回使用したフォルダの記録がありません。")
                return True
            raw = last
        try:
            p = paths.resolve_local(raw)
        except (ValueError, FileNotFoundError) as exc:
            self.ui.error(str(exc))
            return True
        c.local_dir = str(p)
        self.dirty = True
        self.ui.print()
        if p.is_dir():
            files = paths.list_local_files(p)
            total = sum(s for _, s in files)
            self.ui.success(f"転送元をフォルダに設定しました: {paths.display_local(p)}")
            self.ui.info(f"フォルダの「中身」を転送します（隠しファイルを含む {len(files)} 件 / {paths.human_size(total)}）。")
        else:
            self.ui.success(f"転送元をファイルに設定しました: {p}")
        return True

    def menu_remote(self) -> bool:
        c = self.cfg
        self.ui.clear()
        self.ui.title("アップロード先の変更")
        self.ui.kv("現在のアップロード先", c.remote_dir or "(未設定)")
        self.ui.kv("指定できる範囲", f"{self._base_label()} 以下")
        self.ui.kv("初期設定のアップロード先", c.default_remote_dir or "(未設定)")
        if c.remote_history:
            self.ui.info("最近のアップロード先：")
            for d in c.remote_history[:5]:
                self.ui.info(f"  - {d}")
            self.ui.print()
        self.ui.menu([
            ("1", "サーバーのフォルダ一覧から選択"),
            ("2", "パスを直接入力"),
            ("3", "前回のアップロード先"),
            ("4", "初期設定のアップロード先に戻す"),
            ("0", "戻る"),
        ])
        choice = self.ui.choose("選択 > ", ["1", "2", "3", "4", "0"])
        if choice == "0":
            return False
        if choice == "1" and not self._ready_to_connect():
            self.ui.error("接続設定が未完了です。メニュー「7. 接続設定の確認・変更」で設定してください。")
            return True
        base = self._base()
        from_server = False
        if choice == "1":
            if not base:
                self.ui.error("フォルダ一覧の起点が分かりません。メニュー 7 の「指定できる範囲」を設定してください。")
                return True
            raw = self._browse_remote(base)
            if raw is None:
                return False
            from_server = True
        elif choice == "2":
            if base:
                self.ui.info(f"{base} 以下のパスを入力してください。")
                self.ui.info(f"絶対パス（{base}public_html/...）でも、{base} からの相対パス（public_html/...）でも入力できます。")
            else:
                self.ui.info("/ で始まる絶対パスで入力してください。")
            raw = self.ui.ask(" アップロード先 > ")
        elif choice == "3":
            if not c.remote_history:
                self.ui.warn("アップロード先の履歴がありません。")
                return True
            self.ui.print()
            items = [(str(i + 1), d) for i, d in enumerate(c.remote_history)]
            self.ui.menu(items + [("0", "戻る")])
            sel = self.ui.choose("選択 > ", [k for k, _ in items] + ["0"])
            if sel == "0":
                return False
            raw = c.remote_history[int(sel) - 1]
        else:
            if not c.default_remote_dir:
                self.ui.warn("初期設定のアップロード先がありません。")
                return True
            raw = c.default_remote_dir
        try:
            new = paths.resolve_remote_input(raw, base)
        except ValueError as exc:
            self.ui.error(str(exc))
            return True

        self.ui.print()
        self.ui.section("変更内容の確認")
        self.ui.info(f"変更前 : {c.remote_dir or '(未設定)'}")
        self.ui.info(f"変更後 : {new}")
        self.ui.print()
        if not self.ui.confirm("このアップロード先に変更しますか？", default=False):
            self.ui.info("変更しませんでした。")
            return True
        c.remote_dir = new
        if not c.default_remote_dir:
            c.default_remote_dir = new
        self.dirty = True
        self.ui.success(f"アップロード先を変更しました: {new}")

        if from_server:
            return True
        if self._ready_to_connect() and self.ui.confirm("サーバーに接続して、このディレクトリの存在を確認しますか？", default=True):
            self._check_remote_dir(new)
        return True

    BROWSE_PAGE_SIZE = 40

    def _browse_remote(self, base: str) -> str | None:
        t = ssh.Target.from_config(self.cfg)
        self.ui.print()
        self.ui.info(f"{base} 以下のフォルダ一覧を取得しています...")
        dirs, cp = ssh.list_remote_dirs(t, base)
        if dirs is None:
            self.ui.error(f"フォルダ一覧を取得できませんでした: {base}")
            self._show_explanations(cp.stderr or "", cp.returncode)
            if cp.returncode == 3:
                self.ui.info(f"{base} が存在しないか、開く権限がありません。")
            self._safe_pause_msg("Enterキーを押すと戻ります")
            return None

        show_hidden = False
        keyword = ""
        page = 0
        size = self.BROWSE_PAGE_SIZE
        message = ""
        while True:
            entries = [""]
            for d in dirs:
                if not show_hidden and any(part.startswith(".") for part in d.split("/")):
                    continue
                if keyword and keyword.lower() not in d.lower():
                    continue
                entries.append(d)
            pages = max(1, (len(entries) + size - 1) // size)
            page = min(max(page, 0), pages - 1)

            self.ui.clear()
            self.ui.title("サーバーのフォルダから選択")
            self.ui.info(f"{base} 以下のフォルダ：{len(entries) - 1} 件"
                         f"（全 {len(dirs)} 件 / 隠しフォルダ{'を表示中' if show_hidden else 'は非表示'}）")
            if keyword:
                self.ui.info(f"絞り込み：「{keyword}」")
            self.ui.info(f"ページ {page + 1} / {pages}")
            self.ui.print()
            for i in range(page * size, min(len(entries), (page + 1) * size)):
                rel = entries[i]
                if rel == "":
                    label = f"{base}（このフォルダ自体）"
                elif keyword:
                    label = rel + "/"
                else:
                    depth = rel.count("/")
                    label = "    " * depth + rel.split("/")[-1] + "/"
                if rel and not paths.is_selectable_name(rel):
                    label += "  ※空白・記号を含むため選択不可"
                self.ui.info(f"{i + 1:>4}. {label}")
            if len(entries) == 1:
                self.ui.info("（該当するフォルダがありません）")
            self.ui.print()
            self.ui.info("番号：選択　n：次ページ　p：前ページ　/文字：絞り込み　c：絞り込み解除")
            self.ui.info("h：隠しフォルダ表示切替　r：再読み込み　0：戻る")
            if message:
                self.ui.warn(message)
                message = ""
            ans = self.ui.ask("選択 > ")

            if ans == "0":
                return None
            if ans.lower() == "n":
                page += 1
                if page >= pages:
                    page, message = pages - 1, "最後のページです。"
                continue
            if ans.lower() == "p":
                if page == 0:
                    message = "最初のページです。"
                page -= 1
                continue
            if ans.startswith("/") or ans.startswith("／"):
                keyword, page = ans[1:].strip(), 0
                continue
            if ans.lower() == "c":
                keyword, page = "", 0
                continue
            if ans.lower() == "h":
                show_hidden, page = not show_hidden, 0
                continue
            if ans.lower() == "r":
                self.ui.info("再読み込みしています...")
                new_dirs, cp = ssh.list_remote_dirs(t, base)
                if new_dirs is None:
                    message = "再読み込みに失敗しました。"
                else:
                    dirs = new_dirs
                continue
            if ans.isdigit() and 1 <= int(ans) <= len(entries):
                rel = entries[int(ans) - 1]
                if rel and not paths.is_selectable_name(rel):
                    message = "空白や記号を含むフォルダは指定できません。別のフォルダを選んでください。"
                    continue
                return base.rstrip("/") + "/" + (rel + "/" if rel else "")
            message = f"1〜{len(entries)} の番号、または n / p / /文字 / c / h / r / 0 を入力してください。"

    def _check_remote_dir(self, remote_dir: str) -> ssh.Probe | None:
        t = ssh.Target.from_config(self.cfg)
        self.ui.info("サーバーに接続しています...")
        pr = ssh.probe(t, remote_dir)
        if not pr.ok:
            self.ui.error("サーバーに接続できませんでした。")
            self._show_explanations(pr.stderr, pr.returncode)
            return None
        if pr.dir_exists:
            self.ui.ok(f"ディレクトリが存在します: {remote_dir}")
            return pr
        self.ui.caution(f"リモートディレクトリが存在しません: {remote_dir}")
        if self.batch:
            if not self.make_dirs:
                self.ui.info("作成するには --mkdir を付けて実行してください。")
                return None
        elif not self.ui.confirm("このディレクトリを作成しますか？", default=False):
            self.ui.info("作成しませんでした。")
            return None
        cp = ssh.make_remote_dir(t, remote_dir)
        if cp.returncode != 0:
            self.ui.error("ディレクトリを作成できませんでした。")
            self._show_explanations(cp.stderr, cp.returncode)
            return None
        self.ui.ok("ディレクトリを作成しました。")
        return ssh.probe(t, remote_dir)

    def menu_test(self) -> bool:
        self.ui.clear()
        self.ui.title("SSH接続テスト")
        self.connection_test()
        return True

    def connection_test(self) -> bool:
        c = self.cfg
        if not self._ready_to_connect():
            self.ui.error("接続設定が未完了です（ホスト名・ユーザー名）。メニュー「7. 接続設定の確認・変更」で設定してください。")
            return False
        t = ssh.Target.from_config(c)
        remote = c.remote_dir
        if remote and not remote.startswith("/"):
            try:
                remote = paths.resolve_remote_input(remote, self._base())
            except ValueError as exc:
                self.ui.ng(f"アップロード先: {exc}")
                return False
        self.ui.info(f"接続先 : {t.display}")
        self.ui.info(f"確認するディレクトリ : {remote or '(未設定)'}")
        self.ui.print()

        if ssh.local_tool("ssh"):
            self.ui.ok("ssh コマンド")
        else:
            self.ui.ng("ssh コマンドが見つかりません")
            self._show_explanations("", 127)
            return False

        if c.identity_file:
            kc = ssh.check_key(c.identity_file)
            if not kc.exists or not kc.is_file:
                self.ui.ng(f"秘密鍵が見つかりません: {kc.path}")
                self.ui.info("メニュー「7. 接続設定の確認・変更」で秘密鍵のパスを確認してください。")
                return False
            self.ui.ok(f"秘密鍵の存在: {kc.path}")
            if kc.too_open:
                self.ui.ng(f"秘密鍵のアクセス権限: {kc.mode_str}（広すぎます）")
                if not self._offer_key_fix(kc):
                    self.ui.info("権限を修正するまで SSH 接続はできません。")
                    return False
            elif kc.mode is not None and not ssh.IS_WINDOWS:
                self.ui.ok(f"秘密鍵のアクセス権限: {kc.mode_str}")
        else:
            self.ui.ok("秘密鍵: 指定なし（ssh-agent / ~/.ssh の既定の鍵を使用）")

        self.ui.print()
        self.ui.info(HOST_KEY_NOTE)
        self.ui.info("接続しています...")
        self.ui.print()
        pr = ssh.probe(t, remote or "/")
        if not pr.ok:
            self.ui.ng("SSH接続")
            self._show_explanations(pr.stderr, pr.returncode)
            return False
        self.ui.ok("SSH接続（公開鍵認証）")
        self.ui.ok("ホスト鍵の検証（known_hosts と一致）")
        if pr.home:
            self.ui.ok(f"サーバーのホームディレクトリ: {pr.home}")
            self._home_cache[(c.host, c.port, c.user)] = pr.home

        ok = True
        if remote:
            if pr.dir_exists:
                self.ui.ok(f"リモートディレクトリの存在: {remote}")
                if pr.writable:
                    self.ui.ok("リモートへの書き込み権限")
                else:
                    self.ui.ng("リモートへの書き込み権限がありません")
                    ok = False
            else:
                self.ui.caution(f"リモートディレクトリがありません: {remote}")
                self.ui.info("　アップロード時、またはメニュー 2 で作成できます。")
        else:
            self.ui.caution("アップロード先が未設定です")

        if pr.remote_rsync:
            self.ui.ok("サーバー側の rsync")
        else:
            self.ui.caution("サーバー側に rsync がありません（scp で転送します）")
        rpath = ssh.local_rsync()
        if rpath:
            ver, label = ssh.rsync_version(rpath)
            vtxt = ".".join(map(str, ver)) if ver else "?"
            self.ui.ok(f"この端末の rsync（{label or 'rsync'} / {vtxt}）")
        else:
            self.ui.caution("この端末に rsync がありません（scp で転送します）")
        self.ui.print()
        self.ui.success("接続テストが完了しました。")
        return ok

    def _ensure_ready(self) -> bool:
        missing = self.cfg.missing()
        if not missing:
            return True
        self.ui.warn("アップロードの前に、次の項目を設定してください：")
        for m in missing:
            self.ui.info(f"  ・{m}")
        self.ui.print()
        if self.batch:
            self.ui.info("設定ファイルに保存するか、--host / --user / --to / 転送元 などのオプションで指定してください。")
            return False
        only_local = missing == ["ローカルフォルダ（転送元）"]
        question = "今すぐローカルフォルダを選択しますか？" if only_local else "今すぐ初期設定ウィザードで設定しますか？"
        if not self.ui.confirm(question, default=True):
            return False
        if only_local:
            self.menu_local()
        else:
            self.wizard()
        return not self.cfg.missing()

    def _prepare(self) -> transfer.Plan | None:
        c = self.cfg
        if not self._ensure_ready():
            return None
        self.ui.clear()
        self.ui.title("転送の準備")

        try:
            src = paths.resolve_local(self.source_override or c.local_dir, allow_relative=self.batch)
        except (ValueError, FileNotFoundError) as exc:
            self.ui.ng(f"転送元: {exc}")
            if not self.batch:
                self.ui.info("メニュー「3. ローカルフォルダを選択」で選び直してください。")
            return None
        self.ui.ok(f"転送元: {paths.display_local(src)}")

        if not ssh.local_tool("ssh"):
            self.ui.ng("ssh コマンドが見つかりません。")
            self._show_explanations("", 127)
            return None
        if c.identity_file:
            kc = ssh.check_key(c.identity_file)
            if not kc.exists or not kc.is_file:
                self.ui.ng(f"秘密鍵が見つかりません: {kc.path}")
                return None
            if kc.too_open and not self._offer_key_fix(kc):
                return None

        t = ssh.Target.from_config(c)
        try:
            remote = paths.resolve_remote_input(c.remote_dir, self._base())
        except ValueError as exc:
            self.ui.ng(f"転送先: {exc}")
            return None

        self.ui.info(f"サーバー（{t.display}）に接続して転送先を確認しています...")
        pr = ssh.probe(t, remote)
        if not pr.ok:
            self.ui.ng("SSH接続に失敗しました。")
            self._show_explanations(pr.stderr, pr.returncode)
            return None
        if not pr.dir_exists:
            pr = self._check_remote_dir(remote)
            if pr is None or not pr.ok or not pr.dir_exists:
                self.ui.info("転送先が無いため中止しました。")
                return None
        if not pr.writable:
            self.ui.ng(f"転送先に書き込めません: {remote}")
            self._show_explanations("Permission denied", None)
            return None
        self.ui.ok(f"転送先: {remote}")

        local_rsync = ssh.local_rsync() is not None
        method, reason = transfer.resolve_method(c.method, local_rsync, pr.remote_rsync)
        if method is None:
            self.ui.caution(f"rsync が利用できません。{reason}")
            if self.batch and c.method == "auto" and self.assume_yes:
                self.ui.info("AUTO のため scp で転送します（scp は差分判定ができず、すべて送信します）。")
                method = "scp"
            elif self.batch and not is_interactive():
                self.ui.info("scp で転送するには --method scp（または --method auto と --yes）を指定してください。")
                return None
            elif not self.ui.confirm("今回は scp で転送しますか？（scp は差分判定ができず、すべて送信します）", default=False):
                self.ui.info("中止しました。メニュー 6 で転送方式を変更できます。")
                return None
            else:
                method = "scp"
        self.ui.ok(f"転送方式: {method}")
        return transfer.Plan(src, remote, method, t)

    def menu_upload(self) -> bool:
        plan = self._prepare()
        if plan is None:
            return True
        while True:
            self._render_confirm(plan)
            choice = self.ui.choose("選択 > ", ["1", "2", "0"])
            if choice == "0":
                return False
            if choice == "1":
                self._dry_run(plan)
                self._safe_pause_msg("Enterキーを押すと確認画面に戻ります")
                continue
            self.ui.print()
            if plan.key() not in self.dry_run_keys:
                self.ui.caution("この内容ではまだドライランを実行していません。")
            if not self.ui.confirm(f"{plan.remote_dir} へアップロードを開始しますか？", default=False):
                self.ui.info("アップロードを開始しませんでした。")
                continue
            self._execute(plan)
            return True

    def _safe_pause_msg(self, msg: str) -> None:
        try:
            self.ui.pause(msg)
        except KeyboardInterrupt:
            self.ui.print()

    def _render_summary(self, plan: transfer.Plan) -> None:
        self.ui.kv("接続先", plan.target.display)
        src_label = plan.source_arg + ("（フォルダの中身を転送）" if plan.is_dir else "")
        self.ui.kv("転送元", src_label)
        self.ui.kv("転送先", plan.remote_dir)
        self.ui.kv("転送方式", plan.method)
        files = paths.list_local_files(plan.source)
        self.ui.info(f"ローカルのファイル数 : {len(files)} 件（{paths.human_size(sum(s for _, s in files))}、隠しファイルを含む）")
        self.ui.print()
        self.ui.warn("リモートの既存ファイルが上書きされる場合があります。")
        self.ui.info("リモートにしか存在しないファイルは削除しません。")
        if plan.method == "scp":
            self.ui.warn("scp はすべてのファイルを送信し、同名ファイルを上書きします。")

    def _render_confirm(self, plan: transfer.Plan) -> None:
        self.ui.print()
        self.ui.title("アップロード内容の確認")
        self._render_summary(plan)
        if plan.key() not in self.dry_run_keys:
            self.ui.print()
            self.ui.caution("初回はドライラン（1）で転送内容を確認することをおすすめします。")
        self.ui.print()
        self.ui.menu([("1", "ドライランで確認"), ("2", "アップロードを開始"), ("0", "戻る")])

    def menu_dry_run(self) -> bool:
        plan = self._prepare()
        if plan is None:
            return True
        self.ui.print()
        self.ui.info(f"転送元 : {plan.source_arg}")
        self.ui.info(f"転送先 : {plan.target.dest}:{plan.remote_dir}")
        self._dry_run(plan)
        return True

    def _dry_run(self, plan: transfer.Plan) -> bool:
        self.ui.print()
        self.ui.section("ドライラン（実際には転送しません）")
        if plan.method == "scp":
            files = paths.list_local_files(plan.source)
            self.ui.info("scp は差分を判定できないため、次のファイルをすべて送信・上書きします：")
            for rel, size in files[:100]:
                self.ui.info(f"  {rel}  ({paths.human_size(size)})")
            if len(files) > 100:
                self.ui.info(f"  ...ほか {len(files) - 100} 件")
            self.ui.print()
            self.ui.success(f"送信予定: {len(files)} 件 / {paths.human_size(sum(s for _, s in files))}")
            self.dry_run_keys.add(plan.key())
            self._record(plan, "ドライラン", True, None, 0, "", "", 0.0, dry_run=True)
            return True

        rpath = ssh.local_rsync() or "rsync"
        cmd = transfer.build_rsync_cmd(plan, dry_run=True, rsync_path=rpath)
        self.ui.info("サーバーと比較しています...")
        res = transfer.run_process(cmd, capture_stdout=True, echo_stdout=False)
        if res.interrupted or res.returncode != 0:
            self.ui.error("ドライランに失敗しました。")
            self._show_explanations(res.stderr, res.returncode, "rsync", res.interrupted)
            self._record(plan, "ドライラン", False, cmd, res.returncode, res.stdout, res.stderr,
                         res.elapsed, dry_run=True, interrupted=res.interrupted)
            return False
        items = transfer.parse_rsync_dry_run(res.stdout)
        if not items:
            self.ui.success("転送が必要なファイルはありません（サーバーと同じ内容です）。")
        else:
            self.ui.info("新規または更新として転送されるもの：")
            for it in items[:100]:
                self.ui.info(f"  {it}")
            if len(items) > 100:
                self.ui.info(f"  ...ほか {len(items) - 100} 件")
            self.ui.print()
            self.ui.success(f"転送予定: {len(items)} 件（フォルダを含む）")
        self.ui.info("リモートにしか存在しないファイルは削除されません。")
        self.dry_run_keys.add(plan.key())
        self._record(plan, "ドライラン", True, cmd, res.returncode, res.stdout, res.stderr, res.elapsed, dry_run=True)
        return True

    def _execute(self, plan: transfer.Plan) -> transfer.RunResult | None:
        if plan.method == "rsync":
            rpath = ssh.local_rsync() or "rsync"
            ver, _ = ssh.rsync_version(rpath)
            cmd = transfer.build_rsync_cmd(plan, dry_run=False, version=ver, rsync_path=rpath)
        else:
            cmd = transfer.build_scp_cmd(plan)
            if cmd is None:
                self.ui.warn("フォルダが空のため、転送するファイルがありません。")
                return None
        self.ui.print()
        self.ui.section(f"転送中（{plan.method}）  Ctrl+C で中断できます")
        res = transfer.run_process(cmd, capture_stdout=False)
        self.ui.print()
        self.ui.section("転送結果")
        if res.ok:
            self.ui.success("アップロードが完了しました。")
            self.ui.info(f"転送先 : {plan.target.dest}:{plan.remote_dir}")
            self.ui.info(f"所要時間 : {res.elapsed:.1f} 秒")
            label = "成功"
        elif res.interrupted:
            self.ui.warn("転送を中断しました。")
            self.ui.warn("一部のファイルだけが転送されている（部分転送の）可能性があります。")
            self._show_explanations(res.stderr, res.returncode, plan.method, interrupted=True)
            label = "中断"
        else:
            self.ui.error(f"アップロードに失敗しました（終了コード {res.returncode}）。")
            self.ui.warn("一部のファイルだけが転送されている可能性があります。")
            self._show_explanations(res.stderr, res.returncode, plan.method)
            self.ui.print()
            self.ui.info("転送方式は自動では切り替えません。必要ならメニュー「6. 転送方式の変更」で変更してください。")
            label = "失敗"
        self._record(plan, label, res.ok, cmd, res.returncode, "", res.stderr, res.elapsed,
                     interrupted=res.interrupted)
        return res

    def _record(self, plan: transfer.Plan, label: str, ok: bool, cmd: list[str] | None,
                returncode: int | None, stdout: str, stderr: str, elapsed: float,
                dry_run: bool = False, interrupted: bool = False) -> None:
        kind = "dryrun" if dry_run else "upload"
        if interrupted:
            label = "中断"
        elif not ok:
            label = "失敗" if not dry_run else "ドライラン失敗"
        log_name = ""
        try:
            if cmd:
                log = history.write_log(kind, cmd, plan.target.identity_path, label,
                                        returncode, stdout, stderr, elapsed)
                log_name = log.name
            history.append({
                "type": "ドライラン" if dry_run else "アップロード",
                "source": plan.source_arg,
                "destination": f"{plan.target.display}{plan.remote_dir}",
                "method": plan.method,
                "result": label if not dry_run or not ok else "成功",
                "returncode": returncode,
                "elapsed": round(elapsed, 1),
                "log": log_name,
            })
        except OSError as exc:
            self.ui.warn(f"履歴を書き込めませんでした: {exc}")
        self.cfg.last_local_dir = str(plan.source)
        self.cfg.remember_remote(plan.remote_dir)
        try:
            config.save_state(self.cfg)
        except OSError:
            pass

    def menu_method(self) -> bool:
        c = self.cfg
        self.ui.clear()
        self.ui.title("転送方式の変更")
        self.ui.kv("現在の転送方式", METHOD_LABELS[c.method])
        rpath = ssh.local_rsync()
        if rpath:
            ver, label = ssh.rsync_version(rpath)
            self.ui.info(f"この端末の rsync : {label or 'rsync'} {'.'.join(map(str, ver)) if ver else ''}")
        else:
            self.ui.info("この端末の rsync : 見つかりません")
        self.ui.print()
        self.ui.menu([
            ("1", "AUTO（rsync を優先。使えない場合は scp を提案）"),
            ("2", "rsync（差分のみ転送・推奨）"),
            ("3", "scp（すべて送信・上書き）"),
            ("0", "戻る"),
        ])
        choice = self.ui.choose("選択 > ", ["1", "2", "3", "0"])
        if choice == "0":
            return False
        new = {"1": "auto", "2": "rsync", "3": "scp"}[choice]
        if new != c.method:
            c.method = new
            self.dirty = True
        self.ui.success(f"転送方式を {METHOD_LABELS[new]} に設定しました。")
        return True

    def menu_settings(self) -> bool:
        c = self.cfg
        while True:
            self.ui.clear()
            self.ui.title("接続設定の確認・変更")
            kc = ssh.check_key(c.identity_file) if c.identity_file else None
            key_state = ""
            if kc:
                if not kc.exists:
                    key_state = "（見つかりません）"
                elif kc.mode is not None and not ssh.IS_WINDOWS:
                    key_state = f"（権限 {kc.mode_str}）"
            rows = [
                ("接続先ホスト", c.host or "(未設定)"),
                ("ポート", str(c.port)),
                ("SSHユーザー", c.user or "(未設定)"),
                ("秘密鍵ファイル", (c.identity_file or "(指定なし：ssh-agent / 既定の鍵)") + key_state),
                ("初期設定のアップロード先", c.default_remote_dir or "(未設定)"),
                ("現在のアップロード先", c.remote_dir or "(未設定)"),
                ("指定できる範囲", f"{self._base_label()} 以下"),
                ("ローカルフォルダ", c.local_dir or "(未設定)"),
                ("転送方式", METHOD_LABELS[c.method]),
                ("設定ファイル", str(config.config_path())),
            ]
            for label, value in rows:
                self.ui.info(f"{label} : {value}")
            if self.dirty:
                self.ui.warn("※ 未保存の変更があります")
            self.ui.print()
            self.ui.menu([
                ("1", "接続先ホストを変更"),
                ("2", "ポートを変更"),
                ("3", "SSHユーザーを変更"),
                ("4", "秘密鍵ファイルを変更"),
                ("5", "初期設定のアップロード先を変更"),
                ("6", "指定できる範囲（ベースフォルダ）を変更"),
                ("7", "初期設定ウィザードをやり直す"),
                ("0", "戻る"),
            ])
            choice = self.ui.choose("選択 > ", ["1", "2", "3", "4", "5", "6", "7", "0"])
            if choice == "0":
                return False
            if choice == "1":
                c.host = self._ask_text("接続先ホスト名", c.host)
            elif choice == "2":
                c.port = self._ask_port(c.port)
            elif choice == "3":
                c.user = self._ask_text("SSHユーザー名", c.user)
            elif choice == "4":
                c.identity_file = self._ask_key(c.identity_file)
            elif choice == "5":
                c.default_remote_dir = self._ask_remote("初期設定のアップロード先", c.default_remote_dir)
                if not c.remote_dir:
                    c.remote_dir = c.default_remote_dir
            elif choice == "6":
                self.ui.info("アップロード先として指定できる範囲です。")
                self.ui.info("auto と入力すると、サーバーのホームディレクトリを自動で使います。")
                raw = self.ui.ask(f" ベースフォルダ [{c.effective_remote_base or 'auto'}] > ")
                if raw.lower() == "auto":
                    c.remote_base = ""
                elif raw:
                    try:
                        c.remote_base = paths.normalize_remote_dir(raw)
                    except ValueError as exc:
                        self.ui.warn(str(exc))
                        continue
                base = self._base()
                if c.remote_dir and base and not paths.is_under(c.remote_dir, base):
                    self.ui.warn("現在のアップロード先がこの範囲の外です。メニュー 2 で選び直してください。")
                    self._safe_pause_msg("Enterキーを押すと戻ります")
            elif choice == "7":
                self.wizard()
                continue
            self.dirty = True

    def menu_history(self) -> bool:
        while True:
            self.ui.clear()
            self.ui.title("転送履歴・ログ")
            entries = history.read(20)
            if not entries:
                self.ui.info("まだ履歴はありません。")
            for e in entries:
                self.ui.info(
                    f"{e.get('time', '')}  [{e.get('result', '')}]  {e.get('type', '')} / {e.get('method', '')}"
                )
                self.ui.info(f"    {e.get('source', '')}  →  {e.get('destination', '')}")
            self.ui.print()
            self.ui.info(f"保存場所 : {config.config_dir()}")
            self.ui.print()
            self.ui.menu([("1", "最新のログを表示"), ("0", "戻る")])
            choice = self.ui.choose("選択 > ", ["1", "0"])
            if choice == "0":
                return False
            log = history.latest_log()
            self.ui.print()
            if log is None:
                self.ui.info("ログはまだありません。")
            else:
                self.ui.section(log.name)
                lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
                for line in lines[-60:]:
                    self.ui.print(line)
            self._safe_pause_msg("Enterキーを押すと履歴画面に戻ります")

    def menu_save(self) -> bool:
        self.ui.print()
        self._save()
        return True

    def apply_overrides(self, args: argparse.Namespace) -> None:
        c = self.cfg
        env = os.environ

        def pick(opt: str | None, env_name: str) -> str | None:
            if opt not in (None, ""):
                return opt
            return env.get(env_name) or None

        for attr, opt, env_name in (
            ("host", args.host, "FTPLESS_HOST"),
            ("user", args.user, "FTPLESS_USER"),
            ("identity_file", args.key, "FTPLESS_KEY"),
            ("remote_dir", args.to, "FTPLESS_REMOTE_DIR"),
            ("remote_base", args.base, "FTPLESS_BASE"),
        ):
            value = pick(opt, env_name)
            if value is not None:
                setattr(c, attr, value)
        port = pick(str(args.port) if args.port else None, "FTPLESS_PORT")
        if port is not None:
            if not port.isdigit() or not 1 <= int(port) <= 65535:
                raise ValueError(f"ポート番号が正しくありません: {port}")
            c.port = int(port)
        method = pick(args.method, "FTPLESS_METHOD")
        if method is not None:
            if method not in config.METHODS:
                raise ValueError(f"転送方式は {' / '.join(config.METHODS)} のいずれかです: {method}")
            c.method = method
        if c.remote_base:
            c.remote_base = paths.normalize_remote_dir(c.remote_base)
        self.source_override = getattr(args, "source", None) or ""
        if self.source_override:
            c.local_dir = self.source_override
        self.assume_yes = bool(getattr(args, "yes", False))
        self.make_dirs = bool(getattr(args, "mkdir", False))

    def run_batch(self, command: str, args: argparse.Namespace) -> int:
        try:
            self.cfg, self.config_exists = config.load()
            self.apply_overrides(args)
        except config.ConfigError as exc:
            self.ui.error(str(exc))
            return 2
        except ValueError as exc:
            self.ui.error(str(exc))
            return 2
        try:
            if command == "test":
                return 0 if self.connection_test() else 1
            plan = self._prepare()
            if plan is None:
                return 1
            if command == "dry-run":
                self.ui.print()
                self._render_summary(plan)
                return 0 if self._dry_run(plan) else 1
            self.ui.print()
            self._render_summary(plan)
            self.ui.print()
            if not self.assume_yes:
                if not is_interactive():
                    self.ui.error("確認なしでアップロードするには --yes を指定してください。")
                    return 2
                if not self.ui.confirm(f"{plan.remote_dir} へアップロードを開始しますか？", default=False):
                    self.ui.info("アップロードを開始しませんでした。")
                    return 1
            res = self._execute(plan)
            if res is None:
                return 0
            if res.interrupted:
                return 130
            return 0 if res.ok else 1
        except EOFError:
            self.ui.print()
            return 2
        except KeyboardInterrupt:
            self.ui.print()
            self.ui.warn("中断しました（ユーザーによるキャンセル）。")
            return 130


def show_config(ui: UI) -> int:
    path = config.config_path()
    ui.info(f"設定フォルダ : {config.config_dir()}")
    ui.info(f"設定ファイル : {path}")
    ui.print()
    if path.exists():
        ui.print(path.read_text(encoding="utf-8", errors="replace").rstrip())
    else:
        ui.info("（まだ設定ファイルはありません。ftpless を引数なしで起動すると初期設定ウィザードが始まります）")
    return 0


EPILOG = """\
使用例:
  ftpless                                   対話メニューを起動
  ftpless test                              保存した設定で接続テスト
  ftpless dry-run ./dist                    ./dist の中身で何が送られるか確認
  ftpless upload ./dist -y                  確認なしでアップロード（CI・スクリプト向け）
  ftpless upload ./site --host example.com -p 2222 -u alice \\
      -i ~/.ssh/id_ed25519 --to public_html/ --mkdir -y

環境変数: FTPLESS_HOST / FTPLESS_PORT / FTPLESS_USER / FTPLESS_KEY /
          FTPLESS_REMOTE_DIR / FTPLESS_BASE / FTPLESS_METHOD / FTPLESS_CONFIG_DIR / NO_COLOR
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ftpless",
        description="FTP が使えなくても、SSH (rsync / scp) でサーバーへファイルをアップロードするツール",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    def add_common(p: argparse.ArgumentParser, suppress: bool) -> None:
        d = {"default": argparse.SUPPRESS} if suppress else {}
        p.add_argument("--plain", action="store_true", help="カラー表示を使わない（NO_COLOR=1 でも同様）", **d)
        p.add_argument("--config-dir", metavar="DIR", help="設定・履歴の保存先フォルダ", **d)

    add_common(parser, suppress=False)
    sub = parser.add_subparsers(dest="command", metavar="<command>")

    def add_conn(p: argparse.ArgumentParser) -> None:
        g = p.add_argument_group("接続先（指定しなければ設定ファイルの値）")
        g.add_argument("--host", help="接続先ホスト名")
        g.add_argument("-p", "--port", type=int, help="SSH ポート番号")
        g.add_argument("-u", "--user", help="SSH ユーザー名")
        g.add_argument("-i", "--key", metavar="PATH", help="秘密鍵ファイル")
        g.add_argument("-t", "--to", metavar="REMOTE_DIR", help="アップロード先（絶対パス、またはホームからの相対パス）")
        g.add_argument("--base", metavar="DIR", help="アップロード先として許可する範囲（既定：サーバーのホーム）")
        g.add_argument("-m", "--method", choices=config.METHODS, help="転送方式")

    p_up = sub.add_parser("upload", help="アップロードする", formatter_class=argparse.RawDescriptionHelpFormatter)
    p_dry = sub.add_parser("dry-run", help="転送内容を確認する（実際には送らない）")
    p_test = sub.add_parser("test", help="SSH 接続テスト")
    p_cfg = sub.add_parser("config", help="設定ファイルの場所と内容を表示")
    for p in (p_up, p_dry):
        p.add_argument("source", nargs="?", help="転送元のファイル／フォルダ（フォルダは中身を転送）")
    for p in (p_up, p_dry, p_test):
        add_conn(p)
    for p in (p_up, p_dry):
        p.add_argument("--mkdir", action="store_true", help="アップロード先が無ければ作成する")
    p_up.add_argument("-y", "--yes", action="store_true", help="確認せずにアップロードする")
    for p in (p_up, p_dry, p_test, p_cfg):
        add_common(p, suppress=True)
    return parser


def _enable_windows_console() -> None:
    if os.name == "nt":
        os.system("")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.config_dir:
        os.environ["FTPLESS_CONFIG_DIR"] = str(Path(args.config_dir).expanduser())
    _enable_windows_console()
    try:
        import readline
    except ImportError:
        pass
    try:
        if args.command is None:
            return App(UI(plain=args.plain)).run()
        ui = UI(plain=args.plain, clear_screen=False)
        if args.command == "config":
            return show_config(ui)
        return App(ui, batch=True).run_batch(args.command, args)
    except KeyboardInterrupt:
        print()
        return 130
    except BrokenPipeError:
        try:
            sys.stdout = open(os.devnull, "w")
        except OSError:
            pass
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
