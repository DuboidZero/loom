"""
Builds what the AI gets to read: the selected code, what surrounds it in the call
graph, and the question.

Everything has to fit into the model's context. Each part takes from the same
budget, given in characters, and says so when something was left out of it.
"""
import re
from dataclasses import dataclass

# Limits in tokens, only to stop an answer that never ends: a short explanation
# takes about 100, a detailed one about 500
MAX_BRIEF = 400
MAX_ANSWER = 2000

EXPLAIN_RULES = (
    "You explain code to the programmer who has it open. They can read code, so tell them what it is for "
    "and what is easy to miss, not what each line does. Use only what the code shows. Say \"probably\" when "
    "you infer something. Put identifiers in backticks."
)

EXPLAIN_BRIEFLY = (
    "Explain `{name}` in 2 or 3 sentences, 60 words at most. Start with what it does and returns, then say what "
    "the code that uses it needs that for. If the code plainly does not do what its name or comment "
    "promises, end with what is wrong; most code is fine, and then say nothing about problems.\n"
    "Plain text: no headings, lists or code blocks. Do not go through the steps or praise the code.\n\n"
    "Example of the style: `parse_port` turns a string such as \"8080\" into a port number, or returns `None` if "
    "it is not one. `load_config` relies on the `None` to fall back to the default port."
)

EXPLAIN_IN_DETAIL = (
    "Explain `{name}` in detail, under these headings. Leave out a heading if you have nothing specific to say.\n"
    "## What it does\nIts purpose and result.\n"
    "## How it works\nThe idea behind it and the rules that decide the result. Do not mention local variables or go through the steps.\n"
    "## Edge cases\nInputs with a surprising or wrong result, and what happens for them.\n"
    "## How it fits in\nWho uses it and what they rely on.\n"
    "Say each thing once. No introduction, no summary at the end, no general advice."
)

# Repeated right before the question. After a lot of code, a small model has
# forgotten the rules at the start.
REMIND_EXPLAIN = (
    "Now explain `{name}` in 3 to 5 sentences of plain text, 90 words at most: what it is for and what comes out, "
    "the rule that decides the result, and what it does when that is unclear or nothing fits. The descriptions in "
    "the comments matter more than the steps. Do not mention local variables and do not retell the code from top to "
    "bottom. No list, no headings, no closing summary."
)
REMIND_ANSWER = (
    "Now answer the question in the first sentence, and add at most three more. No introduction, no headings, "
    "no closing summary."
)
REMIND_DETAIL = (
    "Now answer the question in detail: first the answer itself, then the code that shows it, and the cases where it "
    "is different. Say each thing once. No introduction and no closing summary."
)
# Goes into the question, which may itself ask for a short answer
WANTS_MORE = "\n\n(You answered this briefly before. I want the long version now: at least five sentences.)"
_ASKS_TO_EXPLAIN = re.compile(r"^\W*(please |can you |could you )?(explain|describe|summari[sz]e|what does .*\bdo\b|what is (this|it))", re.I)
_ASKS_FOR_MORE = re.compile(r"detail|step.by.step|in depth|line.by.line|thorough|\blong|walk me through|list\b|\ball\b|every", re.I)

CHAT_RULES = (
    "You answer a programmer's questions about the code they selected in Loom. It is shown below.\n\n"
    "- The first sentence answers the question. Questions with \"is\", \"does\" or \"can\" get a yes or no first.\n"
    "- Then add only what is needed to back that up, and stop. Most answers take 1 to 4 sentences.\n"
    "- Use a list only for separate items, one short line each. Show code only if they ask for it.\n"
    "- No headings, introductions, summaries or offers to help, unless they ask for a long explanation.\n"
    "- Follow the actual code step by step before you answer, but give only the conclusion.\n"
    "- Use only what is shown, but search all of it: the answer is usually there. Only if it is not, say what is missing. Say \"probably\" when you infer something.\n"
    "- Call something a bug only if the code does not do what its name or comment promises. Say which line, and for which input.\n"
    "- Put identifiers in backticks. If they are just chatting or joking, chat back.\n"
)


