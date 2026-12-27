"""Dart."""
from .base import (LanguageSpec, Symbol, child_of_type, declares, function_symbol, has_child, in_type,
                   last_name, name_of, text)

_SIGNATURES = {"function_signature": (), "getter_signature": ("getter",), "setter_signature": ("setter",),
               "constructor_signature": ("constructor",), "factory_constructor_signature": ("constructor",),
               "operator_signature": ("operator",)}


def _function(node, scope, in_function):
    """A body. The grammar puts the signature just before it, as a sibling."""
    outer = node.prev_named_sibling
    while outer is not None and outer.type == "comment":
        outer = outer.prev_named_sibling
    signature = outer
    tags = []
    if outer is not None and outer.type in ("method_signature", "declaration"):
        if has_child(outer, "static"):
            tags.append("static")
        signature = child_of_type(outer, *_SIGNATURES)
    if signature is None or signature.type not in _SIGNATURES:
        return None
    if signature.type == "operator_signature":
        name = "operator" + text(child_of_type(signature, "binary_operator", "[]", "[]=", "~"))
    elif "constructor" in _SIGNATURES[signature.type]:
        # `A.named(...)`: the class is already the parent
        names = [text(c) for c in signature.children if c.type == "identifier"]
        name = names[-1] if names else ""
    else:
        name = name_of(signature)
    if not name:
        return None
    return [function_symbol(name, scope, (*tags, *_SIGNATURES[signature.type]), start=outer)]


def _fixed_value(node, scope, in_function):
    return None if in_function else [Symbol("constant", text(node.named_child(0)), owns=False)]


def _field(node, scope, in_function):
    if in_function or not in_type(scope):
        return None
    return [Symbol("property", text(node.named_child(0)), owns=False)]


def _mixin(node, scope, in_function):
    return [Symbol("interface", text(child_of_type(node, "identifier")), ("mixin",))]


def _extension(node, scope, in_function):
    name = name_of(node) or last_name(node.child_by_field_name("class"))
    return [Symbol("extension", name)] if name else None


def _call(node):
    """`(...)` after a name: the grammar lists `a`, `.b` and `(...)` side by side."""
    if not has_child(node, "argument_part"):
        return []
    refs = []
    for argument in child_of_type(child_of_type(node, "argument_part"), "arguments").named_children:
        if argument.type == "argument" and argument.named_child_count == 1 \
                and argument.named_child(0).type == "identifier":
            refs.append(text(argument))
    callee = node.prev_named_sibling
    if callee is None:
        return refs
    if callee.type in ("identifier", "type_identifier"):
        return [*refs, text(callee)]
    member = child_of_type(callee, "unconditional_assignable_selector", "conditional_assignable_selector")
    if callee.type == "unconditional_assignable_selector":  # super.save()
        member = callee
    name = text(child_of_type(member, "identifier")) if member else ""
    if not name:
        return refs
    target = callee.prev_named_sibling
    receiver = ""
    if target is not None:
        if target.type in ("this", "super"):
            receiver = "self"
        elif target.type == "identifier":
            receiver = text(target)
    return [*refs, f"{receiver}.{name}"]


DART = LanguageSpec(
    module="tree_sitter_dart",
    rules={
        "class_definition": declares("class"),
        "enum_declaration": declares("enum"),
        "mixin_declaration": _mixin,
        "extension_declaration": _extension,
        "type_alias": lambda node, scope, _: [Symbol("type", text(node.named_child(0)), owns=False)],
        "function_body": _function,
        "static_final_declaration": _fixed_value,
        "initialized_identifier": _field,
    },
    refs={
        "selector": _call,
        "new_expression": lambda n: [last_name(child_of_type(n, "type_identifier"))],
        "const_object_expression": lambda n: [last_name(child_of_type(n, "type_identifier"))],
    },
    function_scopes=frozenset({"function_expression"}),
)
