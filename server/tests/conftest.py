import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class Parsed:
    """The nodes of one or more files, addressed as `type:qualname`."""

    def __init__(self, nodes, links):
        self.nodes = nodes
        self.links = links
        self.by_id = {n["id"]: n for n in nodes}
        self.symbols = [n for n in nodes if n["type"] != "file"]

    def short(self, node_id):
        node = self.by_id[node_id]
        if node["type"] == "file":
            return node["path"]
        return f"{node_id.split(':', 1)[0]}:{node_id.split(':', 2)[2]}"

    @property
    def tree(self):
        """{symbol: parent}"""
        return {self.short(n["id"]): self.short(n["parent"]) for n in self.symbols}

    def tags(self, short):
        return next(n["tags"] for n in self.symbols if self.short(n["id"]) == short)

    def calls(self):
        from parsing import resolve_calls
        return {(self.short(l["source"]), self.short(l["target"])) for l in resolve_calls(self.nodes)}


@pytest.fixture(autouse=True)
def no_real_ollama(monkeypatch):
    """Tests must not load or unload the model of the person running them."""
    import main
    monkeypatch.setattr(main, "OLLAMA_BASE", "http://127.0.0.1:9")
    monkeypatch.setattr(main, "OLLAMA_URL", "http://127.0.0.1:9/api/chat")
    # Its own queue, or requests of an earlier test arrive late in this one
    queue = ThreadPoolExecutor(max_workers=1)
    monkeypatch.setattr(main, "_model_queue", queue)
    yield
    queue.shutdown(wait=False, cancel_futures=True)


@pytest.fixture
def parse(tmp_path):
    from parsing import parse_file_structure

    def run(**sources):
        """parse(a_py='...') writes a.py; use `__` for folders."""
        nodes, links = [], []
        for name, source in sources.items():
            stem, _, ext = name.rpartition("_")
            path = tmp_path / f"{stem.replace('__', '/')}.{ext}"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(source, encoding="utf-8")
            n, l = parse_file_structure(str(path), str(tmp_path))
            nodes += n
            links += l
        parsed = Parsed(nodes, links)

        # True for every language, so checked on every parse
        assert len(parsed.by_id) == len(nodes), "duplicate node IDs"
        seen = set()
        for node in nodes:
            assert node["type"] == "file" or node["parent"] in seen, "parent after child"
            seen.add(node["id"])
        assert {l["target"]: l["source"] for l in links} == {n["id"]: n["parent"] for n in parsed.symbols}
        return parsed

    return run
