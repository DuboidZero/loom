"""JavaScript, TypeScript and JSX."""
import re
from dataclasses import replace

from .base import LanguageSpec, Symbol, declares, members_of, name_of, text

_FUNCTIONS = ("arrow_function", "function_expression", "generator_function")
# const save = useCallback(() => ...): the variable is the function
_WRAPPERS = {"memo", "forwardRef", "observer", "useCallback", "debounce", "throttle"}
_GLOBALS = {"exports", "module", "window", "globalThis", "self"}
_JSX = re.compile(rb"</|/>|createElement")
_HOOK = re.compile(r"use[A-Z]")


def _receiver(node) -> str:
    """The last name of what a member is read from; empty if it has none."""
    if node is None:
        return ""
    if node.type in ("this", "super"):
        return "self"
    if node.type == "member_expression":
        return text(node.child_by_field_name("property"))
    return text(node) if node.type == "identifier" else ""


def _reference(node) -> list:
    if node is None:
        return []
    if node.type == "identifier":
        return [text(node)]
    if node.type == "member_expression":
        return [f"{_receiver(node.child_by_field_name('object'))}.{_name(node, 'property')}"]
    return []


def _name(node, field="name") -> str:
    return name_of(node, field).strip("\"'")


def _callback(node) -> list:
    """A function passed by name: `save` or `this.save`."""
    if node is None:
        return []
    return [r for r in _reference(node) if "." not in r or r.startswith("self.")]


def _tags(node) -> tuple:
    decorators = [c for c in node.children if c.type == "decorator"]
    sibling = node.prev_named_sibling
    while sibling is not None and sibling.type == "decorator":
        decorators.insert(0, sibling)
        sibling = sibling.prev_named_sibling
    tags = ["@" + text(d)[1:].split("(")[0] for d in decorators]
    tags += [c.type for c in node.children if c.type in ("static", "async", "get", "set")]
    return tuple({"get": "getter", "set": "setter"}.get(t, t) for t in tags)


def _function(name, body, tags=(), **kwargs) -> list:
    if name[:1].isupper() and _JSX.search(body.text):
        return [Symbol("component", name, tuple(tags), is_function=True, **kwargs)]
    if _HOOK.match(name):
        tags = (*tags, "hook")
    return [Symbol("function", name, tuple(tags), is_function=True, **kwargs)]


def _function_value(node):
    """The function a variable holds, looking through memo() and similar."""
    while node is not None and node.type == "call_expression":
        callee = _reference(node.child_by_field_name("function"))
        if not callee or callee[0].rpartition(".")[2] not in _WRAPPERS:
            return None
        arguments = node.child_by_field_name("arguments").named_children
        node = arguments[0] if arguments else None
    return node if node is not None and node.type in _FUNCTIONS else None


def _declaration(node, scope, in_function):
    return _function(_name(node) or "default", node, _tags(node))


def _class(node, scope, in_function):
    heritage = next((c for c in node.children if c.type == "class_heritage"), None)
    is_component = re.search(r"\b(Pure)?Component\b", text(heritage)) is not None
    return [Symbol("component" if is_component else "class", _name(node) or "default", _tags(node))]


def _variable(node, scope, in_function):
    name = node.child_by_field_name("name")
    value = node.child_by_field_name("value")
    if name.type != "identifier" or value is None:
        return None
    name = text(name)
    # Show the whole `const x = ...` unless it declares several names
    shown = node.parent if node.parent.named_child_count == 1 else node
    if (function := _function_value(value)) is not None:
        return _function(name, function, node=shown)
    if value.type == "class":
        return [Symbol("class", name, node=shown)]
    if in_function or scope.kind not in ("file", "module"):
        return None
    is_import = value.type == "call_expression" and _reference(value.child_by_field_name("function")) == ["require"]
    if is_import or not text(node.parent).startswith("const"):
        return None
    return [Symbol("constant", name, node=shown)]


