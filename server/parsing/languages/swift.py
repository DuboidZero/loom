"""Swift."""
from .base import (LanguageSpec, Symbol, child_of_type, declares, function_symbol, in_type, last_name,
                   name_of, reference, text)

# One node type covers all of these; the keyword tells them apart
_KINDS = {"class": "class", "actor": "class", "struct": "struct", "enum": "enum", "extension": "extension"}


def _tags(node) -> tuple:
    modifiers = child_of_type(node, "modifiers")
    if modifiers is None:
        return ()
    attributes = ["@" + last_name(text(c)[1:]) for c in modifiers.children if c.type == "attribute"]
    return (*attributes, *(k for k in (text(c) for c in modifiers.children) if k in ("static", "override", "mutating")))


def _type(node, scope, in_function):
    keyword = next((c.type for c in node.children if c.type in _KINDS), "class")
    name = last_name(node.child_by_field_name("name"))
    tags = _tags(node) + (("actor",) if keyword == "actor" else ())
    return [Symbol(_KINDS[keyword], name, tags)] if name else None


def _function(node, scope, in_function):
    if node.child_by_field_name("body") is None:
        return None
    return [function_symbol(name_of(node), scope, _tags(node))]


def _lifecycle(name, tag):
    def rule(node, scope, in_function):
        return [function_symbol(name, scope, (*_tags(node), tag))] if node.child_by_field_name("body") else None
    return rule


def _property(node, scope, in_function):
    if in_function:
        return None
    pattern = node.child_by_field_name("name")
    name = text(pattern.child_by_field_name("bound_identifier")) if pattern else ""
    fixed = text(child_of_type(node, "value_binding_pattern")) == "let"
    tags = _tags(node)
    if not name or not (fixed or in_type(scope)):
        return None
    if fixed and (not in_type(scope) or "static" in tags):
        return [Symbol("constant", name, tags, owns=False)]
    computed = node.child_by_field_name("computed_value") is not None
    return [Symbol("property", name, tags, owns=computed, is_function=computed)]


def _call(node):
    callee, suffix = node.named_child(0), child_of_type(node, "call_suffix")
    refs = []
    if callee.type == "simple_identifier":
        refs = [text(callee)]
    elif callee.type == "navigation_expression":
        refs = reference(callee.child_by_field_name("target"),
                         callee.child_by_field_name("suffix").child_by_field_name("suffix"))
    arguments = child_of_type(suffix, "value_arguments") if suffix else None
    for argument in arguments.named_children if arguments else ():
        value = argument.child_by_field_name("value")
        if value is not None and value.type == "simple_identifier":
            refs.append(text(value))
    return refs


SWIFT = LanguageSpec(
    module="tree_sitter_swift",
    rules={
        "class_declaration": _type,
        "protocol_declaration": declares("interface"),
        "typealias_declaration": declares("type"),
        "function_declaration": _function,
        "init_declaration": _lifecycle("init", "constructor"),
        "deinit_declaration": _lifecycle("deinit", "destructor"),
        "property_declaration": _property,
    },
    refs={"call_expression": _call},
    function_scopes=frozenset({"lambda_literal"}),
)
