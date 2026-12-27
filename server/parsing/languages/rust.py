"""Rust."""
import re

from .base import (LanguageSpec, Symbol, function_symbol, last_name, members_of, name_of, reference, text)


def _attributes(node) -> tuple:
    """`#[test]` lines above an item, which the grammar keeps as siblings."""
    tags = []
    sibling = node.prev_named_sibling
    while sibling is not None and sibling.type in ("attribute_item", "line_comment"):
        if sibling.type == "attribute_item":
            tags.insert(0, f"#[{re.split(r'[(=]', text(sibling)[2:-1])[0].strip()}]")
        sibling = sibling.prev_named_sibling
    return tuple(tags)


def _item(kind, *extra):
    def rule(node, scope, in_function):
        return [Symbol(kind, name_of(node), (*_attributes(node), *extra))]
    return rule


def _function(node, scope, in_function):
    return [function_symbol(name_of(node), scope, _attributes(node))]


def _module(node, scope, in_function):
    # `mod name;` only points at another file
    return [Symbol("module", name_of(node))] if node.child_by_field_name("body") else None


def _constant(node, scope, in_function):
    return None if in_function else [Symbol("constant", name_of(node), owns=False)]


def _impl(node, scope, in_function):
    name = last_name(node.child_by_field_name("type"))
    return members_of(name, scope) if name else None


def _call(node):
    callee = node.child_by_field_name("function")
    refs = []
    if callee.type == "generic_function":
        callee = callee.child_by_field_name("function")
    if callee.type == "field_expression":
        refs = reference(callee.child_by_field_name("value"), callee.child_by_field_name("field"))
    elif callee.type == "scoped_identifier":
        refs = reference(callee.child_by_field_name("path"), name_of(callee))
    elif callee.type == "identifier":
        refs = [text(callee)]
    refs += [text(a) for a in node.child_by_field_name("arguments").named_children if a.type == "identifier"]
    return refs


def _macro_arguments(node):
    """
    Macro arguments are not parsed, only split into tokens. A name followed by
    parentheses is a call: println!("{}", total(x)).
    """
    refs = []
    tokens = node.children
    for i, token in enumerate(tokens[:-1]):
        follows = tokens[i + 1]
        if token.type == "identifier" and follows.type == "token_tree" and text(follows)[0] == "(":
            before = text(tokens[i - 1]) if i else ""
            receiver = text(tokens[i - 2]) if before in (".", "::") and i > 1 else ""
            refs += reference(receiver if before in (".", "::") else None, text(token))
    return refs


RUST = LanguageSpec(
    module="tree_sitter_rust",
    rules={
        "struct_item": _item("struct"),
        "union_item": _item("struct", "union"),
        "enum_item": _item("enum"),
        "trait_item": _item("interface"),
        "type_item": _item("type"),
        "function_item": _function,
        "mod_item": _module,
        "const_item": _constant,
        "static_item": _constant,
        "macro_definition": _item("macro"),
        "impl_item": _impl,
    },
    refs={
        "call_expression": _call,
        "struct_expression": lambda n: reference(None, name_of(n)),
        "macro_invocation": lambda n: reference(None, n.child_by_field_name("macro")),
        "token_tree": _macro_arguments,
    },
    function_scopes=frozenset({"closure_expression"}),
)
