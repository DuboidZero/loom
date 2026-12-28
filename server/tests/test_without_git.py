"""Loom on a computer without Git, as on a new Windows PC."""
import json
import os
import subprocess
import sys
from pathlib import Path

import gitsetup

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
