"""Lua and Bash: functions only."""
from .base import LanguageSpec, Symbol, child_of_type, function, members_of, name_of, text


def _split(name: str) -> tuple:
    """`M.sub:run` -> (`M.sub`, `run`)"""
    owner, _, last = name.replace(":", ".").rpartition(".")
    return owner, last


def _lua_function(node, scope, in_function):
    owner, name = _split(name_of(node))
    if not name:
        return None
    if owner and not scope.qualname:
        return [Symbol("method", name, is_function=True, scope=members_of(owner, scope))]
    return [Symbol("function", name, is_function=True)]


def _lua_assigned(node, scope, in_function):
    """`local f = function() end` and `M.f = function() end`"""
    names = child_of_type(node, "variable_list")
    values = child_of_type(node, "expression_list")
    if not names or not values:
        return None
    names, values = names.named_children, values.named_children
    if len(names) == 1 and len(values) == 1 and values[0].type == "function_definition":
        owner, name = _split(text(names[0]))
        if owner and not scope.qualname:
            return [Symbol("method", name, is_function=True, scope=members_of(owner, scope))]
        return [Symbol("function", name, is_function=True)]
    return None


def _lua_call(node):
    owner, name = _split(name_of(node))
    if owner == "self":
        return [f"self.{name}"]
    return [f"{_split(owner)[1]}.{name}" if owner else name] if name.isidentifier() else []


LUA = LanguageSpec(
    module="tree_sitter_lua",
    rules={
        "function_declaration": _lua_function,
        "assignment_statement": _lua_assigned,
    },
    refs={"function_call": _lua_call},
    function_scopes=frozenset({"function_definition"}),
)

BASH = LanguageSpec(
    module="tree_sitter_bash",
    rules={"function_definition": function()},
    refs={"command_name": lambda node: [text(node)]},
)
