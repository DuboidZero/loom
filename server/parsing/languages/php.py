"""PHP."""
from .base import (LanguageSpec, Symbol, child_of_type, function_symbol, name_of, reference, text)


def _tags(node) -> tuple:
    attributes = node.child_by_field_name("attributes")
    names = [text(attribute.named_child(0)) for group in attributes.named_children
             for attribute in group.named_children if attribute.type == "attribute"] if attributes else []
    keywords = [c.type.removesuffix("_modifier") for c in node.children
                if c.type in ("static_modifier", "abstract_modifier", "final_modifier")]
    return (*(f"#[{n}]" for n in names), *keywords)


def _type(kind, *extra):
    return lambda node, scope, in_function: [Symbol(kind, name_of(node), (*_tags(node), *extra))]


def _function(node, scope, in_function):
    if node.child_by_field_name("body") is None:
        return None  # a signature; calls should reach the implementation
    name = name_of(node)
    tags = (*_tags(node), "constructor") if name == "__construct" else _tags(node)
    return [function_symbol(name, scope, tags)]


def _constants(node, scope, in_function):
    if in_function:
        return None
    return [Symbol("constant", text(c.named_child(0)), owns=False)
            for c in node.named_children if c.type == "const_element"]


def _properties(node, scope, in_function):
    return [Symbol("property", name_of(c).lstrip("$"), _tags(node), owns=False)
            for c in node.named_children if c.type == "property_element"]


def _promoted(node, scope, in_function):
    """`__construct(private Db $db)`"""
    owner = scope.enclosing_type()
    return [Symbol("property", name_of(node).lstrip("$"), owns=False, scope=owner)] if owner else None


def _call(node):
    callee = node.child_by_field_name("function")
    return reference(None, callee) if callee.type in ("name", "qualified_name") else []


PHP = LanguageSpec(
    module="tree_sitter_php",
    function="language_php",
    rules={
        "class_declaration": _type("class"),
        "trait_declaration": _type("interface", "trait"),
        "interface_declaration": _type("interface"),
        "enum_declaration": _type("enum"),
        "function_definition": _function,
        "method_declaration": _function,
        "const_declaration": _constants,
        "property_declaration": _properties,
        "property_promotion_parameter": _promoted,
    },
    refs={
        "function_call_expression": _call,
        "member_call_expression": lambda n: reference(n.child_by_field_name("object"), name_of(n)),
        "nullsafe_member_call_expression": lambda n: reference(n.child_by_field_name("object"), name_of(n)),
        "scoped_call_expression": lambda n: reference(n.child_by_field_name("scope"), name_of(n)),
        "object_creation_expression": lambda n: reference(None, child_of_type(n, "name", "qualified_name")),
    },
    function_scopes=frozenset({"anonymous_function", "arrow_function"}),
)
