"""Go."""
from .base import LanguageSpec, Symbol, function, last_name, members_of, name_of, reference, text

_TYPE_KINDS = {"struct_type": "struct", "interface_type": "interface"}


def _receiver(node) -> tuple:
    """(variable, type) of `func (c *Cart) ...`"""
    parameter = node.child_by_field_name("receiver").named_child(0)
    if parameter is None:
        return "", ""
    return name_of(parameter), last_name(parameter.child_by_field_name("type"))


def _method(node, scope, in_function):
    _, owner = _receiver(node)
    if not owner:
        return None
    return [Symbol("method", name_of(node), is_function=True, scope=members_of(owner, scope))]


def _type(node, scope, in_function):
    kind = _TYPE_KINDS.get(node.child_by_field_name("type").type, "type")
    return [Symbol(kind, name_of(node))]


def _constant(node, scope, in_function):
    if in_function:
        return None
    names = [text(n) for n in node.children_by_field_name("name") if n.type == "identifier"]
    return [Symbol("constant", n, owns=False) for n in names if n != "_"] or None


def _is_receiver(node) -> bool:
    """True for `c` inside `func (c *Cart) ...`"""
    name, parent = text(node), node.parent
    while parent is not None and parent.type != "method_declaration":
        parent = parent.parent
    return parent is not None and _receiver(parent)[0] == name


def _call(node):
    callee = node.child_by_field_name("function")
    refs = []
    if callee.type == "selector_expression":
        operand = callee.child_by_field_name("operand")
        receiver = "self" if operand.type == "identifier" and _is_receiver(operand) else operand
        refs = reference(receiver, callee.child_by_field_name("field"))
    elif callee.type in ("identifier", "index_expression"):
        refs = reference(None, callee)
    refs += [text(a) for a in node.child_by_field_name("arguments").named_children if a.type == "identifier"]
    return refs


GO = LanguageSpec(
    module="tree_sitter_go",
    rules={
        "function_declaration": function(),
        "method_declaration": _method,
        "type_spec": _type,
        "type_alias": _type,
        "const_spec": _constant,
    },
    refs={
        "call_expression": _call,
        "composite_literal": lambda n: reference(None, n.child_by_field_name("type")),
    },
    function_scopes=frozenset({"func_literal"}),
)
