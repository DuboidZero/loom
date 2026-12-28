"""Loom on a computer without Git, as on a new Windows PC."""
import asyncio
import errno
import hashlib
import io
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests

import gitsetup
import main

SERVER = Path(__file__).resolve().parents[1]

SCRIPT = """
import asyncio, json, sys
import main
main.CACHE_DIR = sys.argv[1] + "/cache"
main._resolve_repo_path = lambda path: path
scan = json.loads(asyncio.run(main.map_repo(sys.argv[1] + "/repo")).body)
clone = asyncio.run(main.map_github("https://github.com/a/b"))
print(json.dumps([sorted(n["id"] for n in scan["nodes"]), scan["skipped"]["paths"], clone]))
"""


def test_starts_and_scans(tmp_path):
    (tmp_path / "repo" / "build2").mkdir(parents=True)
    (tmp_path / "repo" / ".gitignore").write_text("/build2\n")
    (tmp_path / "repo" / "a.py").write_text("")
    (tmp_path / "repo" / "build2" / "b.py").write_text("")
    # No PATH, and none of the folders where Git for Windows installs itself
    env = {k: v for k, v in os.environ.items()
           if k.upper() not in ("PATH", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432", "LOCALAPPDATA")
           and not k.startswith("GIT_")}
    result = subprocess.run([sys.executable, "-c", SCRIPT, str(tmp_path)], cwd=SERVER, capture_output=True,
                            text=True, env={**env, "PATH": str(tmp_path), "OLLAMA_HOST": "127.0.0.1:9"})
    assert result.returncode == 0, result.stderr
    nodes, skipped, clone = json.loads(result.stdout.splitlines()[-1])
    assert nodes == ["file:a.py", "repo-root"] and skipped == ["build2/"]
    assert "needs Git" in clone["error"]


def test_finds_git_that_was_installed_later(monkeypatch):
    real = gitsetup._installed_git()
    monkeypatch.setattr(gitsetup, "_found", False)
    monkeypatch.setattr(gitsetup, "_installed_git", lambda: None)
    assert not gitsetup.ensure_git()
    monkeypatch.setattr(gitsetup, "_installed_git", lambda: real)
    assert gitsetup.ensure_git()


def test_looks_where_git_for_windows_installs_itself(tmp_path, monkeypatch):
    program = tmp_path / "Git" / "cmd" / "git.exe"
    program.parent.mkdir(parents=True)
    program.write_text("")
    monkeypatch.setattr(gitsetup.shutil, "which", lambda name: None)
    monkeypatch.setattr(gitsetup.sys, "platform", "win32")
    for variable in ("ProgramFiles(x86)", "LocalAppData"):
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setenv("ProgramFiles", str(tmp_path))
    assert gitsetup._installed_git() == str(program)


def test_a_wrong_path_changes_nothing():
    before = gitsetup.git.Git.GIT_PYTHON_GIT_EXECUTABLE
    assert not gitsetup.use_git("/no/such/git")
    assert gitsetup.git.Git.GIT_PYTHON_GIT_EXECUTABLE == before


@pytest.fixture
def windows(tmp_path, monkeypatch):
    """
    A Windows computer without Git, and a stand-in for GitHub. `release` can be
    changed before a download. `used` lists the Gits that were put to use.
    """
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as files:
        files.writestr("cmd/git.exe", "new")
        files.writestr("ucrt64/bin/git.exe", "x" * 3_000_000)
    archive = packed.getvalue()
    asset = lambda name: {"name": name, "browser_download_url": f"https://github/{name}",
                          "digest": "sha256:" + hashlib.sha256(archive).hexdigest()}
    state = SimpleNamespace(used=[], asked=[], own=tmp_path / "git", online=True, status=200, release={"assets": [
        asset(f"{kind}.zip") for kind in ("MinGit-2.60.0-32-bit", "MinGit-2.60.0-busybox-64-bit",
                                          "MinGit-2.60.0-64-bit", "MinGit-2.60.0-arm64", "PortableGit-2.60.0-64-bit")]})

    class Answer:
        headers = {"content-length": str(len(archive))}
        status_code = property(lambda self: state.status)
        raise_for_status = lambda self: None
        json = lambda self: state.release
        iter_content = lambda self, size: (archive[i:i + size] for i in range(0, len(archive), size))
        __enter__ = lambda self: self
        __exit__ = lambda self, *_: None

    def get(address, **_):
        state.asked.append(address)
        if not state.online:
            raise gitsetup.requests.ConnectionError("offline")
        return Answer()

    def use(path):
        state.used.append(path)
        monkeypatch.setattr(gitsetup, "_found", True)
        monkeypatch.setattr(gitsetup.git.Git, "GIT_PYTHON_GIT_EXECUTABLE", path)
        return True

    monkeypatch.setattr(gitsetup.sys, "platform", "win32")
    monkeypatch.setattr(gitsetup.platform, "machine", lambda: "AMD64")
    monkeypatch.setattr(gitsetup, "OWN_GIT", str(state.own))
    monkeypatch.setattr(gitsetup, "_found", False)
    monkeypatch.setattr(gitsetup, "_installed_git", lambda: None)
    monkeypatch.setattr(gitsetup, "use_git", use)
    monkeypatch.setattr(gitsetup, "_connection", lambda: SimpleNamespace(get=get))
    return state


def prepare() -> list:
    async def collect():
        return [chunk async for chunk in main.prepare_git().body_iterator]
    return [json.loads(chunk.removeprefix("data: ")) for chunk in asyncio.run(collect())]


def test_fetches_the_newest_git_once(windows):
    events = prepare()
    assert events[-2:] == [{"progress": 100}, {"done": True}]
    git = windows.own / "MinGit-2.60.0-64-bit" / "cmd" / "git.exe"
    assert windows.used == [str(git)] and git.read_text() == "new"
    assert [p.name for p in windows.own.iterdir()] == ["MinGit-2.60.0-64-bit"]
    windows.asked.clear()
    assert prepare() == [{"done": True}] and not windows.asked


def test_takes_the_one_for_the_processor(windows, monkeypatch):
    monkeypatch.setattr(gitsetup.platform, "machine", lambda: "ARM64")
    prepare()
    assert "MinGit-2.60.0-arm64" in windows.used[0]


@pytest.mark.parametrize("digest, message", [("sha256:" + "0" * 64, "damaged"), (None, "no checksum"), ("md5:1", "no checksum")])
def test_uses_nothing_it_cannot_verify(windows, digest, message):
    for asset in windows.release["assets"]:
        asset["digest"] = digest
    assert message in prepare()[-1]["error"]
    assert not windows.used
    assert not windows.own.exists() or not list(windows.own.iterdir())


def test_replaces_an_old_git_but_can_do_without(windows):
    old = windows.own / "MinGit-2.50.0-64-bit" / "cmd" / "git.exe"
    old.parent.mkdir(parents=True)
    old.write_text("old")
    assert prepare() == [{"done": True}]  # still new enough
    os.utime(old, (0, 0))
    windows.online = False
    assert prepare() == [{"done": True}] and old.exists()
    windows.online = True
    assert prepare()[-1] == {"done": True}
    assert [p.name for p in windows.own.iterdir()] == ["MinGit-2.60.0-64-bit"]


def test_says_why_there_is_no_git(windows, monkeypatch):
    windows.online = False
    assert "internet" in prepare()[-1]["error"]
    windows.online, windows.status = True, 403
    assert "too many requests" in prepare()[-1]["error"]
    monkeypatch.setattr(gitsetup.sys, "platform", "linux")
    assert "package manager" in prepare()[-1]["error"]


@pytest.mark.parametrize("error, words", [
    (requests.exceptions.SSLError("x"), "secure connection"), (requests.exceptions.ProxyError("x"), "proxy of your network"),
    (requests.exceptions.ConnectTimeout("x"), "in time"), (requests.exceptions.ReadTimeout("x"), "in time"),
    (requests.exceptions.ConnectionError("x"), "internet"), (requests.exceptions.ChunkedEncodingError("x"), "internet"),
    (requests.exceptions.HTTPError("x"), "answered with an error"), (requests.exceptions.JSONDecodeError("x", "", 0), "answered with an error"),
    (OSError(errno.ENOSPC, "x"), "disk is full"), (PermissionError(errno.EACCES, "x"), "not allowed"),
    (OSError("x"), "could not be unpacked"), (zipfile.BadZipFile("x"), "could not be unpacked")])
def test_tells_kinds_of_failures_apart(windows, monkeypatch, error, words):
    """In words of its own: the text of an error can hold paths and addresses."""
    def fail(*_):
        raise error
    monkeypatch.setattr(gitsetup, "_newest_mingit", fail)
    message = prepare()[-1]["error"]
    assert words in message and message in gitsetup.GIT_ERRORS.values()
