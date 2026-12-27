def test_lua(parse):
    p = parse(a_lua="""
local M = {}
local function helper() end
function M.run() helper() end
function M:stop() self:run() end
M.go = function() end
local cb = function() helper() end
-- function commented() end
""")
    assert p.tree == {"function:helper": "a.lua", "method:M.run": "a.lua", "method:M.stop": "a.lua",
                      "method:M.go": "a.lua", "function:cb": "a.lua"}
    assert p.calls() == {("method:M.run", "function:helper"), ("method:M.stop", "method:M.run"),
                         ("function:cb", "function:helper")}


def test_bash(parse):
    p = parse(a_sh="""
one() { echo two; }
function two { one; }
# three() { :; }
""")
    assert p.tree == {"function:one": "a.sh", "function:two": "a.sh"}
    assert p.calls() == {("function:two", "function:one")}


def test_regex_languages_still_work(parse):
    p = parse(a_zig="pub fn main() void { helper(); }\nfn helper() void {}\n")
    assert set(p.tree) == {"function:main", "function:helper"}
    assert p.calls() == {("function:main", "function:helper")}
