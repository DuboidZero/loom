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


def test_scan_returns_only_what_the_window_uses(tmp_path, monkeypatch):
    graph = json.loads(scan(tmp_path, monkeypatch, a_py="def one():\n    two()\n\ndef two():\n    pass\n").body)
    assert graph["links"] == [
        {"source": "function:a.py:one", "target": "function:a.py:two", "type": "call"}]
    assert [n["id"] for n in graph["nodes"]] == [
        "repo-root", "file:a.py", "function:a.py:one", "function:a.py:two"]
    assert graph["nodes"][2]["parent"] == "file:a.py"
    assert not any({"code", "qualname", "path", "line", "end_line"} & n.keys() for n in graph["nodes"])


def test_calls_are_capped_also_when_reopened(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "MAX_FRONTEND_LINKS", 1)
    first = scan(tmp_path, monkeypatch, a_py="def a(): b(); c()\ndef b(): pass\ndef c(): pass\n")
    asyncio.run(first.background())
    again = asyncio.run(main.map_repo(str(tmp_path / "repo")))
    assert again.background is None
    assert [len(json.loads(r.body)["links"]) for r in (first, again)] == [1, 1]
    assert sum(l.get("type") == "call" for l in main.all_links) == 2


def test_workers_give_the_same_graph_as_one_process(tmp_path, monkeypatch):
    for i in range(12):
        (tmp_path / f"m{i}.py").write_text(f"def f{i}(): pass\n" * (i % 5 + 1))
    files, _ = main._collect_files(str(tmp_path))
    alone = main._parse_files(files)
    monkeypatch.setattr(main, "MIN_BYTES_FOR_WORKERS", 0)
    assert main._parse_files(files) == alone
    assert [nodes[0]["path"] for nodes, _ in alone] == [main.os.path.basename(path) for path, *_ in files]