def _member(node, scope, in_function):
    """Methods of classes, and of objects that are not local to a function."""
    if node.parent.type == "object":
        if in_function:
            return None
        kind = "method" if scope.qualname else "function"
        return [Symbol(kind, _name(node), _tags(node), is_function=True)]
    name = _name(node)
    tags = _tags(node)
    return [Symbol("method", name, (*tags, "constructor") if name == "constructor" else tags, is_function=True)]


def _pair(node, scope, in_function):
    """`save: () => {}` in an object"""
    if in_function or _function_value(node.child_by_field_name("value")) is None:
        return None
    return [Symbol("method" if scope.qualname else "function", _name(node, "key"), is_function=True)]


def _field(node, scope, in_function):
    name = _name(node) or _name(node, "property")
    if not name:
        return None
    if _function_value(node.child_by_field_name("value")) is not None:
        return [Symbol("method", name, _tags(node), is_function=True)]
    return [Symbol("property", name, _tags(node), owns=False)]


def _parameter_property(node, scope, in_function):
    """TypeScript `constructor(private db: Db)`"""
    owner = scope.enclosing_type()
    if owner and any(c.type in ("accessibility_modifier", "readonly") for c in node.children):
        return [Symbol("property", _name(node, "pattern"), owns=False, scope=owner)]
    return None


def _assignment(node, scope, in_function):
    left = node.child_by_field_name("left")
    right = _function_value(node.child_by_field_name("right"))
    if right is None:
        return None
    if left.type != "member_expression":
        return None if in_function or left.type != "identifier" else _function(text(left), right)
    name, target = _name(left, "property"), left.child_by_field_name("object")
    if target.type == "this":
        owner = scope.enclosing_type()
        return [Symbol("method", name, is_function=True, scope=owner)] if owner else None
    if in_function:
        return None
    if target.type == "member_expression" and _name(target, "property") == "prototype":
        target = target.child_by_field_name("object")
    owner = text(target)
    if owner == "module" and name == "exports":
        name = _name(right) or "default"
    if owner.split(".")[0] in _GLOBALS:
        return _function(name, right)
    if target.type != "identifier" or scope.qualname:
        return None
    return [Symbol("method", name, is_function=True, scope=members_of(owner, scope))]


def _export(node, scope, in_function):
    """`export default () => {}`"""
    value = _function_value(node.child_by_field_name("value"))
    return _function(_name(value) or "default", value) if value is not None else None


def _call(node):
    arguments = node.child_by_field_name("arguments")
    refs = _reference(node.child_by_field_name("function") or node.child_by_field_name("constructor"))
    for argument in arguments.named_children if arguments is not None else ():
        refs += _callback(argument)
    return refs


def _jsx_tag(node):
    return [r for r in _reference(node.child_by_field_name("name")) if r.rpartition(".")[2][:1].isupper()]


JAVASCRIPT = LanguageSpec(
    module="tree_sitter_javascript",
    rules={
        "function_declaration": _declaration,
        "generator_function_declaration": _declaration,
        "class_declaration": _class,
        "variable_declarator": _variable,
        "method_definition": _member,
        "pair": _pair,
        "field_definition": _field,
        "assignment_expression": _assignment,
        "export_statement": _export,
    },
    refs={
        "call_expression": _call,
        "new_expression": _call,
        "jsx_opening_element": _jsx_tag,
        "jsx_self_closing_element": _jsx_tag,
        "jsx_expression": lambda node: _callback(node.named_child(0)),
        "pair": lambda node: _callback(node.child_by_field_name("value")),
        "shorthand_property_identifier": lambda node: [text(node)],
    },
    function_scopes=frozenset({*_FUNCTIONS, "method_definition"}),
)

TYPESCRIPT = replace(
    JAVASCRIPT,
    module="tree_sitter_typescript",
    function="language_typescript",
    rules={
        **JAVASCRIPT.rules,
        "abstract_class_declaration": _class,
        "public_field_definition": _field,
        "required_parameter": _parameter_property,
        "interface_declaration": declares("interface"),
        "type_alias_declaration": declares("type"),
        "enum_declaration": declares("enum"),
        "internal_module": declares("module"),
        "module": declares("module"),
    },
)

TSX = replace(TYPESCRIPT, function="language_tsx")
