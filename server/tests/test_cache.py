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
    response = asyncio.run(main.map_repo(str(tmp_path / "repo")))
    asyncio.run(response.background())
    assert main.all_nodes
    asyncio.run(main.close_workspace())
    assert main.all_nodes == [] and main.current_repo_path == ""
    assert len(list((tmp_path / "cache").glob("*.json"))) == 1


def test_reopening_from_the_cache_gives_the_same_graph(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "CACHE_DIR", str(tmp_path / "cache"))
    (tmp_path / "repo").mkdir()
    (tmp_path / "repo" / "a.py").write_text("def f(): g()\ndef g(): f()\ndef h(): f()\n")
    keep = ("all_nodes", "all_links", "call_graph", "reverse_call_graph", "scc_map", "scc_members")

    first = asyncio.run(main.map_repo(str(tmp_path / "repo")))
    before = [getattr(main, name) for name in keep]
    asyncio.run(first.background())
    asyncio.run(main.close_workspace())
    again = asyncio.run(main.map_repo(str(tmp_path / "repo")))

    assert again.background is None  # it came from the cache
    assert again.body == first.body
    assert [getattr(main, name) for name in keep] == before
    assert [p.suffix for p in (tmp_path / "cache").iterdir()] == [".json"]
