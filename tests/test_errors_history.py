import pytest

from ftpless import errors, history


@pytest.mark.parametrize("stderr,word", [
    ("alice@ssh.example.com: Permission denied (publickey).", "公開鍵認証"),
    ("@ WARNING: UNPROTECTED PRIVATE KEY FILE! @", "権限が広すぎ"),
    ("ssh: connect to host x port 2222: Connection timed out", "タイムアウト"),
    ("ssh: connect to host x port 2222: Operation timed out", "タイムアウト"),
    ("ssh: connect to host x port 2222: Connection refused", "拒否"),
    ("Host key verification failed.", "ホスト鍵"),
    ("rsync: change_dir \"/x\" failed: No such file or directory (2)", "見つかりません"),
    ("rsync: mkstemp \"/x/.a\" failed: Permission denied (13)", "書き込めません"),
    ("bash: rsync: command not found", "rsync が利用できません"),
    ("client_loop: send disconnect: Broken pipe", "切断"),
])
def test_explain_patterns(stderr, word):
    titles = " ".join(e.title for e in errors.explain(stderr, 255))
    assert word in titles


def test_publickey_not_treated_as_write_error():
    titles = [e.title for e in errors.explain("Permission denied (publickey).", 255)]
    assert not any("書き込め" in t for t in titles)


def test_interrupted_and_rsync_codes():
    ex = errors.explain("", None, "rsync", interrupted=True)
    assert "キャンセル" in ex[0].title and "部分" in ex[0].detail or "一部" in ex[0].detail
    assert any("23" in e.title for e in errors.explain("", 23, "rsync"))
    assert errors.explain("", 0) == []
    assert errors.explain("weird", 9)


def test_history_and_log_redact_key(isolated_config):
    key = "/Users/alice/.ssh/id_ed25519"
    cmd = ["rsync", "-e", f"ssh -p 2222 -i {key}", "/src/", "u@h:/dst/"]
    log = history.write_log("upload", cmd, key, "成功", 0, "", f"debug {key}", 1.2)
    text = log.read_text(encoding="utf-8")
    assert key not in text and history.KEY_PLACEHOLDER in text
    history.append({"source": "/src/", "destination": "u@h:2222/dst/", "method": "rsync", "result": "成功"})
    entries = history.read()
    assert entries[-1]["result"] == "成功" and "time" in entries[-1]
    assert history.latest_log() == log


def test_sftp_subsystem_hint():
    titles = [e.title for e in errors.explain("subsystem request failed on channel 0\nscp: Connection closed", 255)]
    assert "SFTP" in titles[0]
