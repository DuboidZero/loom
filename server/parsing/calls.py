"""
Links callers to callees.

Parsers record the names each symbol refers to. Those are matched from the
closest scope outwards. When several symbols fit equally well no link is made,
because a missing link misleads less than a wrong one.
"""
from collections import defaultdict

CALLERS = frozenset({"function", "method", "component", "class", "interface",
                     "struct", "enum", "module", "extension", "property"})
CALLABLE = frozenset({"function", "method", "component", "class", "struct",
                      "enum", "macro"})
_FUNCTION_LIKE = ("function", "method", "component")

# Languages that can call each other directly
_FAMILIES = {
    "py": ("py", "ipynb"),
    "js": ("js", "jsx", "ts", "tsx"),
    "c": ("c", "h", "cpp", "hpp"),
    "jvm": ("java", "kt", "kts", "scala"),
    "sh": ("sh", "bash"),
    "ex": ("ex", "exs"),
    "pl": ("pl", "pm"),
}
_FAMILY_OF = {ext: family for family, exts in _FAMILIES.items() for ext in exts}

# In these a bare `save()` inside a class can mean `this.save()`
_IMPLICIT_THIS = frozenset({"c", "jvm", "cs", "swift", "dart", "rb"})

# Built-in collection and string methods. On an unknown receiver these are
# almost never the one method in the repository that shares the name.
_COMMON_METHODS = frozenset("""
    add all any append apply at call catch clear clone close concat contains copy count
    delete each encode decode entries equals extend filter find first flush forEach format
    get has includes index indexOf insert is_empty isEmpty items iter join keys last len
    length list load lower map match max min next open parse pop print push put read reduce
    remove replace reset reverse run set size slice some sort split start stop strip test
    then toString to_s to_string trim update upper values write
""".split())


def _location(node) -> tuple:
    """The file of a node, and the group of languages it belongs to."""
    path = node["id"].split(":", 2)[1]
    ext = path.rsplit(".", 1)[-1].lower()
    return path, _FAMILY_OF.get(ext, ext)


class _Pool:
    """Symbols that fit a reference equally well, before looking at files."""

    def __init__(self, nodes, places):
        self.by_path = defaultdict(list)
        for node in nodes:
            self.by_path[places[node["id"]][0]].append(node)
        paths = list(self.by_path.values())
        self.anywhere = self._only(paths[0]) if len(paths) == 1 else None

    @staticmethod
    def _only(nodes):
        # Overloads share a file and full name; any of them will do
        return nodes[0] if len({n["qualname"] for n in nodes}) == 1 else None

    def pick(self, path):
        """The one clear target for a caller in `path`, whose own file goes first."""
        local = self.by_path.get(path)
        return self._only(local) if local else self.anywhere


class _Candidates:
    """
    The symbols that share a name and a group of languages. Thousands can share
    one in a large repository, and each is looked up as often, so every way of
    narrowing them down is worked out once.
    """

    def __init__(self, nodes, kinds, places):
        self.places = places
        self.by_scope = defaultdict(list)
        # Functions declared inside another function are invisible from outside
        self.visible = []
        self.in_function = set()
        for node in nodes:
            self.by_scope[_scope_of(node)].append(node)
            if kinds.get(node["parent"]) in _FUNCTION_LIKE:
                self.in_function.add(node["id"])
            else:
                self.visible.append(node)
        self.pools = {}

    def _pool(self, key, choose):
        if key not in self.pools:
            nodes = choose()
            self.pools[key] = _Pool(nodes, self.places) if nodes else None
        return self.pools[key]

    def in_scope(self, scope, on_self, methods):
        """Declared directly in `scope`. `on_self` leaves out what is local to a function."""
        nodes = self.by_scope.get(scope)
        return nodes and self._pool(("scope", scope, on_self, methods), lambda: [
            n for n in nodes
            if (n["id"] not in self.in_function if on_self else methods or n["type"] != "method")])

    def of_type(self, methods):
        """Visible from anywhere: only methods, or everything else."""
        return self._pool(("type", methods), lambda: [
            n for n in self.visible if (n["type"] == "method") == methods])

    def on_receiver(self, receiver):
        """`receiver.name()`: Type.method(), then module.function()."""
        return self._pool(("receiver", receiver), lambda: [
            n for n in self.visible if _scope_of(n).rpartition(".")[2] == receiver
        ] or [
            n for n in self.visible if not _scope_of(n)
            and receiver in self.places[n["id"]][0].rsplit(".", 1)[0].split("/")[-2:]])

    def everything(self):
        return self._pool("all", lambda: self.visible)


def _scope_of(node) -> str:
    """The full name of what a node is declared in, empty at the top of a file."""
    return node["qualname"][:-len(node["name"])].rstrip(".")


def resolve_calls(nodes: list) -> list:
    """Returns `call` links for every reference with one clear target."""
    kinds = {n["id"]: n["type"] for n in nodes}
    places = {}
    named = defaultdict(list)
    for node in nodes:
        if "name" not in node:
            continue
        places[node["id"]] = _location(node)
        if node["type"] in CALLABLE:
            named[(places[node["id"]][1], node["name"])].append(node)
    index = {key: _Candidates(group, kinds, places) for key, group in named.items()}

    def find(ref, caller):
        path, family = places[caller["id"]]
        receiver, dot, name = ref.rpartition(".")
        candidates = index.get((family, name))
        if not candidates:
            return None

        on_self = receiver == "self"
        if not dot or on_self:
            scope = caller["qualname"]
            while True:
                pool = candidates.in_scope(scope, on_self, family in _IMPLICIT_THIS)
                # At the top of a file, only that file counts
                if pool and (scope or path in pool.by_path):
                    return pool.pick(path)
                if not scope:
                    break
                scope = scope.rpartition(".")[0]
            pool = candidates.of_type(methods=on_self)
            return pool and pool.pick(path)

        if receiver:
            pool = candidates.on_receiver(receiver)
            if pool:
                return pool.pick(path)
        if name in _COMMON_METHODS:
            return None
        pool = candidates.everything()
        return pool and pool.pick(path)

    links = []
    for node in nodes:
        if node["type"] not in CALLERS:
            continue
        seen = {node["id"]}
        for ref in node.get("refs", ()):
            target = find(ref, node)
            if target and target["id"] not in seen:
                seen.add(target["id"])
                links.append({"source": node["id"], "target": target["id"], "type": "call"})
    return links
