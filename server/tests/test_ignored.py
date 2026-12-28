"""Which files a scan leaves out."""
import asyncio
import json
import os
import subprocess

import pytest

import main
from gitignore import kept_files
from parsing import parse_file_structure

RULES = {
    ".gitignore": "/dist\n*.gen.py\nlogs/*\n!logs/keep.py\n/web/vendor/lib\n",
    "dist2/a.py": "", "dist/a.py": "", "src/dist/a.py": "",       # /dist: only at the top
    "src/b.gen.py": "", "src/b.py": "",                            # a pattern
    "logs/x.py": "", "logs/keep.py": "",                           # an exception
    "web/vendor/lib/c.js": "", "web/vendor/own.js": "",            # a path
    "client/.gitignore": "/public/monaco\n",                       # a file further down
    "client/public/monaco/m.js": "", "client/public/p.js": "",
}
KEPT = {"dist2/a.py", "src/dist/a.py", "src/b.py", "logs/keep.py", "web/vendor/own.js", "client/public/p.js"}
LEFT_OUT = {"dist/", "src/b.gen.py", "logs/x.py", "web/vendor/lib/", "client/public/monaco/"}


def git(folder, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "protocol.file.allow=always", *args],
                   cwd=folder, check=True, capture_output=True)


def write(folder, files):
    for name, source in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(source)


def collect(folder, **options):
    files, skipped = main._collect_files(str(folder), **options)
    # `dist` and `vendor` are never entered, whatever Git says
    return {os.path.relpath(path, folder).replace(os.sep, "/") for path, *_ in files}, set(skipped)


@pytest.fixture(autouse=True)
def only_git_decides(monkeypatch):
    monkeypatch.setattr(main, "IGNORE_DIRS", {"node_modules"})


@pytest.mark.parametrize("repository", [True, False])
def test_follows_every_gitignore_rule(tmp_path, repository):
    write(tmp_path, RULES)
    if repository:
        git(tmp_path, "init", "-q")
    assert collect(tmp_path) == (KEPT, LEFT_OUT)


def test_ignored_files_can_be_included(tmp_path):
    write(tmp_path, RULES)
    files, skipped = collect(tmp_path, include_ignored=True)
    assert files == {name for name in RULES if not name.endswith(".gitignore")}
    assert not skipped


def test_committed_files_count_even_if_ignored(tmp_path):
    write(tmp_path, {".gitignore": "*.py\n", "a.py": "", "b.py": ""})
    git(tmp_path, "init", "-q")
    git(tmp_path, "add", "-f", "a.py")
    assert collect(tmp_path) == ({"a.py"}, {"b.py"})


def test_repositories_inside_a_folder_use_their_own_rules(tmp_path):
    write(tmp_path, {"one/.gitignore": "x.py\n", "one/x.py": "", "one/y.py": "", "two/x.py": ""})
    git(tmp_path / "one", "init", "-q")
    assert collect(tmp_path) == ({"one/y.py", "two/x.py"}, {"one/x.py"})
    git(tmp_path, "init", "-q")
    assert collect(tmp_path) == ({"one/y.py", "two/x.py"}, {"one/x.py"})


def test_submodules_are_included(tmp_path):
    write(tmp_path, {"lib/a.py": "", "app/b.py": ""})
    git(tmp_path / "lib", "init", "-q")
    git(tmp_path / "lib", "add", ".")
    git(tmp_path / "lib", "commit", "-qm", "x")
    git(tmp_path / "app", "init", "-q")
    git(tmp_path / "app", "submodule", "--quiet", "add", str(tmp_path / "lib"), "sub")
    assert collect(tmp_path / "app")[0] == {"b.py", "sub/a.py"}


def test_an_ignored_folder_can_still_be_opened(tmp_path):
    write(tmp_path, {".gitignore": "out/\n", "out/a.py": "", "out/.gitignore": "b.py\n", "out/b.py": "", "src/c.py": ""})
    git(tmp_path, "init", "-q")
    assert collect(tmp_path / "out") == ({"a.py"}, {"b.py"})
    assert collect(tmp_path / "src") == ({"c.py"}, set())


def test_works_without_git(tmp_path, monkeypatch):
    write(tmp_path, {".gitignore": "/build2\n", "build2/a.py": "", "b.py": ""})
    monkeypatch.setattr(main, "kept_files", lambda folder: None)
    assert collect(tmp_path) == ({"b.py"}, {"build2/"})


def test_a_repository_cannot_run_programs(tmp_path):
    write(tmp_path, {"a.py": ""})
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "core.fsmonitor", f"touch {tmp_path / 'ran'}; false")
    assert kept_files(str(tmp_path)) == {str(tmp_path / "a.py")}
    assert not (tmp_path / "ran").exists()


def test_minified_code_has_no_symbols(tmp_path):
    packed = "function a(){b();c()};" * 2000
    data = "const image = '" + "A" * 40000 + "';\nfunction show() {}\n"
    write(tmp_path, {"bundle.js": packed, "lib.min.js": "function a(){}", "data.js": data})
    count = lambda name, *options: len(parse_file_structure(str(tmp_path / name), str(tmp_path), *options)[0])
    assert (count("bundle.js"), count("lib.min.js")) == (1, 1)
    assert count("data.js") > 1
    assert count("bundle.js", True) > 100


def test_the_window_learns_what_was_skipped(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "CACHE_DIR", str(tmp_path / "cache"))
    write(tmp_path / "repo", {".gitignore": "b.py\n", "a.py": "", "b.py": ""})
    scan = lambda **options: asyncio.run(main.map_repo(str(tmp_path / "repo"), **options))
    first = scan()
    asyncio.run(first.background())
    everything = scan(include_ignored=True)
    asyncio.run(everything.background())
    assert json.loads(first.body)["skipped"] == {"count": 1, "paths": ["b.py"]}
    assert len(json.loads(everything.body)["nodes"]) == len(json.loads(first.body)["nodes"]) + 1
    # Each has its own cache
    assert (scan().body, scan(include_ignored=True).body) == (first.body, everything.body)
