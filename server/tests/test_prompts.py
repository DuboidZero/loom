"""What the AI gets to read."""
import asyncio
import json

import pytest

import main
import prompts
from parsing import resolve_calls
from prompts import Graph, call_chain, chat_prompt, explain_prompt, shorten, signature

PIPELINE = '''
def scan(path):
    """Opens a repository."""
    files = collect(path)
    for f in files:
        parse(f)
    link(files)
    save(files)

def zebra(): scan("x")
def collect(path): return walk(path)
def walk(path): pass
def parse(f): read(f); decode(f); again(f)
def read(f): pass
def decode(f): pass
def again(f): parse(f)
def link(files): pass
def save(files): pass
def alone(): pass
'''


@pytest.fixture
def graph(parse):
    def build(source):
        nodes = parse(a_py=source).nodes
        calls, callers = main._build_adjacency_lists(resolve_calls(nodes))
        return Graph({n["id"]: n for n in nodes}, calls, callers)
    return build


def ask(graph, name, question, budget=40_000, history=()):
    node = graph.nodes[f"function:a.py:{name}"]
    messages, shown = chat_prompt(
        graph, {"nodeId": node["id"], "nodeLabel": node["label"], "nodeType": "function", "filePath": "a.py"},
        [*history, {"role": "user", "content": question}], budget)
    return messages, shown


def test_the_chain_starts_at_the_entry_point_and_keeps_the_order_of_calls(graph):
    rows, others = call_chain(graph(PIPELINE), "function:a.py:parse")
    assert [(r["depth"], r["label"]) for r in rows] == [
        (0, "zebra"), (1, "scan"), (2, "collect"), (2, "parse"), (3, "read"), (3, "decode"),
        (3, "again"), (4, "parse"), (2, "link"), (2, "save")]
    assert [r["label"] for r in rows if r["selected"]] == ["parse", "parse"]
    assert others == []


def test_every_entry_point_is_named(graph):
    rows, others = call_chain(graph("def a(): c()\ndef b(): c()\ndef c(): pass\n"), "function:a.py:c")
    assert [r["label"] for r in rows] == ["a", "c"]
    assert [o["label"] for o in others] == ["b"]


def test_chains_end_in_cycles_and_large_functions(graph):
    rows, _ = call_chain(graph("def a(): b()\ndef b(): a()\n"), "function:a.py:a")
    assert len(rows) < 6
    many = "def big():\n" + "".join(f"    f{i}()\n" for i in range(300)) + "".join(f"def f{i}(): pass\n" for i in range(300))
    rows, _ = call_chain(graph(many), "function:a.py:f250")
    assert len(rows) <= prompts.MAX_CHAIN and any(r["selected"] for r in rows)
    assert call_chain(graph(PIPELINE), "function:a.py:alone") == ([], [])


@pytest.mark.parametrize("question, flow", [
    ("explain this pipeline", True), ("What happens right after this?", True), ("walk me through it", True),
    ("Which entry point leads here?", True), ("what is called just before this?", True),
    ("What does this return?", False), ("is there a bug?", False), ("why is value None here?", False),
])
def test_only_questions_about_a_flow_show_the_chain(graph, question, flow):
    messages, shown = ask(graph(PIPELINE), "parse", question)
    assert bool(shown["chain"]) == flow
    system = messages[0]["content"]
    assert ("# Call order around it" in system) == flow
    assert flow or "`zebra` -> `scan` -> `parse`" in system


def test_callees_are_declared_and_only_the_named_one_is_shown_whole(graph):
    source = "def run(): one(); two()\ndef one():\n    '''First.'''\n    x = 1\n    return x\ndef two():\n    y = 2\n    return y\n"
    system = ask(graph(source), "run", "does two return y?")[0][0]["content"]
    assert "return y" in system and "return x" not in system
    assert "def one():\n    '''First.'''" in system


def test_long_code_keeps_what_matters_and_says_what_is_missing(graph):
    body = "".join(f"    def step_{i}(self):\n        return {i} * 'x{'y' * 40}'\n" for i in range(400))
    code = f"class Big:\n    '''A big one.'''\n{body}"
    g = graph(code)
    node = g.nodes["class:a.py:Big"]
    text, left_out = shorten(node["code"], 14_000, "what does step_250 return?", g.members(node["id"]), node["line"])
    assert len(text) <= 14_000
    assert "A big one." in text and "return 250 *" in text and "return 390 *" not in text
    marked = sum(int(n) for n in prompts.re.findall(r"\[\.\.\. (\d+) lines left out", text))
    assert marked == left_out > 0
    assert shorten("short", 100) == ("short", 0)
    assert len(shorten("x" * 100_000, 2000)[0]) <= 2000


def test_nothing_goes_over_the_budget(graph):
    code = "def huge():\n" + "".join(f"    value_{i} = {i}\n" for i in range(9000)) + "def user(): huge()\n"
    g = graph(code)
    history = [{"role": "user", "content": "old " * 2000}, {"role": "assistant", "content": "answer " * 2000}]
    size = lambda messages: sum(len(m["content"]) for m in messages)
    for budget in (8_000, 40_000):
        messages, shown = ask(g, "huge", "what is value_7000?", budget, history)
        assert size(messages) <= budget and shown["left_out"] > 0
        assert "value_7000 = 7000" in messages[0]["content"] and "were left out" in messages[0]["content"]
        assert messages[-1]["content"] == "what is value_7000?"
        messages, left_out = explain_prompt(g, g.nodes["function:a.py:huge"], False, "docs " * 5000, budget)
        assert size(messages) <= budget and left_out > 0


def test_signature():
    assert signature({"code": "@app.get('/')\nasync def f(\n    a,\n    b,\n) -> int:\n    '''Doc.'''\n    return 1"}) == \
        "async def f(\n    a,\n    b,\n) -> int:\n    '''Doc.'''"
    assert signature({"code": "function f(a) {\n  return 1;\n}"}) == "function f(a) {"