@dataclass
class Graph:
    """The open repository. The call lookups map an ID to IDs, in source order."""
    nodes: dict
    calls: dict
    callers: dict

    def members(self, node_id: str) -> list:
        return [n for n in self.nodes.values() if n.get("parent") == node_id]


def path_of(node_id: str) -> str:
    """The file a node is in. IDs are `type:path:name`."""
    return node_id.split(":", 2)[1] if ":" in node_id else ""


_TEST_PATH = re.compile(
    r"(^|/)(tests?|__tests__|specs?)/|(^|/)(test_[^/]*|conftest\.py)$|[._-](test|spec)s?\.\w+$", re.I)


def is_test(node_id: str) -> bool:
    """Tests use everything, but do not show what it is for."""
    return bool(_TEST_PATH.search(path_of(node_id)))


def _name(node: dict) -> str:
    return node.get("name") or node.get("label", "")


# --- Code that may be too long ---

LONG_LINE = 1000  # characters; only shortened if the code does not fit


def shorten(code: str, limit: int, question: str = "", members=(), first_line: int = 1) -> tuple:
    """
    The parts of `code` that matter most, in at most `limit` characters, with a
    mark at every gap. Returns (code, number of lines left out).

    `members` are the nodes declared in it, and `first_line` is where it starts
    in its file. Kept first are its beginning, the first line of every member,
    and what `question` mentions. The rest is filled up from the top.
    """
    if len(code) <= limit:
        return code, 0
    lines = [line if len(line) <= LONG_LINE else f"{line[:LONG_LINE // 4]} [... rest of a long line left out ...]"
             for line in code.split("\n")]
    kept = set()
    room = limit - 60

    def keep(indexes):
        nonlocal room
        for i in indexes:
            if i in kept or not 0 <= i < len(lines):
                continue
            # A line on its own also takes a mark for the gap before it
            cost = len(lines[i]) + 1 + (0 if i - 1 in kept else 40)
            if cost <= room:
                kept.add(i)
                room -= cost

    words = {w.lower() for w in re.findall(r"\w{3,}", question)}
    keep(range(12))
    spans = [(_name(m).lower(), m["line"] - first_line, m["end_line"] - first_line) for m in members if "line" in m]
    for name, start, end in spans:
        if name in words:
            keep(range(start, end + 1))
    keep(start for _, start, _ in spans)
    for word in words:
        found = [i for i, line in enumerate(lines) if re.search(rf"\b{re.escape(word)}\b", line, re.I)]
        if len(found) <= 20:  # more often, it says nothing about this question
            for i in found:
                keep(range(i - 2, i + 3))
    keep(range(len(lines) - 5, len(lines)))
    keep(range(len(lines)))

    out, last = [], -1
    for i in sorted(kept):
        if i > last + 1:
            out.append(f"[... {i - last - 1} lines left out ...]")
        out.append(lines[i])
        last = i
    if last < len(lines) - 1:
        out.append(f"[... {len(lines) - 1 - last} lines left out ...]")
    return "\n".join(out), len(lines) - len(kept)


_COMMENT = ("#", "//", "/*", "*", '"""', "'''", "--")


def signature(node: dict) -> str:
    """The declaration of a node, with the first lines of its documentation."""
    out, declared = [], False
    for line in node.get("code", "").split("\n")[:20]:
        text = line.strip()
        comment = text.startswith(_COMMENT)
        if not text or text.startswith("@") or (declared and not comment):
            if declared:
                break
            continue
        out.append(line)
        if not comment and text.endswith((":", "{", ";", ")", "=>")):
            declared = True
        if len(out) >= 6:
            break
    return "\n".join(out)[:400]


# --- The call chain ---

FLOW_QUESTION = re.compile(
    r"pipeline|\bflow|step.by.step|end.to.end|start to (end|finish)|sequence|in (what|which) order|in order\b"
    r"|entry.?point|call (chain|path|graph|tree|stack)|\btrace|walk me through|gets? here|leads? (here|to this)"
    r"|(right|just|what|happens?|called|runs?|comes?) .{0,30}(before|after)|big picture|fits? in", re.I)

