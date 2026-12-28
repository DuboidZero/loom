import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import main


@pytest.fixture
def ollama(monkeypatch):
    """A stand-in Ollama. Yields the requests it received."""
    received = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            self.send_response(200)
            self.end_headers()

        def do_POST(self):
            received.append(json.loads(self.rfile.read(int(self.headers["content-length"]))))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"message": {"content": "It adds."}, "done": true}\n')

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    monkeypatch.setattr(main, "OLLAMA_BASE", base)
    monkeypatch.setattr(main, "OLLAMA_URL", f"{base}/api/chat")
    yield received
    server.shutdown()


def read(response) -> list:
    async def collect():
        return [chunk async for chunk in response.body_iterator]
    return [json.loads(c.removeprefix("data: ")) for c in asyncio.run(collect())]


@pytest.mark.parametrize("context", [
    {"nodeId": "method:a.py:A.add", "nodeLabel": "add", "nodeType": "method", "filePath": "a.py",
     "code": "def add(self, a, b): return a + b", "neighbors": [{"type": "call", "target": "x"}]},
    {"nodeId": "method:a.py:A.add", "neighbors": {"perspective": "reverse", "nodes": ["run"]}},
])
def test_chat_answers(ollama, context):
    question = [{"role": "user", "content": "What does this do?"}]
    events = read(asyncio.run(main.chat(main.ChatRequest(messages=question, context=context))))
    assert events == [{"content": "It adds."}, {"done": True}]
    assert ollama[0]["model"] == main.MODEL
    assert ollama[0]["messages"][-1] == question[0]
    if "code" in context:
        assert context["code"] in ollama[0]["messages"][0]["content"]


def test_chat_says_when_ollama_is_off(monkeypatch):
    monkeypatch.setattr(main, "OLLAMA_BASE", "http://127.0.0.1:1")
    events = read(asyncio.run(main.chat(main.ChatRequest(messages=[], context={}))))
    # The chat window looks for these words to offer starting Ollama
    assert "Ollama is not running" in events[0]["error"]


def test_model_is_loaded_while_a_workspace_is_open(ollama, tmp_path, monkeypatch):
    monkeypatch.setattr(main, "CACHE_DIR", str(tmp_path / "cache"))
    (tmp_path / "a.py").write_text("def add(a, b): return a + b")

    asyncio.run(main.map_repo(str(tmp_path)))
    read(asyncio.run(main.chat(main.ChatRequest(
        messages=[{"role": "user", "content": "What does it do?"}],
        context={"nodeId": "function:a.py:add", "nodeLabel": "add"}))))
    asyncio.run(main.close_workspace())
    main._model_queue.submit(int).result(timeout=5)  # everything before it is done

    load, unload = [r for r in ollama if "messages" not in r]
    question = next(r for r in ollama if "messages" in r)
    assert load["keep_alive"] == question["keep_alive"] == main.KEEP_ALIVE
    assert unload["keep_alive"] == 0
    # Another size would make Ollama load the model again
    assert load["options"]["num_ctx"] == question["options"]["num_ctx"]


def test_explanations_are_short_unless_asked(ollama, tmp_path, monkeypatch):
    monkeypatch.setattr(main, "CACHE_DIR", str(tmp_path / "cache"))
    (tmp_path / "README.md").write_text("About this project")
    (tmp_path / "a.py").write_text("def add(a, b): return a + b\n\ndef run(): return add(1, 2)\n")
    asyncio.run(main.map_repo(str(tmp_path)))
    main._model_queue.submit(int).result(timeout=5)
    ollama.clear()

    for detailed in (False, True):
        request = main.DetailRequest(node_id="function:a.py:add", label="add", node_type="function",
                                     file_path=str(tmp_path / "a.py"), detailed=detailed)
        assert read(asyncio.run(main.get_details(request))) == [{"content": "It adds."}, {"done": True}]
    brief, full = [r["messages"][1]["content"] for r in ollama]
    assert "60 words at most" in brief and "in detail" in full
    # What stays the same for the next symbol comes first, and the code last
    assert brief.index("About this project") < brief.index("def run()") < brief.index("def add(a, b)")


@pytest.fixture
def explain(ollama, tmp_path, monkeypatch):
    """explain(**options) asks for an explanation of add() in a.py."""
    monkeypatch.setattr(main, "CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(main, "SETTLE_TIME", 0)
    source = tmp_path / "repo" / "a.py"
    source.parent.mkdir()
    source.write_text("def add(a, b): return a + b\n")

    def scan():
        asyncio.run(main.map_repo(str(source.parent)))
        main._model_queue.submit(int).result(timeout=5)
        ollama.clear()

    def run(**options):
        return asyncio.run(main.get_details(main.DetailRequest(
            node_id="function:a.py:add", label="add", node_type="function", file_path=str(source), **options)))
    run.source, run.scan = source, scan
    scan()
    return run


def test_explanations_are_saved_until_the_code_changes(ollama, explain, monkeypatch):
    answer = [{"content": "It adds."}, {"done": True}]
    assert read(explain()) == read(explain()) == answer
    assert len(ollama) == 1
    read(explain(detailed=True))
    assert len(ollama) == 2
    read(explain(regenerate=True))
    assert len(ollama) == 3

    explain.source.write_text("def add(a, b): return b + a\n")
    explain.scan()
    assert read(explain()) == answer
    assert len(ollama) == 1

    with monkeypatch.context() as off:
        off.setattr(main, "OLLAMA_BASE", "http://127.0.0.1:9")
        assert read(explain()) == answer  # a saved one needs no Ollama
        assert "Ollama is not running" in read(explain(regenerate=True))[0]["error"]

    asyncio.run(main.purge_graph_cache())
    read(explain())
    assert len(ollama) == 2


def test_only_the_latest_node_is_explained(ollama, explain):
    passed = explain()
    latest = explain(detailed=True)
    assert read(passed) == []
    assert read(latest)[-1] == {"done": True}
    assert len(ollama) == 1


def test_a_prompt_that_is_too_long_is_shortened_not_cut(explain, monkeypatch):
    explain.source.write_text("def add(a, b):\n" + "    x = 1  # some filler\n" * 3000)
    explain.scan()
    sizes = []

    class Answer:
        def __init__(self, line):
            self.line = line

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def iter_lines(self):
            return [self.line]

    def post(url, json, **_):
        assert json["truncate"] is False
        sizes.append(sum(len(m["content"]) for m in json["messages"]))
        if len(sizes) < 3:
            return Answer(b'{"error": "request (%d tokens) exceeds the available context size (%d tokens)"}'
                          % (main.NUM_CTX * 2, main.NUM_CTX))
        return Answer(b'{"message": {"content": "It adds."}, "done": true}')

    monkeypatch.setattr(main.requests, "post", post)
    events = read(explain())
    assert events[0]["left_out"] > 0
    assert events[1:] == [{"content": "It adds."}, {"done": True}]
    assert sizes[0] > 1.5 * sizes[1] > 2 * sizes[2]
