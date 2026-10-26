import os
import subprocess
import sys

import pytest

from ftpless import cli, config, ssh, transfer
from ftpless.config import Config


@pytest.fixture
def site(tmp_path):
    d = tmp_path / "hi"
    d.mkdir()
    (d / "index.html").write_text("<h1>hi</h1>")
    (d / ".htaccess").write_text("x")
    key = tmp_path / "id_test"
    key.write_text("dummy")
    os.chmod(key, 0o600)
    return d, key


def saved_config(site_dir, key, **kw):
    cfg = Config(host="ssh.example.com", port=2222, user="alice", identity_file=str(key),
                 local_dir=str(site_dir), remote_dir="/home/alice/public_html/sys/",
                 default_remote_dir="/home/alice/public_html/sys/", **kw)
    config.save(cfg)
    return cfg


@pytest.fixture
def fake_server(monkeypatch):
    state = {"dir": True, "write": True, "rsync": True, "calls": []}

    def fake_probe(t, remote_dir):
        return ssh.Probe(True, 0, "", state["dir"], state["write"], state["rsync"], "/home/alice/")

    def fake_run(cmd, capture_stdout=False, **kw):
        state["calls"].append(cmd)
        out = "sending incremental file list\n.htaccess\nindex.html\n" if "-n" in cmd else ""
        return transfer.RunResult(0, out, "", False, 0.5)

    monkeypatch.setattr(ssh, "probe", fake_probe)
    monkeypatch.setattr(ssh, "detect_home", lambda t: ("/home/alice/", subprocess.CompletedProcess([], 0, "", "")))
    monkeypatch.setattr(ssh, "local_tool", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(ssh, "IS_WINDOWS", False)
    monkeypatch.setattr(ssh, "rsync_version", lambda p="rsync": ((3, 2, 7), "rsync version 3.2.7"))
    monkeypatch.setattr(transfer, "run_process", fake_run)
    return state


def test_first_run_wizard_creates_config(make_ui, site, fake_server, isolated_config):
    d, key = site
    ui, out, _ = make_ui(["", "ssh.example.com", "", "alice", str(key), "y",
                          "public_html/example.com/sys", str(d), "y", "", "0"])
    assert cli.App(ui).run() == 0
    cfg, exists = config.load()
    assert exists
    assert (cfg.host, cfg.port, cfg.user) == ("ssh.example.com", 22, "alice")
    assert cfg.identity_file == str(key)
    assert cfg.remote_dir == "/home/alice/public_html/example.com/sys/"
    assert cfg.remote_base == ""
    assert cfg.local_dir == str(d)
    text = out.getvalue()
    assert "初期設定ウィザード" in text and "ftpless" in text
    assert "ホームディレクトリ: /home/alice/" in text


def test_wizard_preset_sets_port_and_default_key(make_ui, tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".ssh").mkdir(parents=True)
    (home / ".ssh" / "id_ed25519").write_text("dummy")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    ui, out, inp = make_ui(["3", "sv1.example.jp", "", "bob"])
    cli.App(ui).run()
    prompts = "\n".join(inp.prompts)
    assert "[10022]" in prompts
    assert f"[{home / '.ssh' / 'id_ed25519'}]" in prompts
    assert "svNNNN.xserver.jp" in out.getvalue()


def test_wizard_without_key_and_without_detection(make_ui, site, isolated_config):
    d, _ = site
    ui, out, _ = make_ui(["", "h.example.com", "", "carol", "none", "n",
                          "/var/www/site", str(d), "y", "", "0"])
    assert cli.App(ui).run() == 0
    cfg, _ = config.load()
    assert cfg.identity_file == "" and cfg.remote_dir == "/var/www/site/"
    assert "ssh-agent" in out.getvalue()


def test_main_menu_shows_settings(make_ui, site):
    saved_config(*site)
    ui, out, _ = make_ui(["0"])
    assert cli.App(ui).run() == 0
    text = out.getvalue()
    for s in ("接続先 : ssh.example.com", "SSHユーザー : alice", "ポート : 2222",
              "転送方式 : AUTO (rsync優先)", "9. 設定を保存"):
        assert s in text


def test_change_method_then_exit_with_save(make_ui, site):
    saved_config(*site)
    ui, out, _ = make_ui(["6", "3", "", "0", "1"])
    cli.App(ui).run()
    assert config.load()[0].method == "scp"


def test_local_folder_direct_input(make_ui, site, tmp_path):
    saved_config(*site)
    other = tmp_path / "other site"
    other.mkdir()
    (other / ".hidden").write_text("h")
    ui, out, _ = make_ui(["3", "1", f"'{other}'", "", "9", "", "0"])
    cli.App(ui).run()
    assert config.load()[0].local_dir == str(other)
    assert "中身" in out.getvalue()


def test_remote_change_requires_confirmation(make_ui, site, fake_server):
    saved_config(*site)
    ui, out, _ = make_ui(["2", "2", "/home/alice/public_html/new", "n", "", "0"])
    app = cli.App(ui)
    app.run()
    assert app.cfg.remote_dir == "/home/alice/public_html/sys/"

    ui, out, _ = make_ui(["2", "2", "public_html/new", "y", "y", "", "0", "2"])
    app = cli.App(ui)
    app.run()
    assert app.cfg.remote_dir == "/home/alice/public_html/new/"
    assert "ディレクトリが存在します" in out.getvalue()


def test_upload_flow_with_dry_run(make_ui, site, fake_server, isolated_config):
    saved_config(*site)
    ui, out, _ = make_ui(["1", "1", "", "2", "y", "", "0"])
    cli.App(ui).run()
    text = out.getvalue()
    assert "アップロード内容の確認" in text
    assert "/home/alice/public_html/sys/" in text
    assert "リモートにしか存在しないファイルは削除しません" in text
    assert "転送予定: 2 件" in text
    assert "アップロードが完了しました" in text
    dry, real = fake_server["calls"]
    assert "-n" in dry and "-n" not in real
    assert all("--delete" not in " ".join(c) for c in fake_server["calls"])
    assert "アップロード" in (isolated_config / "history.jsonl").read_text(encoding="utf-8")
    assert config.load()[0].last_remote_dir == "/home/alice/public_html/sys/"


def test_upload_not_started_without_yes(make_ui, site, fake_server):
    saved_config(*site)
    ui, out, _ = make_ui(["1", "2", "n", "0", "0"])
    cli.App(ui).run()
    assert fake_server["calls"] == []
    assert "まだドライランを実行していません" in out.getvalue()


def test_no_rsync_proposes_scp_only_with_consent(make_ui, site, fake_server):
    saved_config(*site)
    fake_server["rsync"] = False
    ui, out, _ = make_ui(["1", "n", "", "0"])
    cli.App(ui).run()
    assert fake_server["calls"] == []
    ui, out, _ = make_ui(["1", "y", "2", "y", "", "0"])
    cli.App(ui).run()
    assert fake_server["calls"][0][0] == "scp"


def test_missing_remote_dir_asks_before_create(make_ui, site, fake_server, monkeypatch):
    saved_config(*site)
    fake_server["dir"] = False
    created = []
    monkeypatch.setattr(ssh, "make_remote_dir",
                        lambda t, d: created.append(d) or __import__("subprocess").CompletedProcess([], 0, "", ""))
    ui, out, _ = make_ui(["5", "n", "", "0"])
    cli.App(ui).run()
    assert created == []
    assert "存在しません" in out.getvalue()


def test_failed_transfer_shows_japanese_error(make_ui, site, fake_server, monkeypatch):
    saved_config(*site)
    monkeypatch.setattr(transfer, "run_process",
                        lambda cmd, **kw: transfer.RunResult(255, "", "Connection refused\n", False, 0.1))
    ui, out, _ = make_ui(["1", "2", "y", "", "0"])
    cli.App(ui).run()
    text = out.getvalue()
    assert "アップロードに失敗しました" in text and "接続を拒否されました" in text
    assert "自動では切り替えません" in text


def test_interrupted_transfer_reports_partial(make_ui, site, fake_server, monkeypatch):
    saved_config(*site)
    monkeypatch.setattr(transfer, "run_process",
                        lambda cmd, **kw: transfer.RunResult(-2, "", "", True, 3.0))
    ui, out, _ = make_ui(["1", "2", "y", "", "0"])
    cli.App(ui).run()
    assert "部分転送" in out.getvalue()


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX のパーミッション")
def test_connection_test(make_ui, site, fake_server):
    saved_config(*site)
    ui, out, _ = make_ui(["4", "", "0"])
    cli.App(ui).run()
    text = out.getvalue()
    for s in ("秘密鍵の存在", "秘密鍵のアクセス権限: 600", "SSH接続", "ホスト鍵の検証",
              "リモートディレクトリの存在", "書き込み権限", "サーバー側の rsync",
              "ホームディレクトリ: /home/alice/"):
        assert s in text


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX のパーミッション")
def test_connection_test_fixes_key_permission(make_ui, site, fake_server):
    d, key = site
    os.chmod(key, 0o644)
    saved_config(d, key)
    ui, out, _ = make_ui(["4", "y", "", "0"])
    cli.App(ui).run()
    assert "chmod 600" in out.getvalue()
    assert ssh.check_key(str(key)).mode == 0o600


def test_keyboard_interrupt_in_submenu_returns_to_menu(make_ui, site):
    saved_config(*site)
    ui, out, inp = make_ui(["3"])
    answers = iter(["3", KeyboardInterrupt, "", "0"])

    def inp2(prompt=""):
        out.write(prompt)
        a = next(answers, None)
        if a is None:
            raise EOFError
        if a is KeyboardInterrupt:
            raise KeyboardInterrupt
        return a

    ui._input = inp2
    assert cli.App(ui).run() == 0
    assert "ユーザーによるキャンセル" in out.getvalue()


def test_history_menu(make_ui, site, fake_server):
    saved_config(*site)
    ui, out, _ = make_ui(["5", "", "8", "1", "", "0", "0"])
    cli.App(ui).run()
    text = out.getvalue()
    assert "転送履歴・ログ" in text and "ドライラン" in text


REMOTE_DIRS = ["public_html", "public_html/example.com", "public_html/example.com/sys",
               "public_html/example.com/my dir", ".ssh", "logs"]


@pytest.fixture
def fake_dirs(monkeypatch):
    import subprocess
    calls = []

    def fake_list(t, base):
        calls.append(base)
        return list(REMOTE_DIRS), subprocess.CompletedProcess([], 0, "", "")

    monkeypatch.setattr(ssh, "list_remote_dirs", fake_list)
    return calls


def test_browse_remote_tree_and_select(make_ui, site, fake_server, fake_dirs):
    saved_config(*site)
    ui, out, _ = make_ui(["2", "1", "4", "y", "", "0", "2"])
    app = cli.App(ui)
    app.run()
    text = out.getvalue()
    assert fake_dirs == ["/home/alice/"]
    assert "/home/alice/（このフォルダ自体）" in text
    assert "4. " + " " * 8 + "sys/" in text
    assert ".ssh" not in text.split("サーバーのフォルダから選択")[1].split("選択 >")[0]
    assert app.cfg.remote_dir == "/home/alice/public_html/example.com/sys/"


def test_browse_filter_hidden_and_unsafe(make_ui, site, fake_server, fake_dirs):
    saved_config(*site)
    ui, out, _ = make_ui(["2", "1", "/my", "2", "c", "h", "0", "", "0"])
    app = cli.App(ui)
    app.run()
    text = out.getvalue()
    assert "絞り込み：「my」" in text
    assert "選択不可" in text and "指定できません" in text
    assert "隠しフォルダを表示中" in text
    assert app.cfg.remote_dir == "/home/alice/public_html/sys/"


def test_direct_input_outside_base_rejected(make_ui, site, fake_server):
    saved_config(*site)
    ui, out, _ = make_ui(["2", "2", "/var/www/html", "", "0"])
    app = cli.App(ui)
    app.run()
    assert "/home/alice/ 以下で指定してください" in out.getvalue()
    assert app.cfg.remote_dir == "/home/alice/public_html/sys/"


def test_connection_test_without_key(make_ui, site, fake_server):
    d, _ = site
    saved_config(d, "")
    ui, out, _ = make_ui(["4", "", "0"])
    cli.App(ui).run()
    assert "指定なし（ssh-agent" in out.getvalue()


def run_main(capsys, *argv):
    code = cli.main(["--plain", *argv])
    return code, capsys.readouterr().out


def test_batch_upload_with_yes(capsys, site, fake_server, isolated_config):
    saved_config(*site)
    code, out = run_main(capsys, "upload", "-y")
    assert code == 0
    assert "アップロードが完了しました" in out
    assert len(fake_server["calls"]) == 1 and "-n" not in fake_server["calls"][0]
    assert "アップロード" in (isolated_config / "history.jsonl").read_text(encoding="utf-8")


def test_batch_upload_requires_yes_when_not_interactive(capsys, site, fake_server):
    saved_config(*site)
    code, out = run_main(capsys, "upload")
    assert code == 2 and "--yes" in out
    assert fake_server["calls"] == []


def test_batch_dry_run_with_relative_source(capsys, site, fake_server, monkeypatch):
    d, key = site
    saved_config(d, key)
    monkeypatch.chdir(d.parent)
    code, out = run_main(capsys, "dry-run", d.name)
    assert code == 0 and "転送予定: 2 件" in out
    assert "-n" in fake_server["calls"][0]


def test_batch_without_config_uses_options_and_env(capsys, site, fake_server, monkeypatch):
    d, key = site
    monkeypatch.setenv("FTPLESS_USER", "alice")
    code, out = run_main(capsys, "upload", str(d), "--host", "h.example.com", "-p", "2200",
                         "-i", str(key), "--to", "public_html/", "-y")
    assert code == 0, out
    cmd = fake_server["calls"][0]
    assert cmd[-1] == "alice@h.example.com:/home/alice/public_html/"
    assert "ssh -p 2200" in cmd[cmd.index("-e") + 1]
    assert not config.config_path().exists()


def test_batch_missing_settings(capsys, fake_server):
    code, out = run_main(capsys, "upload", "-y")
    assert code == 1 and "接続先ホスト" in out


def test_batch_rejects_outside_base(capsys, site, fake_server):
    saved_config(*site)
    code, out = run_main(capsys, "upload", "--to", "/etc/", "-y")
    assert code == 1 and "/home/alice/ 以下で指定してください" in out
    assert fake_server["calls"] == []


def test_batch_missing_remote_dir_needs_mkdir(capsys, site, fake_server, monkeypatch):
    saved_config(*site)
    fake_server["dir"] = False
    created = []
    monkeypatch.setattr(ssh, "make_remote_dir",
                        lambda t, d: created.append(d) or subprocess.CompletedProcess([], 0, "", ""))
    code, out = run_main(capsys, "upload", "-y")
    assert code == 1 and "--mkdir" in out and created == []
    code, out = run_main(capsys, "upload", "-y", "--mkdir")
    assert created == ["/home/alice/public_html/sys/"]


def test_batch_auto_falls_back_to_scp_only_with_yes(capsys, site, fake_server):
    saved_config(*site)
    fake_server["rsync"] = False
    code, out = run_main(capsys, "dry-run")
    assert code == 1 and fake_server["calls"] == []
    code, out = run_main(capsys, "upload", "-y")
    assert code == 0 and fake_server["calls"][0][0] == "scp"


def test_batch_bad_port_and_config_command(capsys, site):
    code, out = run_main(capsys, "upload", "-p", "70000", "-y")
    assert code == 2
    saved_config(*site)
    code, out = run_main(capsys, "config")
    assert code == 0 and 'host = "ssh.example.com"' in out


def test_config_dir_option(capsys, tmp_path):
    target = tmp_path / "elsewhere"
    code, out = run_main(capsys, "--config-dir", str(target), "config")
    assert code == 0 and str(target) in out


def test_connection_test_resolves_relative_remote(capsys, site, fake_server, monkeypatch):
    saved_config(*site)
    monkeypatch.setenv("FTPLESS_REMOTE_DIR", "public_html/new")
    code, out = run_main(capsys, "test")
    assert code == 0 and "確認するディレクトリ : /home/alice/public_html/new/" in out


def test_wizard_picks_scp_without_local_rsync(make_ui, site, fake_server, monkeypatch):
    d, key = site
    monkeypatch.setattr(ssh, "local_tool", lambda name: None if name == "rsync" else f"/usr/bin/{name}")
    ui, out, _ = make_ui(["", "h.example.com", "", "alice", str(key), "y", "site", str(d), "y", "", "0"])
    cli.App(ui).run()
    assert config.load()[0].method == "scp"
    assert "転送方式を scp にします" in out.getvalue()