MAX_CHAIN = 60      # rows
MAX_SIBLINGS = 14   # calls shown of one function


def _way_in(graph: Graph, node_id: str) -> tuple:
    """
    The shortest path to a node from something that nothing calls, and the
    other places it can be reached from.
    """
    came_from = {node_id: None}
    queue, entries = [node_id], []
    for current in queue:
        callers = [c for c in graph.callers.get(current, ()) if c in graph.nodes and c != current]
        if not callers:
            entries.append(current)
        for caller in callers:
            if caller not in came_from and len(came_from) < 500:
                came_from[caller] = current
                queue.append(caller)
    entries.sort(key=is_test)
    # Without an entry point, everything that leads here is one big cycle
    step = entries[0] if entries else queue[-1]
    path = []
    while step:
        path.append(step)
        step = came_from[step]
    others = [e for e in entries[1:] if not is_test(e)]
    return path, others


def call_chain(graph: Graph, node_id: str) -> tuple:
    """
    What runs around a node, from the entry point on: rows with an ID, a label,
    a file and a depth, in the order of the calls. Also returns other entry
    points.
    """
    if node_id not in graph.nodes or not (graph.calls.get(node_id) or graph.callers.get(node_id)):
        return [], []
    path, others = _way_in(graph, node_id)
    on_path = set(path)
    rows, opened = [], set()

    def add(current, depth, below):
        if len(rows) >= MAX_CHAIN:
            return
        node = graph.nodes[current]
        rows.append({"id": current, "label": _name(node), "file": path_of(current), "depth": depth,
                     "selected": current == node_id})
        if current == node_id:
            below = 2
        elif current in on_path:
            below = 1
        if below == 0 or current in opened:
            return
        opened.add(current)
        called = [c for c in graph.calls.get(current, ()) if c in graph.nodes]
        shown = called[:MAX_SIBLINGS] + [c for c in called[MAX_SIBLINGS:] if c in on_path]
        for c in shown:
            add(c, depth + 1, below - 1)

    add(path[0], 0, 0)
    return rows, [{"id": o, "label": _name(graph.nodes[o]), "file": path_of(o)} for o in others[:8]]


def _chain_text(rows: list, others: list, way: list) -> str:
    out = ["# Call order around it", "",
           "From the call graph. A function calls the ones indented below it, from top to bottom. The first line is "
           "where it starts. A repeated call is only listed the first time, and calls that Loom could not resolve are "
           "missing. Name only functions from this list, and "
           "keep their order.", ""]
    for row in rows:
        mark = "  <- the selected one" if row["selected"] else ""
        out.append(f"{'  ' * row['depth']}- `{row['label']}` ({row['file']}){mark}")
    if others:
        out.append("\nIt can also be reached from: " + ", ".join(f"`{o['label']}` ({o['file']})" for o in others))
    if len(way) > 1:
        names = " -> ".join(f"`{name}`" for name in way)
        out.append(f"\nThe way to `{way[-1]}` is {names}. The entry point is `{way[0]}`, not the direct caller.")
    return "\n".join(out)


# --- Prompts ---

def _block(title: str, code: str, lang: str = "") -> str:
    return f"{title}\n```{lang}\n{code}\n```"


def _code_note(left_out: int, total: int) -> str:
    return (f"{left_out} of its {total} lines were left out, at the marks. If the answer may be in those, say so."
            if left_out else "")


def _callers(graph: Graph, node_id: str, most: int) -> list:
    """The ones in the same file first, then the ones that call the most. Tests only if nothing else calls it."""
    callers = [c for c in graph.callers.get(node_id, ()) if c in graph.nodes and c != node_id]
    callers = [c for c in callers if not is_test(c)] or callers
    callers.sort(key=lambda c: (path_of(c) != path_of(node_id), -len(graph.calls.get(c, ()))))
    return callers[:most]


def _caller_blocks(graph: Graph, node_id: str, most: int, limit: int) -> list:
    """The code around each call, rather than the start of each caller."""
    name = _name(graph.nodes.get(node_id, {}))
    return [_block(f"`{_name(graph.nodes[c])}` ({path_of(c)}):",
                   shorten(graph.nodes[c].get("code", ""), limit, name)[0])
            for c in _callers(graph, node_id, most)]


