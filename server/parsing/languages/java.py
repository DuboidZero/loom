"""Java."""
from .base import (LanguageSpec, Symbol, child_of_type, function_symbol, in_type, instantiates,
                   name_of, reference, text)

_KEYWORDS = ("static", "abstract", "default", "synchronized")


def _modifiers(node) -> tuple:
    """(keywords, tags)"""
    modifiers = child_of_type(node, "modifiers")
    if modifiers is None:
        return set(), ()
    keywords = {c.type for c in modifiers.children}
    tags = ["@" + name_of(c) for c in modifiers.children if c.type.endswith("annotation")]
    return keywords, (*tags, *(k for k in _KEYWORDS if k in keywords))


def _type(kind, *extra):
    def rule(node, scope, in_function):
        return [Symbol(kind, name_of(node), (*_modifiers(node)[1], *extra))]
    return rule


def _method(node, scope, in_function):
    if node.child_by_field_name("body") is None:
        return None  # a signature; calls should reach the implementation
    extra = () if node.type == "method_declaration" else ("constructor",)
    return [function_symbol(name_of(node), scope, (*_modifiers(node)[1], *extra))]


def _field(node, scope, in_function):
    if not in_type(scope):
        return None
    keywords, tags = _modifiers(node)
    constant = node.type == "constant_declaration" or {"static", "final"} <= keywords
    return [
        Symbol("constant" if constant else "property", name_of(d), tags, owns=False)
        for d in node.children_by_field_name("declarator")
    ]


def _method_reference(node):
    """`this::save`, `Cart::total`"""
    receiver, _, name = text(node).rpartition("::")
    return reference(receiver, name) if name != "new" else reference(None, receiver)


JAVA = LanguageSpec(
    module="tree_sitter_java",
    rules={
        "class_declaration": _type("class"),
        "record_declaration": _type("class", "record"),
        "interface_declaration": _type("interface"),
        "annotation_type_declaration": _type("interface", "annotation"),
        "enum_declaration": _type("enum"),
        "method_declaration": _method,
        "constructor_declaration": _method,
        "compact_constructor_declaration": _method,
        "field_declaration": _field,
        "constant_declaration": _field,
    },
    refs={
        "method_invocation": lambda n: reference(n.child_by_field_name("object"), name_of(n)),
        "object_creation_expression": instantiates(),
        "method_reference": _method_reference,
    },
    function_scopes=frozenset({"lambda_expression"}),
)
