"""Kotlin."""
from .base import (LanguageSpec, Symbol, child_of_type, function_symbol, has_child, in_type, last_name,
                   name_of, reference, text)

_KEYWORDS = ("data", "sealed", "abstract", "override", "suspend", "inline")


def _modifiers(node) -> tuple:
    """(keywords, tags)"""
    modifiers = child_of_type(node, "modifiers")
    if modifiers is None:
        return set(), ()
    keywords = {text(c) for c in modifiers.children if c.type.endswith("_modifier")}
    annotations = ["@" + last_name(text(c)[1:]) for c in modifiers.children if c.type == "annotation"]
    return keywords, (*annotations, *(k for k in _KEYWORDS if k in keywords))


def _class(node, scope, in_function):
    keywords, tags = _modifiers(node)
    kind = "interface" if has_child(node, "interface") else "enum" if "enum" in keywords else "class"
    return [Symbol(kind, name_of(node), tags)]


def _object(node, scope, in_function):
    return [Symbol("module", name_of(node), _modifiers(node)[1])]


def _function(node, scope, in_function):
    if child_of_type(node, "function_body") is None:
        return None  # a signature; calls should reach the implementation
    tags = _modifiers(node)[1]
    for child in node.children:  # fun String.shout()
        if child.type == ".":
            tags = (*tags, "extension")
    return [function_symbol(name_of(node), scope, tags)]


def _constructor(node, scope, in_function):
    return [function_symbol("constructor", scope, ("constructor",))]


def _property(node, scope, in_function):
    if in_function:
        return None
    keywords, tags = _modifiers(node)
    declaration = child_of_type(node, "variable_declaration")
    name = text(child_of_type(declaration, "identifier")) if declaration else ""
    owned = in_type(scope)
    if not name or not (owned or has_child(node, "val")):
        return None
    if "const" in keywords or not owned:
        return [Symbol("constant", name, tags, owns=False)]
    computed = has_child(node, "getter", "setter")
    return [Symbol("property", name, tags, owns=computed, is_function=computed)]


def _constructor_property(node, scope, in_function):
    """`class A(val x: Int)`"""
    if not has_child(node, "val", "var"):
        return None
    return [Symbol("property", text(child_of_type(node, "identifier")), owns=False)]


def _call(node):
    callee = node.named_child(0)
    if callee.type == "identifier":
        return [text(callee)]
    if callee.type == "navigation_expression":
        return reference(callee.children[0], callee.named_child(callee.named_child_count - 1))
    return []


def _callable_reference(node):
    """`::save`, `Cart::total`"""
    receiver, _, name = text(node).rpartition("::")
    return reference(receiver or None, name)


KOTLIN = LanguageSpec(
    module="tree_sitter_kotlin",
    rules={
        "class_declaration": _class,
        "object_declaration": _object,
        "type_alias": lambda node, scope, _: [Symbol("type", name_of(node, "type"), owns=False)],
        "function_declaration": _function,
        "secondary_constructor": _constructor,
        "property_declaration": _property,
        "class_parameter": _constructor_property,
    },
    refs={"call_expression": _call, "callable_reference": _callable_reference},
    function_scopes=frozenset({"lambda_literal", "anonymous_function"}),
)