def _callee_blocks(graph: Graph, node_id: str, most: int) -> list:
    """What it calls, only as it is declared."""
    callees = [graph.nodes[c] for c in graph.calls.get(node_id, ()) if c in graph.nodes and c != node_id]
    return [_block(f"`{_name(n)}` ({path_of(n['id'])}):", signature(n)) for n in callees[:most]]


def _named_blocks(graph: Graph, node_id: str, question: str) -> list:
    """The whole code of members, callees and callers that the question names."""
    words = set(re.findall(r"\w{3,}", question))
    nearby = {n["id"]: n for n in graph.members(node_id)}
    for other in (*graph.calls.get(node_id, ()), *graph.callers.get(node_id, ())):
        if other in graph.nodes and other != node_id:
            nearby[other] = graph.nodes[other]
    named = [n for n in nearby.values() if _name(n) in words]
    return [_block(f"`{_name(n)}` ({path_of(n['id'])}):", shorten(n.get("code", ""), 6000, question)[0])
            for n in named[:3]]


def file_intro(graph: Graph, node_id: str) -> str:
    """
    What the comment at the top of a node's file says, if it has one. It often
    gives the reasons that the code itself does not.
    """
    source = graph.nodes.get(f"file:{path_of(node_id)}", {}).get("code", "").lstrip()[:3000]
    source = re.sub(r"^#!.*\n", "", source).lstrip()
    found = (re.match(r"[rRuU]?(\"\"\"|''')(.*?)\1", source, re.S) or re.match(r"(/\*)(.*?)\*/", source, re.S))
    text = found.group(2) if found else re.match(r"(?:[ \t]*(?:#|//|--).*\n?)*", source).group()
    text = re.sub(r"^[ \t]*(//[/!]?|#+|--+|\*+)[ \t]?", "", text, flags=re.M).strip()
    if re.search(r"copyright|licen[sc]e|spdx|eslint|generated", text, re.I):
        return ""
    return text[:700]


def _fitting(blocks: list, room: int) -> list:
    """The first blocks that fit into `room` characters."""
    out = []
    for block in blocks:
        room -= len(block) + 2
        if room < 0:
            break
        out.append(block)
    return out


def _total(blocks: list) -> int:
    return sum(len(b) + 2 for b in blocks)


def explain_prompt(graph: Graph, node: dict, detailed: bool, docs: str, budget: int) -> tuple:
    """
    Messages that ask for an explanation of a node, and how many lines of its
    code did not fit. Project documentation goes first if space runs out, then
    the callers.
    """
    name = node["label"]
    task = (EXPLAIN_IN_DETAIL if detailed else EXPLAIN_BRIEFLY).format(name=name)
    intro = file_intro(graph, node["id"])
    room = budget - len(EXPLAIN_RULES) - len(task) - len(intro) - 300
    source = node.get("code", "")
    code, left_out = shorten(source, room, "", graph.members(node["id"]), node.get("line", 1))
    room -= len(code)
    callees = _fitting(_callee_blocks(graph, node["id"], 5), room)
    room -= _total(callees)
    callers = _fitting(_caller_blocks(graph, node["id"], 5, 2000), room)
    room -= _total(callers)

    # What stays the same for the next symbol comes first, so Ollama can reuse
    # it, and the code to explain comes last, or the model explains its callers
    parts = [f"PROJECT DOCUMENTATION:\n{docs}" if docs and len(docs) < room else ""]
    if callers:
        parts += [f"CODE THAT USES `{name}`:", *callers]
    if callees:
        parts += [f"WHAT `{name}` CALLS:", *callees]
    if intro:
        parts.append(f"WHAT ITS FILE SAYS ABOUT ITSELF:\n{intro}")
    if code:
        parts.append(_block(f"THE {node['type'].upper()} TO EXPLAIN, `{name}`:", code))
    parts += [_code_note(left_out, source.count("\n") + 1), task]
    return [{"role": "system", "content": EXPLAIN_RULES},
            {"role": "user", "content": "\n\n".join(p for p in parts if p)}], left_out


