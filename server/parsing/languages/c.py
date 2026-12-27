"""C and C++."""
from dataclasses import replace

from .base import (LanguageSpec, Symbol, declares, function_symbol, has_child,
                   in_type, instantiates, members_of, name_of, reference, text)


def _declared(node):
    """The name inside a declarator such as `*(*name)(int)`."""
    while node is not None and node.type.endswith("declarator"):
        node = node.child_by_field_name("declarator") or (
            node.named_child(node.named_child_count - 1) if node.named_child_count else None)
    return node


def _is_function(node) -> bool:
    while node is not None and node.type in ("pointer_declarator", "reference_declarator"):
        node = node.child_by_field_name("declarator") or node.named_child(node.named_child_count - 1)
    return node is not None and node.type == "function_declarator"


def _shown(node) -> tuple:
    """(source to show, tags), including a `template <...>` line above."""
    if node.parent is not None and node.parent.type == "template_declaration":
        return node.parent, ("template",)
    return node, ()


def _function(node, scope, in_function):
    declarator = node.child_by_field_name("declarator")
    if not _is_function(declarator) or not has_child(node, "compound_statement", "try_statement",
                                                     "default_method_clause", "field_initializer_list"):
        return None
    shown, tags = _shown(node)
    *owners, name = text(_declared(declarator)).split("::")
    name = name.strip()
    owners = [o.split("<")[0].strip() for o in owners if o.strip()]
    if not name:
        return None
    if owners:
        scope = members_of(".".join(owners), scope)
    if in_type(scope):
        type_name = scope.qualname.rpartition(".")[2]
        if name.lstrip("~") == type_name:
            tags = (*tags, "destructor" if name[0] == "~" else "constructor")
    return [function_symbol(name, scope, tags, node=shown)._replace(scope=scope)]


def _type(kind, *extra):
    def rule(node, scope, in_function):
        name = name_of(node)
        if not name or node.child_by_field_name("body") is None:
            return None  # a use or forward declaration, not a definition
        shown, tags = _shown(node)
        return [Symbol(kind, name.replace("::", "."), (*tags, *extra), node=shown)]
    return rule


_TYPEDEF_KINDS = {"struct_specifier": "struct", "union_specifier": "struct", "enum_specifier": "enum"}


def _typedef(node, scope, in_function):
    name = text(_declared(node.child_by_field_name("declarator")))
    source = node.child_by_field_name("type")
    if not name or source is None:
        return None
    if source.type in _TYPEDEF_KINDS:
        if name_of(source) == name:
            return None  # typedef struct A {} A: the struct itself is enough
        if not name_of(source):
            tags = ("union",) if source.type == "union_specifier" else ()
            return [Symbol(_TYPEDEF_KINDS[source.type], name, tags)]
    return [Symbol("type", name, owns=False)]


def _constant(node, scope, in_function):
    if in_function or not any(text(c) in ("const", "constexpr") for c in node.children if c.type == "type_qualifier"):
        return None
    symbols = []
    for declarator in node.children_by_field_name("declarator"):
        has_value = declarator.type == "init_declarator" or node.child_by_field_name("default_value")
        name = _declared(declarator)
        if has_value and name is not None and name.type in ("identifier", "field_identifier"):
            symbols.append(Symbol("constant", text(name), owns=False))
    return symbols or None


def _macro(node, scope, in_function):
    # `#define HEADER_H` has no value: an include guard or a switch
    if node.type == "preproc_def" and node.child_by_field_name("value") is None:
        return None
    return [Symbol("macro", name_of(node), owns=False)]


def _call(node):
    callee = node.child_by_field_name("function")
    refs = []
    if callee is None:
        return refs
    if callee.type == "field_expression":
        refs = reference(callee.child_by_field_name("argument"), callee.child_by_field_name("field"))
    elif callee.type == "qualified_identifier":
        receiver, _, name = text(callee).partition("<")[0].rpartition("::")
        refs = reference(receiver or None, name)
    elif callee.type in ("identifier", "template_function"):
        refs = reference(None, callee)
    for argument in node.child_by_field_name("arguments").named_children:
        if argument.type == "pointer_expression":  # &callback
            argument = argument.child_by_field_name("argument")
        if argument is not None and argument.type == "identifier":
            refs.append(text(argument))
    return refs


C = LanguageSpec(
    module="tree_sitter_c",
    rules={
        "function_definition": _function,
        "struct_specifier": _type("struct"),
        "union_specifier": _type("struct", "union"),
        "enum_specifier": _type("enum"),
        "type_definition": _typedef,
        "declaration": _constant,
        "preproc_def": _macro,
        "preproc_function_def": _macro,
    },
    refs={"call_expression": _call},
)

CPP = replace(
    C,
    module="tree_sitter_cpp",
    rules={
        **C.rules,
        "class_specifier": _type("class"),
        "field_declaration": _constant,
        "namespace_definition": declares("module"),
        "alias_declaration": declares("type"),
        "concept_definition": declares("interface", tags=("concept",)),
    },
    refs={**C.refs, "new_expression": instantiates()},
    function_scopes=frozenset({"lambda_expression"}),
)
