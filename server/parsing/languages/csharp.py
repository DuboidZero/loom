"""C#."""
from .base import (LanguageSpec, Symbol, child_of_type, function_symbol, has_child, in_type,
                   instantiates, name_of, reference, text)

_KEYWORDS = ("static", "abstract", "async", "override", "partial")


def _modifiers(node) -> tuple:
    """(keywords, tags)"""
    keywords = {text(c) for c in node.children if c.type == "modifier"}
    tags = [f"[{name_of(attribute)}]" for c in node.children if c.type == "attribute_list"
            for attribute in c.named_children if attribute.type == "attribute"]
    return keywords, (*tags, *(k for k in _KEYWORDS if k in keywords))


def _type(kind, *extra):
    def rule(node, scope, in_function):
        return [Symbol(kind, name_of(node), (*_modifiers(node)[1], *extra))]
    return rule


def _record(node, scope, in_function):
    kind = "struct" if has_child(node, "struct") else "class"
    return _type(kind, "record")(node, scope, in_function)


def _method(node, scope, in_function):
    if node.child_by_field_name("body") is None:
        return None  # a signature; calls should reach the implementation
    name, extra = name_of(node), ()
    if node.type == "constructor_declaration":
        extra = ("constructor",)
    elif node.type == "destructor_declaration":
        name, extra = f"~{name}", ("destructor",)
    return [function_symbol(name, scope, (*_modifiers(node)[1], *extra))]


def _field(node, scope, in_function):
    if not in_type(scope):
        return None
    keywords, tags = _modifiers(node)
    constant = "const" in keywords or {"static", "readonly"} <= keywords
    declaration = child_of_type(node, "variable_declaration")
    return [
        Symbol("constant" if constant else "property", name_of(d), tags, owns=False)
        for d in declaration.named_children if d.type == "variable_declarator"
    ]


def _property(node, scope, in_function):
    # Getters and setters can hold code, so a property owns its calls
    return [Symbol("property", name_of(node), _modifiers(node)[1], is_function=True)]


def _call(node):
    callee = node.child_by_field_name("function")
    if callee.type == "member_access_expression":
        return reference(callee.children[0], name_of(callee))
    if callee.type == "conditional_access_expression":
        binding = child_of_type(callee, "member_binding_expression")
        return reference(callee.children[0], name_of(binding)) if binding else []
    return reference(None, callee) if callee.type in ("identifier", "generic_name") else []


def _argument(node):
    """A method passed by name"""
    values = node.named_children
    return [text(values[-1])] if values and values[-1].type == "identifier" else []


CSHARP = LanguageSpec(
    module="tree_sitter_c_sharp",
    rules={
        "class_declaration": _type("class"),
        "struct_declaration": _type("struct"),
        "record_declaration": _record,
        "interface_declaration": _type("interface"),
        "enum_declaration": _type("enum"),
        "delegate_declaration": _type("type", "delegate"),
        "method_declaration": _method,
        "constructor_declaration": _method,
        "destructor_declaration": _method,
        "local_function_statement": _method,
        "field_declaration": _field,
        "property_declaration": _property,
    },
    refs={
        "invocation_expression": _call,
        "object_creation_expression": instantiates(),
        "argument": _argument,
    },
    function_scopes=frozenset({"lambda_expression", "anonymous_method_expression"}),
)