MAX_HISTORY = 12


def chat_prompt(graph: Graph, context: dict, history: list, budget: int, detailed: bool = False) -> tuple:
    """
    Messages that answer the last one in `history` about the selected node, and
    what the window shows with the answer: `chain`, the call order if the
    question is about that, and `left_out`, the lines of code that did not fit.
    `detailed` asks for a longer answer than usual.

    `context` describes the selection, as sent by the window.
    """
    node_id = context.get("nodeId", "")
    node = graph.nodes.get(node_id, {})
    history = [{"role": m["role"], "content": m["content"]} for m in history[-MAX_HISTORY:]]
    question = history[-1]["content"] if history else ""
    path = context.get("filePath") or path_of(node_id) or "unknown"
    lang = path.rsplit(".", 1)[-1].lower() if "." in path else ""

    head = (f"{CHAT_RULES}\n---\n\n# The selected {context.get('nodeType', 'code')}\n\n"
            f"`{context.get('nodeLabel', 'unknown')}` in `{path}`")
    intro = file_intro(graph, node_id)
    chain, others = call_chain(graph, node_id)
    asks_for_flow = bool(FLOW_QUESTION.search(question))
    way = [_name(graph.nodes[i]) for i in _way_in(graph, node_id)[0]] if chain else []
    if asks_for_flow and chain:
        about = _chain_text(chain, others, way)
    elif len(way) > 1:
        about = "# How it is reached\n\n" + " -> ".join(f"`{name}`" for name in way)
    else:
        about = ""
    if isinstance(context.get("neighbors"), dict):  # sent while a call graph is open
        shown = context["neighbors"].get("nodes", [])[:15]
        about += "\n\n# Shown in the open call graph\n\n" + ", ".join(f"`{n}`" for n in shown)

    room = budget - len(head) - len(about) - len(question) - len(intro) - 1100
    named = _fitting(_named_blocks(graph, node_id, question), room // 2)
    room -= _total(named)
    source = node.get("code") or context.get("code") or ""
    code, left_out = shorten(source, room, question, graph.members(node_id), node.get("line", 1))
    room -= len(code)
    callees = _fitting(_callee_blocks(graph, node_id, 8), room)
    room -= _total(callees)
    earlier = []
    for message in reversed(history[:-1]):
        room -= len(message["content"])
        if room < 0:
            break
        earlier.insert(0, message)
    callers = _fitting(_caller_blocks(graph, node_id, 3, 1500), room)

    # The selected code comes after its surroundings, or a small model answers
    # about a caller instead
    parts = [head]
    if callees:
        parts += ["# What it calls", *callees]
    if callers:
        parts += ["# Code that uses it", *callers]
    if code:
        parts += [f"# The selected code, `{context.get('nodeLabel', 'unknown')}`", _block("", code, lang),
                  _code_note(left_out, source.count("\n") + 1)]
    parts.append(about)
    if named:
        # Last, next to the question: small models miss a detail in long code
        parts += ["# Named in the question", *named]
    about_file = f"# What the file says about itself\n\n{intro}" if intro else ""
    if asks_for_flow:
        # The answer is in the call order, so that stays closest to the question
        parts.insert(parts.index(about), about_file)
        parts.append(f"---\n\n{REMIND_DETAIL}" if detailed else "")
    else:
        parts.append(about_file)
        more = detailed or _ASKS_FOR_MORE.search(question)
        if _ASKS_TO_EXPLAIN.search(question):
            reminder = EXPLAIN_IN_DETAIL if more else REMIND_EXPLAIN
            parts.append("---\n\n" + reminder.format(name=context.get("nodeLabel", "it")))
        elif detailed or not more:
            parts.append("---\n\n" + (REMIND_DETAIL if detailed else REMIND_ANSWER))
    system = {"role": "system", "content": "\n\n".join(p.strip("\n") for p in parts if p)}
    asked = [{"role": m["role"], "content": m["content"] + (WANTS_MORE if detailed else "")} for m in history[-1:]]
    return [system, *earlier, *asked], {"chain": chain if asks_for_flow else [], "left_out": left_out}
