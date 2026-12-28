"""
Reads one source file and picks the parser for its language.

Worker processes run this. They only load the `parsing` package, so keep
anything the web server needs out of it: on Windows, every worker loads all of
its imports again.
"""
import logging
import os
import re

from .model import FileGraph
from .python_ast import parse_python
from .treesitter import parse_treesitter, supports

logger = logging.getLogger(__name__)

# Pattern name in COMPILED_PATTERNS -> node type in the graph
_TYPE_LABEL_MAP: dict[str, str] = {
    "function":  "function",
    "arrow":     "function",
    "method":    "function",
    "class":     "class",
    "interface": "interface",
    "struct":    "struct",
    "module":    "module",
}

# Languages whose blocks are terminated with `end` instead of `}`.
_END_BLOCK_LANGS: frozenset = frozenset({"elixir"})

# For the languages that parsing.languages does not cover
COMPILED_PATTERNS: dict = {
    "elixir": {
        "function":  re.compile(r'defp?\s+([a-zA-Z_][a-zA-Z0-9_?!]*)\s*\('),
        "module":    re.compile(r'defmodule\s+([A-Z][a-zA-Z0-9_.]*)\s+do'),
        "interface": re.compile(r'defprotocol\s+([A-Z][a-zA-Z0-9_.]*)\s+do'),
    },
    "zig": {
        "function": re.compile(r'(?:pub\s+)?fn\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*\('),
        "struct":   re.compile(r'const\s+([A-Z][a-zA-Z0-9_]*)\s*=\s*(?:struct|union|enum)\s*\{'),
    },
    "scala": {
        "function":  re.compile(r'def\s+([a-zA-Z_][a-zA-Z0-9_$`]*)\s*(?:\[[^\]]*\])?\s*(?:\(|:)'),
        "class":     re.compile(
            r'(?:case\s+|abstract\s+|sealed\s+|final\s+)?class\s+([a-zA-Z_][a-zA-Z0-9_$]*)'
        ),
        "module":    re.compile(r'object\s+([a-zA-Z_][a-zA-Z0-9_$]*)'),
        "interface": re.compile(r'trait\s+([a-zA-Z_][a-zA-Z0-9_$]*)'),
    },
    "r": {
        "function": re.compile(r'([a-zA-Z_.][a-zA-Z0-9_.]*)\s*(?:<-|=)\s*function\s*\('),
    },
    "perl": {
        "function": re.compile(r'sub\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*(?:\{|\()'),
        "class":    re.compile(r'package\s+([a-zA-Z_][a-zA-Z0-9_:]*)\s*;'),
    },
}

def extract_code_block(source, start_index):
    """
    The source of a brace-delimited function or class starting at `start_index`.

    The parameter list is skipped before looking for the body, because it can
    contain braces of its own: `function foo({ a, b }) { ... }`. Without a body,
    only the signature is returned.
    """
    n = len(source)

    first_open_paren = -1
    first_open_brace = -1
    for j in range(start_index, min(start_index + 300, n)):
        c = source[j]
        if c == '(' and first_open_paren == -1:
            first_open_paren = j
        if c == '{':
            first_open_brace = j
            break

    # Skip the parameter list
    scan_from = start_index
    if first_open_paren != -1 and (first_open_brace == -1 or first_open_paren < first_open_brace):
        paren_depth = 0
        close_paren_pos = first_open_paren
        for j in range(first_open_paren, n):
            c = source[j]
            if c == '(':
                paren_depth += 1
            elif c == ')':
                paren_depth -= 1
                if paren_depth == 0:
                    close_paren_pos = j
                    break
        scan_from = close_paren_pos + 1

    # Find where the body opens
    body_start = -1
    for j in range(scan_from, min(scan_from + 80, n)):
        c = source[j]
        if c == '{':
            body_start = j
            break
        if c == ';':  # a declaration without a body
            break

    if body_start == -1:
        return source[start_index:scan_from]

    # Read up to the brace that closes it
    brace_count = 0
    for k in range(body_start, n):
        c = source[k]
        if c == '{':
            brace_count += 1
        elif c == '}':
            brace_count -= 1
            if brace_count == 0:
                return source[start_index:k + 1]

    # Never closed: broken or unfinished code
    return source[start_index:body_start]

