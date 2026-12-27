"""Python and Jupyter, parsed with the standard library."""
import ast
import re

from .model import TYPE_KINDS, FileGraph

_FUNCS = (ast.FunctionDef, ast.AsyncFunctionDef)
_ENUM_BASES = {"Enum", "IntEnum", "StrEnum", "Flag", "IntFlag"}
_CONSTANT = re.compile(r"_*[A-Z][A-Z0-9_]*$")


def _last_name(node):
    """`a.b.c` -> `c`, `f(...)` -> name of `f`."""
    if isinstance(node, ast.Call):
        node = node.func
    if isinstance(node, ast.Attribute):
        return node.attr
    return node.id if isinstance(node, ast.Name) else None


def _attribute_ref(node: ast.Attribute) -> str:
    """How calls.py expects a method call: `a.b.c` -> `b.c`."""
    receiver = _last_name(node.value) or ""
    # super().save() looks the method up on the class, like self.save()
    if receiver in ("self", "cls", "super"):
        receiver = "self"
    return f"{receiver}.{node.attr}"


def _local_names(func) -> set:
    """Parameters and assigned names, which hide functions of the same name."""
    names = set()
    stack = [func.args, *func.body]
    while stack:
        node = stack.pop()
        if isinstance(node, ast.arg):
            names.add(node.arg)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names.add(node.id)
        if not isinstance(node, (*_FUNCS, ast.ClassDef, ast.Lambda)):
            stack.extend(ast.iter_child_nodes(node))
    return names


def parse_python(source: str, graph: FileGraph) -> None:
    """Adds the symbols in a Python file to `graph`, with everything they refer to."""
    lines = source.splitlines()

    def code_of(node):
        return "\n".join(lines[node.lineno - 1:node.end_lineno])

    def visit(node, scope, in_function, hidden):
        if isinstance(node, (*_FUNCS, ast.ClassDef)):
            define(node, scope, in_function, hidden)
            return
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and not in_function and scope.kind != "enum":
            for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                if isinstance(target, ast.Name) and _CONSTANT.match(target.id):
                    graph.add("constant", target.id, scope, code_of(node), node.lineno, node.end_lineno)
        if scope.node:
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                scope.node["refs"].append(_attribute_ref(node.func))
            elif isinstance(node, ast.Attribute):
                # Uncalled attributes are mostly data; self.method is a callback
                if (ref := _attribute_ref(node)).startswith("self."):
                    scope.node["refs"].append(ref)
            elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id not in hidden:
                scope.node["refs"].append(node.id)
        for child in ast.iter_child_nodes(node):
            visit(child, scope, in_function, hidden)

    def define(node, scope, in_function, hidden):
        decorators = [_last_name(d) for d in node.decorator_list]
        tags = [f"@{d}" for d in decorators if d]
        # Only decorators like @app.get("/") are part of the label, as [@get]
        prefix = ""
        for dec in node.decorator_list:
            if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute):
                prefix = f"[@{dec.func.attr}] "

        is_class = isinstance(node, ast.ClassDef)
        if is_class:
            kind = "enum" if any(_last_name(b) in _ENUM_BASES for b in node.bases) else "class"
        else:
            kind = "method" if scope.kind in TYPE_KINDS else "function"
            if node.name == "__init__":
                tags.append("constructor")
        inner = graph.add(kind, node.name, scope, code_of(node), node.lineno, node.end_lineno,
                          tags, label=f"{prefix}{node.name}")

        # Decorators, defaults and bases are evaluated in the enclosing scope
        body = set(map(id, node.body))
        for child in ast.iter_child_nodes(node):
            if id(child) not in body:
                visit(child, scope, in_function, hidden)
        names = hidden if is_class else hidden | _local_names(node)
        for child in node.body:
            visit(child, inner, in_function or not is_class, names)

    for statement in ast.parse(source).body:
        visit(statement, graph.root, False, frozenset())
