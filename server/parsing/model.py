"""The node model shared by every parser."""

# Nodes that own members. A function directly inside one of these is a method.
TYPE_KINDS = frozenset({"class", "interface", "struct", "enum", "extension"})
# Nodes shown with trailing parentheses.
CALL_KINDS = frozenset({"function", "method"})


class Scope:
    """Where newly found symbols are attached. `node` is None for the file."""

    __slots__ = ("kind", "qualname", "node", "owner", "outer")

    def __init__(self, kind, qualname, node=None, owner=None, outer=None):
        self.kind = kind
        self.qualname = qualname
        self.node = node
        # Name of a type declared elsewhere (Go receivers, Rust impl blocks,
        # C++ `A::b` definitions). Matched to its node in FileGraph.finish().
        self.owner = owner
        self.outer = outer

    def enclosing_type(self):
        """The nearest class-like scope around this one, or None."""
        scope = self
        while scope and scope.kind not in TYPE_KINDS and scope.kind != "component":
            scope = scope.outer
        return scope


class FileGraph:
    """
    Collects the symbols of one file.

    IDs are `type:relative/path:Outer.name`. The frontend uses them as React
    keys, so they must be unique: repeats get `#2`, `#3` in source order.
    """

    def __init__(self, rel_path: str, file_id: str):
        self.rel_path = rel_path
        self.file_id = file_id
        self.root = Scope("file", "")
        self._nodes = []
        self._owners = {}
        self._used = set()

    def add(self, kind, name, scope, code, line, end_line, tags=(), label=None) -> Scope:
        name = name.replace("::", ".").replace(":", ".")
        qualname = f"{scope.qualname}.{name}" if scope.qualname else name
        base = node_id = f"{kind}:{self.rel_path}:{qualname}"
        n = 2
        while node_id in self._used:
            node_id = f"{base}#{n}"
            n += 1
        self._used.add(node_id)
        node = {
            "id": node_id,
            "label": label or (f"{name}()" if kind in CALL_KINDS else name),
            "type": kind,
            "name": name,
            "qualname": qualname,
            "parent": scope.node["id"] if scope.node else self.file_id,
            "line": line,
            "end_line": end_line,
            "tags": list(tags),
            "code": code,
            "refs": [],
        }
        if scope.owner:
            self._owners[node_id] = scope.owner
        self._nodes.append(node)
        return Scope(kind, qualname, node, outer=scope)

    def finish(self) -> tuple:
        """Returns (nodes, links), with every parent before its children."""
        types = {}
        for node in self._nodes:
            if node["type"] in TYPE_KINDS or node["type"] == "module":
                types.setdefault(node["qualname"], node["id"])
        for node in self._nodes:
            owner = self._owners.get(node["id"])
            if owner in types and types[owner] != node["id"]:
                node["parent"] = types[owner]

        children = {}
        for node in self._nodes:
            children.setdefault(node["parent"], []).append(node)
        ordered = []
        stack = list(reversed(children.get(self.file_id, [])))
        while stack:
            node = stack.pop()
            ordered.append(node)
            stack.extend(reversed(children.get(node["id"], [])))

        for node in ordered:
            node["refs"] = list(dict.fromkeys(node["refs"]))  # in source order
        links = [{"source": n["parent"], "target": n["id"]} for n in ordered]
        return ordered, links
