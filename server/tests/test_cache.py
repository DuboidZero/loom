import asyncio

import main


def test_purge_deletes_every_cached_graph_and_nothing_else(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "CACHE_DIR", str(tmp_path / "graph_cache"))
    assert asyncio.run(main.purge_graph_cache()) == {"status": "ok", "deleted": 0, "freed": 0}
    (tmp_path / "graph_cache").mkdir()
    for name in ("a.json", "b.json", "keep.txt"):
        (tmp_path / "graph_cache" / name).write_text("12345")
    assert asyncio.run(main.purge_graph_cache()) == {"status": "ok", "deleted": 2, "freed": 10}
    assert [p.name for p in (tmp_path / "graph_cache").iterdir()] == ["keep.txt"]


def test_closing_a_workspace_keeps_its_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "CACHE_DIR", str(tmp_path / "cache"))
    (tmp_path / "repo").mkdir()
    (tmp_path / "repo" / "a.py").write_text("def f(): pass")
    asyncio.run(main.map_repo(str(tmp_path / "repo")))
    assert main.all_nodes
    asyncio.run(main.close_workspace())
    assert main.all_nodes == [] and main.current_repo_path == ""
    assert len(list((tmp_path / "cache").glob("*.json"))) == 1