def extract_end_block(source: str, start_index: int) -> str:
    """
    The source of a block that is closed by `end`, starting at `start_index`.
    Counts lines that open or close a block, and gives up after 200 lines.
    """
    _OPEN_KW = frozenset({
        'def', 'defp', 'class', 'module', 'do', 'if', 'unless',
        'while', 'until', 'for', 'begin', 'case', 'function',
        'defmodule', 'defprotocol',
    })
    MAX_LINES = 200
    lines_collected = []
    depth = 1
    i = source.find('\n', start_index)
    if i == -1:
        return source[start_index:]
    lines_collected.append(source[start_index:i])
    i += 1
    n = len(source)
    while i < n and depth > 0 and len(lines_collected) < MAX_LINES:
        line_end = source.find('\n', i)
        if line_end == -1:
            line_end = n
        line = source[i:line_end]
        lines_collected.append(line)
        tok = line.strip().split()
        if tok:
            first = tok[0]
            if first in _OPEN_KW:
                depth += 1
            elif first == 'end':
                depth -= 1
        i = line_end + 1
    return '\n'.join(lines_collected)


_IDENTIFIER = re.compile(r"[A-Za-z_]\w*")
_KEYWORD_SKIP = frozenset({
    'if', 'for', 'while', 'return', 'switch', 'template',
    'public', 'private', 'protected', 'static', 'void',
    'new', 'delete', 'throw', 'catch', 'try', 'import',
    'export', 'from', 'const', 'let', 'var',
})

def parse_regex_structure(source: str, lang_key: str, graph: FileGraph) -> None:
    """
    Parses languages without a tree-sitter definition, with regular expressions.
    Finds names but not nesting, so repeats are taken
    to be overlapping patterns matching the same symbol twice.
    """
    extractor = extract_end_block if lang_key in _END_BLOCK_LANGS else extract_code_block
    seen: set = set()
    for type_label, compiled_pattern in COMPILED_PATTERNS.get(lang_key, {}).items():
        node_type = _TYPE_LABEL_MAP.get(type_label, 'function')
        for match in compiled_pattern.finditer(source):
            # Some patterns have one group per way to write the declaration
            name = next((g for g in match.groups() if g is not None), None)
            if not name or name in _KEYWORD_SKIP or (node_type, name) in seen:
                continue
            seen.add((node_type, name))
            code = extractor(source, match.start())
            line = source.count('\n', 0, match.start()) + 1
            symbol = graph.add(node_type, name, graph.root, code, line, line + code.count('\n'))
            symbol.node["refs"].extend(i for i in _IDENTIFIER.findall(code) if i != name)

# Languages without a tree-sitter definition
_REGEX_LANGS = {
    '.ex': 'elixir', '.exs': 'elixir', '.zig': 'zig', '.scala': 'scala',
    '.r': 'r', '.pl': 'perl', '.pm': 'perl',
}

def _is_minified(name: str, source: str) -> bool:
    """
    True for code that a tool packed into a few very long lines. Its thousands
    of one-letter functions are of no use in a graph. Long lines of data, such
    as an embedded image, do not count.
    """
    if ".min." in name:
        return True
    return len(source) > 20_000 and sum(
        line.count(";") for line in source.split("\n") if len(line) > 500) > 200


def parse_file_structure(file_path: str, base_path: str, include_minified: bool = False) -> tuple:
    """
    Parses a single file into (nodes, links), starting with the file's own node.
    Minified code only gets that one, marked as such, unless it is asked for.
    Python uses `ast`, most languages use tree-sitter, the rest use regex.
    """
    rel_path = os.path.relpath(file_path, base_path).replace('\\', '/')
    file_id = f'file:{rel_path}'
    file_node = {'id': file_id, 'label': os.path.basename(rel_path), 'type': 'file', 'path': rel_path}

    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            if file_path.endswith('.ipynb'):
                import nbformat  # slow to load, and rarely needed
                source = '\n'.join(
                    c['source'] for c in nbformat.read(f, as_version=4).cells
                    if c.cell_type == 'code'
                )
            else:
                source = f.read()
        file_node['code'] = source
    except Exception:
        return [file_node], []

    if not include_minified and _is_minified(file_node['label'], source):
        file_node['minified'] = True
        return [file_node], []

    ext = os.path.splitext(file_path)[1].lower()
    graph = FileGraph(rel_path, file_id)
    try:
        if ext in ('.py', '.ipynb'):
            parse_python(source, graph)
        elif supports(ext):
            parse_treesitter(source, ext, graph)
        elif ext in _REGEX_LANGS:
            parse_regex_structure(source, _REGEX_LANGS[ext], graph)
    except SyntaxError:
        pass  # Python 2 or a broken file: show it without symbols
    except Exception:
        logger.exception("Loom: could not parse %s", rel_path)
    nodes, links = graph.finish()
    return [file_node, *nodes], links

def process_file_wrapper(args):
    """parse_file_structure() for Pool, which passes a single argument."""
    return parse_file_structure(*args)
