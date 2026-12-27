"""Building blocks for language definitions."""
import re
from dataclasses import dataclass, field
from typing import Callable, NamedTuple, Optional

from ..model import TYPE_KINDS, Scope


class Symbol(NamedTuple):
    kind: str
    name: str
    tags: tuple = ()
    owns: bool = True              # nested symbols and calls belong to it
    is_function: bool = False      # its body holds local variables
    scope: Optional[Scope] = None  # overrides the surrounding scope
    node: object = None            # source to show, if not the matched node
    start: object = None           # node the shown source starts at, if earlier


@dataclass(frozen=True)
class LanguageSpec:
    """
    rules: node type -> f(node, scope, in_function), returning a list of
           Symbols, a Scope for the members of a type declared elsewhere, or None
    refs:  node type -> f(node), returning the names a call refers to:
           `name`, `receiver.name`, `self.name`, or `.name` if unknown
    """
    module: str
    rules: dict = field(default_factory=dict)
    refs: dict = field(default_factory=dict)
    function: str = "language"
    function_scopes: frozenset = frozenset()


Rule = Callable[[object, Scope, bool], object]


def text(node) -> str:
    return node.text.decode("utf-8", "replace") if node else ""


def child_of_type(node, *types):
    return next((c for c in node.children if c.type in types), None)


def has_child(node, *types) -> bool:
    return child_of_type(node, *types) is not None


def name_of(node, name_field="name") -> str:
    return text(node.child_by_field_name(name_field))


def declares(kind, name_field="name", tags=()) -> Rule:
    """A type-like declaration."""
    def rule(node, scope, in_function):
        name = name_of(node, name_field)
        return [Symbol(kind, name, tuple(tags))] if name else None
    return rule


def function_symbol(name, scope, tags=(), **kwargs) -> Symbol:
    """A method when it sits directly in a type, otherwise a function."""
    kind = "method" if scope.kind in TYPE_KINDS else "function"
    return Symbol(kind, name, tuple(tags), is_function=True, **kwargs)


def function(name_field="name") -> Rule:
    def rule(node, scope, in_function):
        name = name_of(node, name_field)
        return [function_symbol(name, scope)] if name else None
    return rule


def members_of(name, scope) -> Scope:
    """Scope for code that adds members to a type declared elsewhere."""
    qualname = f"{scope.qualname}.{name}" if scope.qualname else name
    return Scope("class", qualname, owner=qualname, outer=scope)


def in_type(scope) -> bool:
    return scope.kind in TYPE_KINDS


_NAME = re.compile(r"[^\W\d]\w*")
_SIMPLE_PATH = re.compile(r"[\w$.:>?!-]+")
_SELF = {"self", "this", "base", "super", "Self", "static", "parent"}


def last_name(value) -> str:
    """The type or variable a path ends in: `a::b::Thing<T>` -> `Thing`."""
    value = value if isinstance(value, str) else text(value)
    names = _NAME.findall(re.split(r"[<\[(]", value, maxsplit=1)[0])
    return names[-1] if names else ""


def reference(receiver, name) -> list:
    """
    What a call refers to. `receiver` is the source before the dot, or None
    for a plain `name()`. Receivers that are not simple paths are unknown.
    """
    name = last_name(name)
    if not name:
        return []
    if receiver is None:
        return [name]
    receiver = receiver if isinstance(receiver, str) else text(receiver)
    if receiver.lstrip("$") in _SELF:
        return [f"self.{name}"]
    return [f"{last_name(receiver) if _SIMPLE_PATH.fullmatch(receiver) else ''}.{name}"]


def instantiates(type_field="type"):
    """`new Thing()`"""
    return lambda node: reference(None, node.child_by_field_name(type_field))
