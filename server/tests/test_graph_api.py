"""Opening a repository and exporting it, as the window does."""
import asyncio
import json

import main


def scan(tmp_path, monkeypatch, **files):
    monkeypatch.setattr(main, "CACHE_DIR", str(tmp_path / "cache"))
    repo = tmp_path / "repo"
    repo.mkdir()
    for name, source in files.items():
        (repo / name.replace("_", ".")).write_text(source)
    return asyncio.run(main.map_repo(str(repo)))


def export(*ids):
    return asyncio.run(main.export_graph(main.ExportRequest(node_ids=list(ids))))


def test_missing_folder_is_an_error(tmp_path):
    result = asyncio.run(main.map_repo(str(tmp_path / "gone")))
    assert "Folder not found" in result["error"]


def test_export_of_a_file_holds_what_is_in_it(tmp_path, monkeypatch):
    scan(tmp_path, monkeypatch,
         a_py="def one():\n    two()\n\ndef two():\n    pass\n", b_py="def three():\n    pass\n")

    exported = export("file:a.py")
    assert {n["name"] for n in exported["nodes"]} == {"one", "two"}
    assert [(e["from"], e["to"]) for e in exported["edges"]] == [("function:a.py:one", "function:a.py:two")]

    assert {n["name"] for n in export("function:b.py:three")["nodes"]} == {"three"}
    assert {n["name"] for n in export()["nodes"]} == {"one", "two", "three"}


def test_scan_returns_the_graph_without_source(tmp_path, monkeypatch):
    graph = json.loads(scan(tmp_path, monkeypatch, a_py="def one():\n    pass\n").body)
    assert [n["id"] for n in graph["nodes"]] == ["repo-root", "file:a.py", "function:a.py:one"]
    assert not any("code" in n for n in graph["nodes"])
