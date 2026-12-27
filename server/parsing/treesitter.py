"""Runs a language definition from `languages` over a tree-sitter syntax tree."""
import importlib
import logging
from functools import lru_cache

from .languages import LANGUAGES
from .model import FileGraph, Scope

logger = logging.getLogger(__name__)


@lru_cache(maxsize=None)
def _parser(ext: str):
    """The parser for a file extension, or None. Loaded once per process."""
    spec = LANGUAGES.get(ext)
    if spec is None:
        return None
    try:
        from tree_sitter import Language, Parser
        module = importlib.import_module(spec.module)
        return Parser(Language(getattr(module, spec.function)()))
    except Exception:
        logger.exception("Loom: tree-sitter grammar for %s failed to load", ext)
        return None


def supports(ext: str) -> bool:
    """True if files with this extension can be parsed here."""
    return _parser(ext) is not None


def _apply(rule, node, *args):
    """
    Runs one rule. Half-written code gives trees with missing parts, which
    should cost one symbol and not the rest of the file.
    """
    try:
        return rule(node, *args)
    except Exception as e:
        logger.debug("Loom: skipped %s on line %d: %r", node.type, node.start_point[0] + 1, e)
        return None


def parse_treesitter(source: str, ext: str, graph: FileGraph) -> None:
    """
    Adds the symbols in a file to `graph`, with everything they refer to. The
    rules for the language decide what counts as a symbol or a reference.
    """
    spec = LANGUAGES[ext]
    data = source.encode("utf-8", "replace")
    tree = _parser(ext).parse(data)

    # Explicit stack: generated code can nest deeper than Python's recursion limit
    stack = [(tree.root_node, graph.root, False)]
    while stack:
        node, scope, in_function = stack.pop()
        kind = node.type

        ref = spec.refs.get(kind)
        if ref and scope.node:
            scope.node["refs"].extend(_apply(ref, node) or ())

        rule = spec.rules.get(kind)
        found = _apply(rule, node, scope, in_function) if rule else None
        if found:
            if isinstance(found, Scope):  # members of a type declared elsewhere
                scope = found
            else:
                for symbol in found:
                    shown = symbol.node or node
                    first = symbol.start or shown
                    target = symbol.scope or scope
                    inner = graph.add(
                        symbol.kind, symbol.name, target,
                        data[first.start_byte:shown.end_byte].decode("utf-8", "replace"),
                        first.start_point[0] + 1, shown.end_point[0] + 1, symbol.tags,
                    )
                    # Plain values never own what is inside them
                    if symbol.owns:
                        scope = inner
                        in_function = in_function or symbol.is_function
        elif kind in spec.function_scopes:
            in_function = True

        for child in reversed(node.children):
            if child.is_named:
                stack.append((child, scope, in_function))
