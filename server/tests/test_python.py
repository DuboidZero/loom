def test_same_method_name_in_two_classes(parse):
    """Issue 1: these shared an ID, and React left copies of them on screen."""
    p = parse(a_py="""
class A:
    def save(self): pass
class B:
    def save(self): pass
""")
    assert p.tree == {
        "class:A": "a.py", "method:A.save": "class:A",
        "class:B": "a.py", "method:B.save": "class:B",
    }


def test_nested_and_repeated_functions(parse):
    p = parse(a_py="""
def one():
    def generate(): pass
def two():
    def generate(): pass
if True:
    def dup(): pass
else:
    def dup(): pass
""")
    assert p.tree == {
        "function:one": "a.py", "function:one.generate": "function:one",
        "function:two": "a.py", "function:two.generate": "function:two",
        "function:dup": "a.py", "function:dup#2": "a.py",
    }


def test_kinds_and_tags(parse):
    p = parse(a_py="""
from enum import Enum
LIMIT = 3
lower = 4
class Color(Enum):
    RED = 1
class A:
    SIZE: int = 2
    def __init__(self): LOCAL = 1
    @property
    def x(self): return 1
@app.get("/")
async def route(): pass
""")
    assert set(p.tree) == {"constant:LIMIT", "enum:Color", "class:A", "constant:A.SIZE",
                           "method:A.__init__", "method:A.x", "function:route"}
    assert p.tags("method:A.x") == ["@property"]
    assert p.tags("method:A.__init__") == ["constructor"]
    assert next(n["label"] for n in p.symbols if n["name"] == "route") == "[@get] route"


def test_calls_reach_the_right_target(parse):
    p = parse(
        a_py="""
class A:
    def save(self): self.check()
    def check(self): pass
class B:
    def save(self): self.check()
    def check(self): helper()
def helper(): pass
def run(path):
    path
    "helper"  # helper
    A()
    utils.shared()
""",
        utils_py="def shared(): pass\ndef path(): pass\ndef helper(): pass\n",
        other_py="def shared(): pass\n",
    )
    assert p.calls() == {
        ("method:A.save", "method:A.check"),
        ("method:B.save", "method:B.check"),
        ("method:B.check", "function:helper"),
        ("function:run", "class:A"),
        ("function:run", "function:shared"),
    }
    utils = next(l["target"] for l in __import__("parsing").resolve_calls(p.nodes) if "shared" in l["target"])
    assert utils == "function:utils.py:shared"


def test_ambiguous_and_foreign_calls_are_skipped(parse):
    p = parse(
        a_py="def run(x):\n    go()\n    x.append(1)\n",
        b_py="def go(): pass\nclass L:\n    def append(self): pass\n",
        c_py="def go(): pass\n",
        d_rb="def run_all\nend\n",
    )
    assert p.calls() == set()


def test_broken_file_still_shows(parse):
    assert parse(a_py="print 'python 2'").symbols == []
