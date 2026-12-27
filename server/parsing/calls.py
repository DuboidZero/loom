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


def resolve_calls(nodes: list) -> list:
    """Returns `call` links for every reference with one clear target."""
    kinds = {n["id"]: n["type"] for n in nodes}
    places = {}
    index = defaultdict(list)
    for node in nodes:
        if "name" not in node:
            continue
        places[node["id"]] = _location(node)
        if node["type"] in CALLABLE:
            index[(places[node["id"]][1], node["name"])].append(node)

    def scope_of(node):
        return node["qualname"][:-len(node["name"])].rstrip(".")

    def pick(pool, path):
        local = [n for n in pool if places[n["id"]][0] == path]
        pool = local or pool
        # Overloads share a file and full name; any of them will do
        same = len({(places[n["id"]][0], n["qualname"]) for n in pool}) == 1
        return pool[0] if same else None

    def find(ref, caller):
        path, family = places[caller["id"]]
        receiver, dot, name = ref.rpartition(".")
        candidates = index.get((family, name))
        if not candidates:
            return None

        scopes = [caller["qualname"]]
        while scopes[-1]:
            scopes.append(scopes[-1].rpartition(".")[0])

        if not dot or receiver == "self":
            for scope in scopes:
                pool = [n for n in candidates if scope_of(n) == scope]
                if receiver == "self":
                    pool = [n for n in pool if kinds.get(n["parent"]) not in _FUNCTION_LIKE]
                elif family not in _IMPLICIT_THIS:
                    pool = [n for n in pool if n["type"] != "method"]
                if not scope:
                    pool = [n for n in pool if places[n["id"]][0] == path]
                if pool:
                    return pick(pool, path)

        # Functions declared inside another function are invisible from outside
        visible = [n for n in candidates if kinds.get(n["parent"]) not in _FUNCTION_LIKE]
        if not dot:
            return pick([n for n in visible if n["type"] != "method"], path)
        if receiver == "self":
            return pick([n for n in visible if n["type"] == "method"], path)
        if receiver:
            # Type.method(), then module.function()
            pool = [n for n in visible if scope_of(n).rpartition(".")[2] == receiver]
            if not pool:
                pool = [n for n in visible if not scope_of(n)
                        and receiver in places[n["id"]][0].rsplit(".", 1)[0].split("/")[-2:]]
            if pool:
                return pick(pool, path)
        return None if name in _COMMON_METHODS else pick(visible, path)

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
