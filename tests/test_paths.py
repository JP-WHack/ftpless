import pytest

from ftpless import paths


@pytest.mark.parametrize("raw,expected", [
    ("/home/alice/public_html/example.com/sys", "/home/alice/public_html/example.com/sys/"),
    ("/home/u//a/./b/", "/home/u/a/b/"),
    ("  /home/u/サイト/  ", "/home/u/サイト/"),
    ("//home/u", "/home/u/"),
])
def test_normalize_remote_ok(raw, expected):
    assert paths.normalize_remote_dir(raw) == expected


@pytest.mark.parametrize("raw", ["", "home/u", "~/public_html", "/", "/home/u/a b", "/home/u/$(rm)", "/home/u;ls", "/home/u/*"])
def test_normalize_remote_rejects(raw):
    with pytest.raises(ValueError):
        paths.normalize_remote_dir(raw)


@pytest.mark.skipif(paths.IS_WINDOWS, reason="POSIX のエスケープ")
def test_parse_drag_and_drop():
    assert paths.parse_local_input(r"/Users/alice/My\ Site") == "/Users/alice/My Site"
    assert paths.parse_local_input("'/Users/alice/My Site' ") == "/Users/alice/My Site"
    assert paths.parse_local_input("/Users/alice/plain") == "/Users/alice/plain"


def test_parse_drag_and_drop_windows(monkeypatch):
    monkeypatch.setattr(paths, "IS_WINDOWS", True)
    assert paths.parse_local_input('"C:\\Users\\alice\\My Site"') == "C:\\Users\\alice\\My Site"
    assert paths.parse_local_input("& 'C:\\Users\\alice\\site'") == "C:\\Users\\alice\\site"
    assert paths.parse_local_input("C:\\plain\\path") == "C:\\plain\\path"


def test_resolve_local_relative(tmp_path, monkeypatch):
    (tmp_path / "dist").mkdir()
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError):
        paths.resolve_local("dist")
    assert paths.resolve_local("dist", allow_relative=True) == tmp_path / "dist"


@pytest.mark.skipif(paths.IS_WINDOWS, reason="POSIX の ~ 展開")
def test_resolve_local(tmp_path, monkeypatch):
    d = tmp_path / "site dir"
    d.mkdir()
    f = d / "index.html"
    f.write_text("x")
    assert paths.resolve_local(str(d)) == d
    assert paths.resolve_local(str(f)) == f
    monkeypatch.setenv("HOME", str(tmp_path))
    assert paths.resolve_local("~/site dir") == d
    with pytest.raises(FileNotFoundError):
        paths.resolve_local(str(tmp_path / "nope"))
    with pytest.raises(ValueError):
        paths.resolve_local("relative/path")


def test_list_local_files_includes_hidden(tmp_path):
    (tmp_path / ".htaccess").write_text("a")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / ".env.sample").write_text("bb")
    (tmp_path / "index.html").write_text("ccc")
    files = dict(paths.list_local_files(tmp_path))
    assert files == {".htaccess": 1, "index.html": 3, "sub/.env.sample": 2}


def test_human_size():
    assert paths.human_size(10) == "10 B"
    assert paths.human_size(2048) == "2.0 KB"


def test_resolve_remote_input_base():
    base = "/home/alice/"
    assert paths.resolve_remote_input("public_html/a", base) == "/home/alice/public_html/a/"
    assert paths.resolve_remote_input("/home/alice", base) == "/home/alice/"
    with pytest.raises(ValueError):
        paths.resolve_remote_input("/home/other/x", base)
    with pytest.raises(ValueError):
        paths.resolve_remote_input("/home/alice/../other", base)
    with pytest.raises(ValueError):
        paths.resolve_remote_input("/home/alice0/x", base)
