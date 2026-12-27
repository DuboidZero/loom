"""Ruby."""
from .base import LanguageSpec, Symbol, function_symbol, last_name, name_of, text

_ACCESSORS = {"attr_accessor", "attr_reader", "attr_writer"}
# Identifiers here name something instead of calling it
_NAMING = {"method_parameters", "block_parameters", "lambda_parameters", "optional_parameter",
           "keyword_parameter", "splat_parameter", "hash_splat_parameter", "block_parameter",
           "destructured_parameter", "left_assignment_list", "alias", "undef", "exception_variable"}


def _type(kind):
    return lambda node, scope, in_function: [Symbol(kind, name_of(node))]


def _method(node, scope, in_function):
    name = name_of(node)
    tags = []
    block = node.parent.parent  # None for a method at the top of a file
    if node.type == "singleton_method" or (block and block.type == "singleton_class"):
        tags.append("static")
    if name == "initialize":
        tags.append("constructor")
    return [function_symbol(name, scope, tags)]


def _constant(node, scope, in_function):
    left = node.child_by_field_name("left")
    return [Symbol("constant", text(left))] if left.type == "constant" and not in_function else None


def _symbols(node) -> list:
    arguments = node.child_by_field_name("arguments")
    return [text(a)[1:] for a in arguments.named_children if a.type == "simple_symbol"] if arguments else []


def _accessors(node, scope, in_function):
    if in_function or name_of(node, "method") not in _ACCESSORS:
        return None
    return [Symbol("property", name, owns=False) for name in _symbols(node)] or None


def _call(node):
    name, receiver = name_of(node, "method"), node.child_by_field_name("receiver")
    if receiver is None:
        # Symbols often name methods: before_action :authenticate
        return [] if name in _ACCESSORS else [name, *_symbols(node)]
    if receiver.type == "self":
        return [f"self.{name}"]
    if name == "new":
        return [last_name(receiver)]
    return [f"{last_name(receiver) if receiver.type in ('constant', 'identifier', 'scope_resolution') else ''}.{name}"]


def _bare(node):
    """`save` with no arguments looks like a variable; it may be a call."""
    parent = node.parent
    if parent.type in _NAMING:
        return []
    for role in ("name", "method", "left"):
        if parent.child_by_field_name(role) == node:
            return []
    return [text(node)]


RUBY = LanguageSpec(
    module="tree_sitter_ruby",
    rules={
        "class": _type("class"),
        "module": _type("module"),
        "method": _method,
        "singleton_method": _method,
        "assignment": _constant,
        "call": _accessors,
    },
    refs={"call": _call, "identifier": _bare},
)
