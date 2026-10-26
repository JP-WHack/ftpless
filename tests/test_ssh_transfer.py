import os
import sys

import pytest

from ftpless import ssh, transfer
from ftpless.ssh import Target

T = Target("ssh.example.com", 2222, "alice", "/Users/alice/.ssh/id_ed25519")


def test_ssh_command_keeps_host_key_checking():
    cmd = ssh.ssh_command(T, "true")
    joined = " ".join(cmd)
    assert cmd[:3] == ["ssh", "-p", "2222"]
    assert "-i" in cmd and "/Users/alice/.ssh/id_ed25519" in cmd
    assert "StrictHostKeyChecking" not in joined
    assert "UserKnownHostsFile" not in joined
    assert cmd[-2:] == ["alice@ssh.example.com", "true"]


def test_probe_parse():
    assert ssh.parse_probe("CD_DIR=1\nCD_WRITE=0\nCD_RSYNC=1\nCD_HOME=/home/alice\nCD_END\n") == {
        "dir_exists": True, "writable": False, "remote_rsync": True, "home": "/home/alice/"}
    assert ssh.parse_probe("CD_DIR=0\nCD_HOME=/\nCD_END\n")["home"] == ""
    assert ssh.parse_probe("CD_DIR=1\n") is None


def test_probe_script_quotes_path():
    script = ssh.build_probe_script("/home/u/サイト/")
    assert "d=/home/u/サイト/" in script or "d='/home/u/サイト/'" in script
    assert "CD_END" in script


def test_no_key_uses_agent_defaults():
    cmd = ssh.ssh_command(Target("h", 22, "u", ""), "true")
    assert "-i" not in cmd and "IdentitiesOnly=yes" not in cmd


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX のパーミッション")
def test_key_check(tmp_path):
    key = tmp_path / "k.pem"
    key.write_text("dummy")
    os.chmod(key, 0o644)
    kc = ssh.check_key(str(key))
    assert kc.exists and kc.too_open and kc.mode_str == "644"
    ssh.fix_key_permissions(key)
    assert not ssh.check_key(str(key)).too_open
    assert not ssh.check_key(str(tmp_path / "none")).exists


def test_resolve_method():
    assert transfer.resolve_method("auto", True, True) == ("rsync", "")
    assert transfer.resolve_method("auto", True, False)[0] is None
    assert transfer.resolve_method("rsync", False, True)[0] is None
    assert transfer.resolve_method("scp", True, True) == ("scp", "")


def make_plan(tmp_path, method="rsync"):
    src = tmp_path / "hi"
    src.mkdir()
    (src / ".htaccess").write_text("x")
    (src / "a.html").write_text("y")
    return transfer.Plan(src, "/home/alice/public_html/sys/", method, T)


def test_rsync_cmd_dir_contents_no_delete(tmp_path):
    plan = make_plan(tmp_path)
    cmd = transfer.build_rsync_cmd(plan, dry_run=False, version=(3, 2, 7))
    assert "--delete" not in " ".join(cmd)
    assert "--info=progress2" in cmd
    assert cmd[-2] == str(plan.source) + "/"
    assert cmd[-1] == "alice@ssh.example.com:/home/alice/public_html/sys/"
    e = cmd[cmd.index("-e") + 1]
    assert e.startswith("ssh -p 2222 -i ")


def test_rsync_cmd_old_version_and_dry_run(tmp_path):
    plan = make_plan(tmp_path)
    old = transfer.build_rsync_cmd(plan, dry_run=False, version=(2, 6, 9))
    assert "--progress" in old
    dry = transfer.build_rsync_cmd(plan, dry_run=True)
    assert "-n" in dry and "--progress" not in dry


def test_rsync_cmd_single_file(tmp_path):
    f = tmp_path / "one.txt"
    f.write_text("1")
    plan = transfer.Plan(f, "/home/u/", "rsync", T)
    assert transfer.build_rsync_cmd(plan, True)[-2] == str(f)


def test_scp_cmd_includes_hidden(tmp_path):
    plan = make_plan(tmp_path, "scp")
    cmd = transfer.build_scp_cmd(plan)
    assert cmd[0] == "scp" and "-P" in cmd and "2222" in cmd
    assert str(plan.source / ".htaccess") in cmd
    assert str(plan.source / "a.html") in cmd
    empty = tmp_path / "empty"
    empty.mkdir()
    assert transfer.build_scp_cmd(transfer.Plan(empty, "/home/u/", "scp", T)) is None


def test_parse_dry_run():
    out = "sending incremental file list\n./\n.htaccess\nimg/\nimg/a.png\n\nsent 100 bytes  received 20 bytes\ntotal size is 5  speedup is 1.00 (DRY RUN)\n"
    assert transfer.parse_rsync_dry_run(out) == [".htaccess", "img/", "img/a.png"]


def test_run_process_success_and_failure(tmp_path):
    import io
    err = io.StringIO()
    ok = transfer.run_process([sys.executable, "-c", "print('hi')"], capture_stdout=True,
                              echo_stdout=False, err_echo=err)
    assert ok.ok and ok.stdout.strip() == "hi"
    bad = transfer.run_process([sys.executable, "-c", "import sys; sys.stderr.write('Permission denied\\n'); sys.exit(23)"],
                               err_echo=err)
    assert not bad.ok and bad.returncode == 23 and "Permission denied" in bad.stderr
    missing = transfer.run_process(["definitely-not-a-command-xyz"])
    assert missing.returncode == 127


def test_list_dirs_script_and_parse():
    script = ssh.build_list_dirs_script("/home/alice/")
    assert "cd /home/alice/ || exit 3" in script and "-type d" in script
    out = "./public_html\n./public_html/example.com\n./.ssh\nCD_END\n"
    assert ssh.parse_dir_list(out) == [".ssh", "public_html", "public_html/example.com"]
    assert ssh.parse_dir_list("./a\n") is None


def test_scp_legacy_flag(tmp_path, monkeypatch):
    plan = make_plan(tmp_path, "scp")
    assert "-O" not in transfer.build_scp_cmd(plan)
    monkeypatch.setenv("FTPLESS_SCP_LEGACY", "1")
    assert transfer.build_scp_cmd(plan)[:2] == ["scp", "-O"]


def test_native_windows_never_uses_rsync(monkeypatch):
    monkeypatch.setattr(ssh, "local_tool", lambda name: "/usr/bin/rsync")
    monkeypatch.setattr(ssh, "IS_WINDOWS", True)
    assert ssh.local_rsync() is None
    monkeypatch.setattr(ssh, "IS_WINDOWS", False)
    assert ssh.local_rsync() == "/usr/bin/rsync"
