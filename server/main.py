"""
Loom's local backend: a FastAPI server that only the Loom window can reach.

It scans a repository, parses every source file (see the `parsing` package),
links calls, finds cycles, and answers questions about the code with a local
Ollama model. The last scanned repository is kept in module globals, so there
is one open repository at a time.
"""
if __name__ == "__main__":
    # On Windows, the workers of a packaged Loom start as copies of this
    # program. They stop here, before loading the web server below.
    import multiprocessing
    multiprocessing.freeze_support()

import os, re, ast, json, shutil, requests, stat, time, sys, hashlib, logging, threading
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import git
from gitignore import kept_files
from parsing import process_file_wrapper, resolve_calls
from git import Repo
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from starlette.background import BackgroundTask
from pydantic import BaseModel
import tempfile
import uvicorn
from multiprocessing import Pool, cpu_count

# Scanned graphs are kept on disk, so an unchanged repository reopens instantly
CACHE_DIR = os.path.join(os.path.expanduser("~"), ".loom", "graph_cache")
CACHE_VERSION = 4  # raise this whenever nodes or links change shape

_cache_lock = threading.Lock()  # one cache file is written at a time

def _get_cache_path(repo_path: str) -> str:
    """The cache file of a repository, named after a hash of its path."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    repo_hash = hashlib.md5(repo_path.encode()).hexdigest()
    return os.path.join(CACHE_DIR, f"{repo_hash}.json")

def _compute_fingerprint(file_paths: list) -> str:
    """
    A cheap summary of a repository's state: number of files and newest
    modification time. A cached graph is only used while this is unchanged.
    """
    if not file_paths:
        return "empty"
    mtimes = [os.path.getmtime(fp) for fp, *_ in file_paths]
    return f"{len(file_paths)}:{max(mtimes):.6f}"

def _try_load_cache(repo_path: str, fingerprint: str) -> dict | None:
    """The cached graph, or None if it is missing, outdated or unreadable."""
    cache_path = _get_cache_path(repo_path)
    if not os.path.exists(cache_path):
        return None
    try:
        with open(cache_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if data.get("version") != CACHE_VERSION:
            return None
        if data.get("fingerprint") != fingerprint:
            return None
        return data
    except Exception:
        return None

def _save_cache(repo_path: str, fingerprint: str,
                nodes, links, cg, rcg, sm, smm):
    """
    Writes a scan to the cache: nodes, links, call graph (`cg`), reverse call
    graph (`rcg`), and cycles by node (`sm`) and by cycle (`smm`).
    """
    cache_path = _get_cache_path(repo_path)
    try:
        data = {
            "version": CACHE_VERSION,
            "repo_path": repo_path,
            "fingerprint": fingerprint,
            "nodes": nodes,
            "links": links,
            "call_graph": cg,
            "reverse_call_graph": rcg,
            "scc_map": sm,
            # JSON only has string keys; loading turns them back into numbers
            "scc_members": {str(k): v for k, v in smm.items()},
        }
        # dumps() is about three times as fast as dump(). The file appears under
        # its final name once complete, as Loom may be closed at any time.
        with _cache_lock:
            with open(cache_path + ".tmp", "w", encoding="utf-8") as f:
                f.write(json.dumps(data))
            os.replace(cache_path + ".tmp", cache_path)
        print(f"Loom: Cache saved → {cache_path}")
    except Exception as e:
        print(f"Loom: Cache save failed: {e}")

app = FastAPI()
# Also in client/src/api.js and client/src-tauri/src/lib.rs. Not 8000: many dev
# servers use that, and so do leftover backends of Loom 5.1.1 and older.
PORT = 17845
# Only the Loom window may call this server. Browsers attach an Origin header
# that web pages cannot forge, so any other website is turned away.
ALLOWED_ORIGINS = [
    "tauri://localhost",        # packaged app: Linux, macOS
    "http://tauri.localhost",   # packaged app: Windows
]
if not getattr(sys, "frozen", False):
    ALLOWED_ORIGINS.append("http://localhost:3000")  # `npm start` dev server


@app.middleware("http")
async def require_loom_origin(request: Request, call_next):
    """Refuses every request that does not come from the Loom window."""
    if request.headers.get("origin") not in ALLOWED_ORIGINS:
        return JSONResponse({"error": "Forbidden"}, status_code=403)
    return await call_next(request)


app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_methods=["*"], allow_headers=["*"])
logger = logging.getLogger(__name__)

OLLAMA_BASE = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").strip("/")
if not OLLAMA_BASE.startswith("http"):
    OLLAMA_BASE = f"http://{OLLAMA_BASE}"

OLLAMA_URL = f"{OLLAMA_BASE}/api/chat"
MODEL = "qwen2.5-coder:7b"  # also in client/src/OllamaInstaller.js, which installs it
# How many tokens a prompt and its answer may take together. The same in every
# request: Ollama loads the model again when this changes. A prompt that does not
# fit silently loses all but the end, down to half of this size.
NUM_CTX = 16384
# Ollama unloads an idle model after 5 minutes by default, and loading it again
# takes about 20 seconds
KEEP_ALIVE = "30m"

# Dependencies, build output and tool folders: never the user's own code
IGNORE_DIRS = {
    "node_modules", ".git", "git-portable", "__pycache__",
    "venv", ".venv", "env", ".env",
    "dist", "build", ".next", "target", "out",
    ".pytest_cache", ".mypy_cache", ".ruff_cache",
    ".turbo", ".cache", "coverage",
    ".gradle", "bin", "classes",
    "vendor", ".vs", "Debug", "Release", "x64", "x86", "ARM",
    ".idea", ".vscode", "gen",
    "__pypackages__", ".eggs",
}

IGNORE_FILES = {
    "jquery.js", "jquery.min.js", "jquery.min.map",
    "bootstrap.js", "bootstrap.min.js", "bootstrap.min.map"
}


def _is_venv_dir(dir_path: str) -> bool:
    """
    True for a Python virtual environment, whatever its name: all of them
    contain a pyvenv.cfg.
    """
    return os.path.isfile(os.path.join(dir_path, "pyvenv.cfg"))


def _load_gitignore_dirs(repo_path: str) -> set:
    """
    Folder names to skip, from the .gitignore in `repo_path`. Only used when Git
    itself cannot be asked, so only plain names such as `/dist` or `loom-venv/`
    count.
    """
    gitignore_path = os.path.join(repo_path, ".gitignore")
    extra = set()
    if not os.path.isfile(gitignore_path):
        return extra
    try:
        with open(gitignore_path, "r", encoding="utf-8", errors="ignore") as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line or line.startswith("#") or line.startswith("!"):
                    continue
                line = line.lstrip("/")
                name = line.rstrip("/")
                if name and "/" not in name and "*" not in name and "?" not in name:
                    extra.add(name)
    except Exception:
        pass
    return extra


# Files Loom parses. Compared in lower case, so R's usual `.R` matches too.
VALID_EXTS = frozenset({
    ".py", ".js", ".jsx", ".ts", ".tsx", ".ipynb",
    ".c", ".cpp", ".h", ".hpp",
    ".java", ".cs", ".go", ".rs",
    ".rb",
    ".php",
    ".swift",
    ".kt", ".kts",
    ".dart",
    ".ex", ".exs",
    ".lua",
    ".zig",
    ".scala",
    ".sh", ".bash",
    ".r",
    ".pl", ".pm",
})


def _collect_files(repo_path: str, include_ignored: bool = False) -> tuple:
    """
    Every source file to analyse, as arguments for process_file_wrapper(), and
    the files and folders left out because Git ignores them.

    Always skips hidden folders, IGNORE_DIRS and Python virtual environments.
    """
    kept = None if include_ignored else kept_files(repo_path)
    ignored_names = set() if include_ignored or kept is not None else _load_gitignore_dirs(repo_path)
    kept_dirs = set()
    for path in kept or ():
        folder = os.path.dirname(path)
        while folder not in kept_dirs and len(folder) >= len(repo_path):
            kept_dirs.add(folder)
            folder = os.path.dirname(folder)

    file_paths = []
    skipped = []
    for root, dirs, files in os.walk(os.path.normpath(repo_path)):
        entered = []
        for d in dirs:
            path = os.path.join(root, d)
            if d in IGNORE_DIRS or d.startswith(".") or d.endswith(".egg-info") or _is_venv_dir(path):
                continue
            if d in ignored_names or (kept is not None and path not in kept_dirs and os.listdir(path)):
                skipped.append(os.path.relpath(path, repo_path).replace("\\", "/") + "/")
                continue
            entered.append(d)
        dirs[:] = entered  # changed in place, which stops os.walk from entering the others
        for file in files:
            path = os.path.join(root, file)
            if file in IGNORE_FILES or os.path.splitext(file)[1].lower() not in VALID_EXTS:
                continue
            if kept is not None and path not in kept:
                skipped.append(os.path.relpath(path, repo_path).replace("\\", "/"))
                continue
            file_paths.append((path, repo_path, include_ignored))
    return file_paths, skipped


def _allowed_roots() -> list:
    """
    Directories that may contain a repository to analyse. Extra ones can be
    added with LOOM_ALLOWED_ROOTS (separated by os.pathsep).
    """
    roots = [os.path.expanduser("~"), tempfile.gettempdir()]
    if os.name == "nt":
        roots += [f"{d}:\\" for d in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if os.path.exists(f"{d}:\\")]
    else:
        roots += ["/mnt", "/media", "/run/media", "/srv", "/opt"]
    roots += os.environ.get("LOOM_ALLOWED_ROOTS", "").split(os.pathsep)
    return [os.path.realpath(r) for r in roots if r]


def _resolve_repo_path(path: str) -> str | None:
    """
    Normalises a client-supplied repository path. Returns None unless it
    resolves (symlinks included) to a location inside an allowed root.
    """
    full_path = os.path.realpath(path.replace("\\", "/"))
    for root in _allowed_roots():
        if full_path.startswith(os.path.join(root, "")):
            return full_path
    return None


_PATH_NOT_ALLOWED = (
    "Folder is outside the allowed locations. "
    "Add it to the LOOM_ALLOWED_ROOTS environment variable."
)


class ConfigUpdate(BaseModel):
    ollamaHost: str
    customGitPath: str

@app.post("/update-config")
async def update_config(conf: ConfigUpdate) -> dict:
    """Applies the Ollama host and Git path from the settings, until Loom closes."""
    global OLLAMA_BASE, OLLAMA_URL
    OLLAMA_BASE = conf.ollamaHost.strip("/")
    OLLAMA_URL = f"{OLLAMA_BASE}/api/chat"
    
    if conf.customGitPath:
        os.environ["GIT_PYTHON_GIT_EXECUTABLE"] = conf.customGitPath
        git.refresh()
    return {"status": "Config updated in backend."}


def setup_git_env() -> None:
    """
    Points GitPython at the Git that ships with Loom on Windows. Everywhere
    else, or if that copy is missing, the system's own Git is used.
    """
    if sys.platform == "win32":
        base_path = os.path.dirname(sys.executable)
        portable_git = os.path.join(base_path, "resources", "git-portable", "bin", "git.exe")
        if os.path.exists(portable_git):
            os.environ["GIT_PYTHON_GIT_EXECUTABLE"] = portable_git
            print(f"Loom: Using bundled Git at {portable_git}")
        else:
            print("Loom: Bundled Git not found, falling back to system PATH.")
    git.refresh()

setup_git_env()

# Where GitHub repositories are cloned. Emptied at startup, in case the last
# session ended before it could clean up.
TEMP_REPO_DIR = os.path.join(tempfile.gettempdir(), "loom_analysis_cache")
try:
    if os.path.isdir(TEMP_REPO_DIR):
        shutil.rmtree(TEMP_REPO_DIR, ignore_errors=True)
except Exception:
    pass

# The open repository. Replaced by every scan, emptied by /close-workspace.
call_graph = {}           # node ID -> IDs it calls
reverse_call_graph = {}   # node ID -> IDs that call it
all_nodes = []
scc_map = {}              # node ID -> cycle ID
scc_members = {}          # cycle ID -> node IDs, for cycles of two or more
current_repo_path = ""
all_links = []            # containment links, and calls with type "call"
_nodes_by_id: dict = {}   # all_nodes by ID, see _rebuild_nodes_by_id()


def _is_ollama_alive() -> bool:
    """True if an Ollama server answers at the configured address."""
    try:
        r = requests.get(f"{OLLAMA_BASE}/api/tags", timeout=2)
        return r.status_code == 200
    except Exception:
        return False


def _use_model(load: bool, timeout: float = 120) -> None:
    """
    Loads the model, so the first question does not wait for it, or unloads it
    to free the graphics memory. Does nothing if Ollama is not running.
    """
    try:
        requests.post(f"{OLLAMA_BASE}/api/generate", timeout=(2, timeout), json={
            "model": MODEL,
            "keep_alive": KEEP_ALIVE if load else 0,
            "options": {"num_ctx": NUM_CTX},
        })
    except requests.RequestException:
        pass


# Loading and unloading in the background, one at a time and in order
_model_queue = ThreadPoolExecutor(max_workers=1)


# Fields of a node that the window never reads
_BACKEND_FIELDS = frozenset({"code", "refs", "path", "qualname", "line", "end_line"})
# Large repositories have hundreds of thousands of calls, more than the window
# can hold. Call graphs and the AI use the full set kept here.
MAX_FRONTEND_LINKS = 50_000
MAX_SKIPPED_SHOWN = 30


def _graph_response(nodes: list, links: list, skipped: list) -> JSONResponse:
    """
    A graph for the window: nodes without their source and other fields it does
    not use, only the call links, since nodes already name their parent, and
    what was left out of the scan.

    Returned as a finished response, since FastAPI would otherwise check every
    value of what is plain data already.
    """
    calls = [l for l in links if l.get("type") == "call"]
    if len(calls) > MAX_FRONTEND_LINKS:
        print(f"Loom: Capping call links {len(calls)} -> {MAX_FRONTEND_LINKS} for frontend")
        calls = calls[:MAX_FRONTEND_LINKS]
    lean = [{k: v for k, v in n.items() if k not in _BACKEND_FIELDS} for n in nodes]
    return JSONResponse({"nodes": lean, "links": calls,
                         "skipped": {"count": len(skipped), "paths": skipped[:MAX_SKIPPED_SHOWN]}})


def _link_calls(nodes: list) -> list:
    """Resolves call links, then drops the reference lists they came from."""
    links = resolve_calls(nodes)
    for node in nodes:
        node.pop("refs", None)
    return links


def _rebuild_nodes_by_id() -> None:
    """Updates the ID lookup. Call this whenever all_nodes is replaced."""
    global _nodes_by_id
    _nodes_by_id = {n['id']: n for n in all_nodes}


def _build_adjacency_lists(links: list) -> tuple:
    """
    Turns call links into two lookups without duplicates: what each node calls,
    and what calls it. Both keep the order of the links, so the same repository
    gives the same prompts, and saved explanations are found again.
    """
    fwd: dict = defaultdict(dict)  # as ordered sets
    rev: dict = defaultdict(dict)
    for lnk in links:
        if lnk.get('type') == 'call':
            src, tgt = lnk['source'], lnk['target']
            fwd[src][tgt] = None
            rev[tgt][src] = None
    return (
        {k: list(v) for k, v in fwd.items()},
        {k: list(v) for k, v in rev.items()},
    )

class DetailRequest(BaseModel):
    """What the side panel sends to have a node explained."""
    node_id: str
    label: str
    node_type: str
    file_path: str
    detailed: bool = False  # the full explanation instead of a short one
    regenerate: bool = False  # ask again, although there is a saved one

class ReverseCallFlowRequest(BaseModel):
    function_id: str
    maxDepth: int = 2
    maxNodes: int = 25 

class ForwardCallFlowRequest(BaseModel):
    function_id: str
    maxDepth: int = 2
    maxNodes: int = 25 

def force_rmtree(path: str) -> None:
    """
    Deletes a folder, including read-only files. Git marks its object files
    read-only, which stops a plain rmtree on Windows.
    """
    def _handle_error(func, path, exc_info):
        os.chmod(path, stat.S_IWRITE)
        func(path)
    if os.path.exists(path):
        try:
            shutil.rmtree(path, onexc=_handle_error)
        except TypeError:
            shutil.rmtree(path, onerror=_handle_error)  # Python 3.11 and older

# Below this many bytes of source, parsing takes no longer than starting workers
MIN_BYTES_FOR_WORKERS = 500_000


def _parse_files(file_paths: list) -> list:
    """Parses every file, spread over the processor's threads for all but small repositories."""
    sizes = [os.path.getsize(path) for path, *_ in file_paths]
    if sum(sizes) < MIN_BYTES_FOR_WORKERS:
        return [process_file_wrapper(args) for args in file_paths]

    # Largest first and one at a time, so huge files are not left waiting behind
    # each other. The results go back into the original order.
    by_size = sorted(range(len(file_paths)), key=sizes.__getitem__, reverse=True)
    results = [None] * len(file_paths)
    with Pool(processes=min(cpu_count(), len(file_paths))) as pool:
        parsed = pool.imap(process_file_wrapper, [file_paths[i] for i in by_size])
        for i, result in zip(by_size, parsed):
            results[i] = result
    return results


@app.get("/map-repo")
async def map_repo(path: str, include_ignored: bool = False):
    """
    Scans a local repository and returns its nodes and links.

    Files are parsed in parallel, then calls are linked and cycles found. The
    result is cached, and an unchanged repository is served from that cache.
    `include_ignored` adds files that Git ignores, and symbols of minified code.
    """
    global call_graph, reverse_call_graph, all_nodes, current_repo_path, all_links, scc_map, scc_members
    safe_path = _resolve_repo_path(path)
    if safe_path is None:
        return {"error": _PATH_NOT_ALLOWED}
    if not os.path.isdir(safe_path):
        return {"error": f"Folder not found: {path}"}
    call_graph = {}
    reverse_call_graph = {}
    local_all_nodes = []
    all_links = []
    clean_path = safe_path.replace("\\", "/")
    current_repo_path = clean_path
    local_all_nodes.append({"id": "repo-root", "label": "ROOT", "type": "root"})
    file_paths, skipped = _collect_files(clean_path, include_ignored)
    cache_name = clean_path + ("|all" if include_ignored else "")
    
    fingerprint = _compute_fingerprint(file_paths)
    cached = _try_load_cache(cache_name, fingerprint)
    if cached:
        print(f"Loom: Cache HIT for {clean_path} ({len(file_paths)} files)")
        all_nodes = cached["nodes"]
        all_links = cached["links"]
        # Replaced, not changed: the old ones may still be on their way to disk
        call_graph = cached["call_graph"]
        reverse_call_graph = cached["reverse_call_graph"]
        scc_map = cached["scc_map"]
        scc_members = {int(k): v for k, v in cached["scc_members"].items()}
        _rebuild_nodes_by_id()
        _model_queue.submit(_use_model, True)
        return _graph_response(all_nodes, all_links, skipped)

    print(f"Loom: Cache MISS — full scan of {len(file_paths)} files")

    if file_paths:
        results = _parse_files(file_paths)

        for n, l in results:
            local_all_nodes.extend(n)
            all_links.extend(l)
            if n:
                all_links.append({"source": "repo-root", "target": n[0]["id"]})

    all_links.extend(_link_calls(local_all_nodes))

    call_graph, reverse_call_graph = _build_adjacency_lists(all_links)

    all_nodes = local_all_nodes
    scc_map, scc_members = detect_sccs(call_graph)
    _rebuild_nodes_by_id()

    _model_queue.submit(_use_model, True)
    response = _graph_response(local_all_nodes, all_links, skipped)
    # The window does not have to wait for the cache
    response.background = BackgroundTask(
        _save_cache, cache_name, fingerprint, local_all_nodes, all_links,
        call_graph, reverse_call_graph, scc_map, scc_members)
    return response


def detect_sccs(cg: dict) -> tuple:
    """
    Finds groups of functions that call each other in a circle (strongly
    connected components), with Tarjan's algorithm. Returns (scc_map,
    scc_members), as described at the globals of the same names.

    Written without recursion: long call chains in large repositories would
    exceed Python's recursion limit.
    """
    new_scc_map: dict = {}
    new_scc_members: dict = {}

    index_counter = [0]
    scc_id_counter = [0]
    stack = []
    on_stack = set()
    index = {}
    lowlink = {}

    for start in cg:
        if start in index:
            continue

        index[start] = lowlink[start] = index_counter[0]
        index_counter[0] += 1
        stack.append(start)
        on_stack.add(start)

        # Stands in for the call stack. Each entry keeps its own iterator, so a
        # node resumes at its next neighbour once a deeper one is finished.
        dfs_stack = [(start, iter(cg.get(start, [])))]

        while dfs_stack:
            node, it = dfs_stack[-1]
            try:
                neighbor = next(it)
                if neighbor not in index:
                    index[neighbor] = lowlink[neighbor] = index_counter[0]
                    index_counter[0] += 1
                    stack.append(neighbor)
                    on_stack.add(neighbor)
                    dfs_stack.append((neighbor, iter(cg.get(neighbor, []))))
                elif neighbor in on_stack:
                    lowlink[node] = min(lowlink[node], index[neighbor])
            except StopIteration:
                # `node` is finished
                dfs_stack.pop()
                if dfs_stack:
                    parent = dfs_stack[-1][0]
                    lowlink[parent] = min(lowlink[parent], lowlink[node])

                # Nothing above `node` is reachable from it: a component ends here
                if lowlink[node] == index[node]:
                    scc_nodes = []
                    while True:
                        w = stack.pop()
                        on_stack.discard(w)
                        scc_nodes.append(w)
                        new_scc_map[w] = scc_id_counter[0]
                        if w == node:
                            break
                    if len(scc_nodes) > 1:
                        new_scc_members[scc_id_counter[0]] = scc_nodes
                    scc_id_counter[0] += 1

    return new_scc_map, new_scc_members


def build_reverse_call_flow(function_id: str, max_depth: int, max_nodes: int):
    """
    Who calls this function, and who calls them, up to `max_depth` steps away.

    Once one function of a cycle is reached, the whole cycle is included, even
    beyond `max_depth`: part of a cycle would look like ordinary calls. Returns
    nodes, edges and metadata, or an error if the function is unknown.
    """
    nodes_by_id = _nodes_by_id
    if function_id not in nodes_by_id:
        return {"error": "Function not found in call graph"}

    function_parts = function_id.split(':')
    source_file_path = function_parts[1] if len(function_parts) >= 2 else ''

    visited = set()
    result_nodes = []
    result_edges = []
    seen_edges = set()
    queue = deque([(function_id, 0)])
    visited.add(function_id)

    while queue and len(result_nodes) < max_nodes:
        current_id, depth = queue.popleft()
        
        if current_id in nodes_by_id:
            node = nodes_by_id[current_id]
            node_parts = current_id.split(':')
            node_file_path = node_parts[1] if len(node_parts) >= 2 else ''
            
            is_in_cycle = current_id in scc_map and scc_map[current_id] in scc_members
            
            scc_info = None
            if is_in_cycle:
                scc_id = scc_map[current_id]
                members = scc_members.get(scc_id, [])
                scc_info = {
                    "memberCount": len(members),
                    "members": [nodes_by_id[m]['label'] for m in members if m in nodes_by_id],
                    "memberIds": members,
                    "isRepresentative": members[0] == current_id if members else False
                }
            
            result_nodes.append({
                "id": node['id'],
                "name": node['label'],
                "type": node.get('type', 'function'),
                "fileId": node_file_path,
                "code": node.get('code', ''),
                "depth": depth,
                "isEntryPoint": len(reverse_call_graph.get(current_id, [])) == 0,
                "inCycle": is_in_cycle,
                "sccId": scc_map.get(current_id),
                "sccInfo": scc_info
            })
        
        callers = reverse_call_graph.get(current_id, [])
        
        for caller_id in callers:

            edge_key = (caller_id, current_id)
            if edge_key not in seen_edges:
                seen_edges.add(edge_key)
                
                is_cycle_edge = (caller_id in scc_map and 
                               current_id in scc_map and 
                               scc_map[caller_id] == scc_map[current_id] and
                               scc_map[caller_id] in scc_members)
                
                result_edges.append({
                    "caller": caller_id,
                    "callee": current_id,
                    "isCycleEdge": is_cycle_edge
                })
            
            if caller_id not in visited:
                caller_in_scc = caller_id in scc_map and scc_map[caller_id] in scc_members

                if caller_in_scc:

                    scc_id = scc_map[caller_id]
                    for member_id in scc_members[scc_id]:
                        if member_id not in visited:
                            visited.add(member_id)
                            queue.append((member_id, depth + 1))
                elif depth < max_depth:
                    visited.add(caller_id)
                    queue.append((caller_id, depth + 1))
    
    return {
        "nodes": result_nodes,
        "edges": result_edges,
        "metadata": {
            "sourceFileId": source_file_path,
            "sourceFunctionId": function_id,
            "nodeCount": len(result_nodes),
            "edgeCount": len(result_edges),
            "depthUsed": max(n['depth'] for n in result_nodes) if result_nodes else 0,
            "truncated": len(result_nodes) >= max_nodes or len(queue) > 0,
            "hasCycles": any(e.get('isCycleEdge') for e in result_edges)
        }
    }

def build_forward_call_flow(function_id: str, max_depth: int, max_nodes: int):
    """
    What this function calls, and what those call, up to `max_depth` steps away.

    Cycles are included whole, as in build_reverse_call_flow(). To stay
    readable, the graph stops at functions that call more than 10 others
    (marked `truncatedCalls`) and does not leave cycles of more than 5.
    """
    nodes_by_id = _nodes_by_id
    if function_id not in nodes_by_id:
        return {"error": "Function not found in call graph"}

    function_parts = function_id.split(':')
    source_file_path = function_parts[1] if len(function_parts) >= 2 else ''

    visited = set()
    result_nodes = []
    result_edges = []
    seen_edges = set()
    queue = deque([(function_id, 0)])
    visited.add(function_id)

    while queue and len(result_nodes) < max_nodes:
        current_id, depth = queue.popleft()
        
        if current_id in nodes_by_id:
            node = nodes_by_id[current_id]
            node_parts = current_id.split(':')
            node_file_path = node_parts[1] if len(node_parts) >= 2 else ''
            
            is_in_cycle = current_id in scc_map and scc_map[current_id] in scc_members
            scc_info = None
            if is_in_cycle:
                scc_id = scc_map[current_id]
                members = scc_members.get(scc_id, [])
                scc_info = {
                    "memberCount": len(members),
                    "members": [nodes_by_id[m]['label'] for m in members if m in nodes_by_id],
                    "memberIds": members,
                    "isRepresentative": members[0] == current_id
                }
            
            all_callees = call_graph.get(current_id, [])
            total_callees = len(all_callees)
            truncated_calls = False
            
            if depth > 0 and total_callees > 10:
                truncated_calls = True
            
            result_nodes.append({
                "id": node['id'],
                "name": node['label'],
                "type": node.get('type', 'function'),
                "fileId": node_file_path,
                "code": node.get('code', ''),
                "depth": depth,
                "isEntryPoint": False,  # only meaningful when looking at callers
                "inCycle": is_in_cycle,
                "sccId": scc_map.get(current_id),
                "sccInfo": scc_info,
                "totalCallees": total_callees,
                "truncatedCalls": truncated_calls
            })
            
            if truncated_calls:
                continue

        callees = call_graph.get(current_id, [])
        
        stop_transversal = False
        if is_in_cycle and scc_info and scc_info['memberCount'] > 5:

            stop_transversal = True

        for callee_id in callees:
            edge_key = (current_id, callee_id)
            if edge_key not in seen_edges:
                seen_edges.add(edge_key)
                
                is_cycle_edge = (current_id in scc_map and 
                               callee_id in scc_map and 
                               scc_map[current_id] == scc_map[callee_id] and
                               scc_map[current_id] in scc_members)
                
                result_edges.append({
                    "caller": current_id,
                    "callee": callee_id,
                    "isCycleEdge": is_cycle_edge
                })
            

            if callee_id not in visited:
                callee_in_scc = callee_id in scc_map and scc_map[callee_id] in scc_members
                
                is_internal_scc_edge = callee_in_scc and is_in_cycle and scc_map[callee_id] == scc_map[current_id]
                
                if stop_transversal and not is_internal_scc_edge:
                    continue

                if callee_in_scc:

                    scc_id = scc_map[callee_id]
                    for member_id in scc_members[scc_id]:
                        if member_id not in visited:
                            visited.add(member_id)
                            queue.append((member_id, depth + 1))
                elif depth < max_depth:
                     visited.add(callee_id)
                     queue.append((callee_id, depth + 1))

    return {
        "nodes": result_nodes,
        "edges": result_edges,
        "metadata": {
            "sourceFileId": source_file_path,
            "sourceFunctionId": function_id,
            "nodeCount": len(result_nodes),
            "edgeCount": len(result_edges),
            "depthUsed": max(n['depth'] for n in result_nodes) if result_nodes else 0,
            "truncated": len(result_nodes) >= max_nodes or len(queue) > 0,
            "hasCycles": any(e.get('isCycleEdge') for e in result_edges)
        }
    }


@app.get("/map-github")
async def map_github(repo_url: str, include_ignored: bool = False):
    """
    Clones a GitHub repository, latest commit only, and scans it like any
    local folder. The clone lasts until the workspace is closed.
    """
    if "https://" in repo_url:
        repo_url = "https://" + repo_url.split("https://")[-1].strip()
    
    force_rmtree(TEMP_REPO_DIR)
    try:
        Repo.clone_from(repo_url, TEMP_REPO_DIR, depth=1)
        time.sleep(0.5)
        return await map_repo(TEMP_REPO_DIR, include_ignored)
    except Exception as e: 
        logger.exception("CodeQL(CodeQL): map_github failed")
        return {"error": "Failed to clone and analyze repository."}

@app.post("/reverse-call-flow")
async def reverse_call_flow(req: ReverseCallFlowRequest):
    """
    The call graph towards a function. See build_reverse_call_flow().
    """
    try:
        result = build_reverse_call_flow(
            function_id=req.function_id,
            max_depth=req.maxDepth,
            max_nodes=req.maxNodes
        )
        return result
    except Exception as e:
        logger.exception("CodeQL(CodeQL): reverse_call_flow failed")
        return {"error": "Unable to build reverse call flow."}

@app.post("/forward-call-flow")
async def forward_call_flow(req: ForwardCallFlowRequest):
    """
    The call graph from a function. See build_forward_call_flow().
    """
    try:
        result = build_forward_call_flow(
            function_id=req.function_id,
            max_depth=req.maxDepth,
            max_nodes=req.maxNodes
        )
        return result
    except Exception as e:
        logger.exception("CodeQL(CodeQL): forward_call_flow failed")
        return {"error": "Unable to build forward call flow."}


def find_documentation_files(file_path: str, repo_root: str) -> str:
    """
    README and similar files from the source file's folder up to the root of the
    repository, nearest first. Cut off at 4000 characters, so the documentation
    does not crowd the code out of the prompt.
    """
    _DOC_NAMES = (
        "README.md", "readme.md", "README.rst", "readme.rst", "README",
        "ARCHITECTURE.md", "architecture.md",
        "documentation.md", "Documentation.md",
        "CONTRIBUTING.md", "contributing.md",
        "NOTES.md", "notes.md",
    )
    MAX_DOC_CHARS = 4000
    doc_content: list = []
    total_chars = 0
    current_dir = os.path.dirname(file_path)
    repo_root_normalized = os.path.normpath(repo_root)

    while current_dir and os.path.normpath(current_dir).startswith(repo_root_normalized):
        for doc_name in _DOC_NAMES:
            if total_chars >= MAX_DOC_CHARS:
                break
            doc_path = os.path.join(current_dir, doc_name)
            if os.path.exists(doc_path):
                try:
                    with open(doc_path, "r", encoding="utf-8", errors="ignore") as f:
                        content = f.read().strip()
                    if content:
                        remaining = MAX_DOC_CHARS - total_chars
                        if len(content) > remaining:
                            content = content[:remaining] + "\n...(truncated)"
                        rel_doc_path = os.path.relpath(doc_path, repo_root)
                        doc_content.append(f"[{rel_doc_path}]:\n{content}")
                        total_chars += len(content)
                except Exception:
                    pass

        parent = os.path.dirname(current_dir)
        if parent == current_dir:  # the top of the file system
            break
        current_dir = parent

    return "\n\n---\n\n".join(doc_content)


def extract_docstring_context(code_block: str, node_name: str, node_type: str, file_ext: str) -> str:
    """
    The documentation inside a piece of code: docstrings and comments, by the
    conventions of its language. Empty if there is none.
    """
    extracted = []
    
    if file_ext in [".py", ".ipynb"]:
        try:
            tree = ast.parse(code_block)
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    docstring = ast.get_docstring(node)
                    if docstring:
                        extracted.append(f"Docstring:\n{docstring}")
                    break
        except:
            pass
        
        lines = code_block.split('\n')
        leading_comments = []
        in_def = False
        for line in lines:
            stripped = line.strip()
            if stripped.startswith('def ') or stripped.startswith('async def ') or stripped.startswith('class '):
                in_def = True
                continue
            if in_def and stripped.startswith('#'):
                leading_comments.append(stripped[1:].strip())
            elif in_def and stripped and not stripped.startswith('#'):
                break
        if leading_comments:
            extracted.append(f"Comments:\n" + "\n".join(leading_comments))
    
    elif file_ext in [".js", ".jsx", ".ts", ".tsx"]:
        jsdoc_match = re.search(r'/\*\*[\s\S]*?\*/', code_block)
        if jsdoc_match:
            jsdoc = jsdoc_match.group(0)
            jsdoc_clean = re.sub(r'^\s*\*\s?', '', jsdoc, flags=re.MULTILINE)
            jsdoc_clean = jsdoc_clean.replace('/**', '').replace('*/', '').strip()
            if jsdoc_clean:
                extracted.append(f"JSDoc:\n{jsdoc_clean}")
        
        comment_lines = []
        for line in code_block.split('\n'):
            stripped = line.strip()
            if stripped.startswith('//'):
                comment_lines.append(stripped[2:].strip())
            elif stripped.startswith('function') or stripped.startswith('const') or stripped.startswith('class'):
                break
        if comment_lines:
            extracted.append(f"Comments:\n" + "\n".join(comment_lines))
    
    elif file_ext in [".c", ".cpp", ".h", ".hpp", ".java", ".cs", ".go", ".rs"]:
        block_match = re.search(r'/\*[\s\S]*?\*/', code_block)
        if block_match:
            block = block_match.group(0).replace('/*', '').replace('*/', '')
            block = re.sub(r'^\s*\*\s?', '', block, flags=re.MULTILINE).strip()
            if block:
                extracted.append(f"Block Comment:\n{block}")
        
        if file_ext == ".rs":
            rust_docs = []
            for line in code_block.split('\n'):
                stripped = line.strip()
                if stripped.startswith('///'):
                    rust_docs.append(stripped[3:].strip())
                elif stripped.startswith('fn ') or stripped.startswith('pub '):
                    break
            if rust_docs:
                extracted.append(f"Doc Comments:\n" + "\n".join(rust_docs))
    
    return "\n\n".join(extracted)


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
    "## How it works\nThe idea behind it and the decisions that matter, not every line.\n"
    "## Edge cases\nInputs with a surprising or wrong result, and what happens for them.\n"
    "## How it fits in\nWho uses it and what they rely on.\n"
    "Say each thing once. No introduction, no summary at the end, no general advice."
)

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


def _explanation_path(payload: dict) -> str:
    """
    Where the answer to a request is saved. Named after everything that can
    change it, so an edited function, caller or prompt gives a new one.
    """
    question = json.dumps([payload["model"], payload["messages"], payload["options"]])
    name = hashlib.sha256(question.encode()).hexdigest()
    return os.path.join(CACHE_DIR, "explanations", f"{name}.md")


def _save_explanation(path: str, text: str) -> None:
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(path + ".tmp", path)
    except OSError:
        logger.exception("Loom: could not save an explanation")


# How long a node must stay selected before the model starts on it, in seconds
SETTLE_TIME = 0.25
_latest_explanation = None  # the request that counts; older ones stop

def build_contextual_prompt(node_id, node_label, node_type, node_code):
    """
    Code around a node, to help the AI explain it: up to 5 callers with their
    source, and up to 5 callees with only their signature and first comments.
    Returns (callers, callees).
    """
    nodes_by_id = _nodes_by_id
    
    MAX_CALLERS = 5
    MAX_CALLEES = 5
    MAX_CALLER_LINES = 50
    
    callers = reverse_call_graph.get(node_id, [])
    caller_snippets = []
    for caller_id in callers[:MAX_CALLERS]:
        caller_node = nodes_by_id.get(caller_id)
        if caller_node and caller_node.get('code'):
            code = caller_node['code']
            lines = code.split('\n')
            if len(lines) > MAX_CALLER_LINES:
                code = '\n'.join(lines[:MAX_CALLER_LINES]) + '\n... (truncated)'
            caller_snippets.append({
                'label': caller_node.get('label', caller_id),
                'code': code
            })
    
    callees = call_graph.get(node_id, [])
    callee_signatures = []
    for callee_id in callees[:MAX_CALLEES]:
        callee_node = nodes_by_id.get(callee_id)
        if callee_node and callee_node.get('code'):
            code = callee_node['code']
            lines = code.split('\n')
            sig_lines = [lines[0]]
            if len(lines) > 1:
                for i in range(1, min(len(lines), 8)):
                    line = lines[i].strip()
                    if '"""' in line or "'''" in line or line.startswith('#') or line.startswith('//') or line.startswith('*'):
                        sig_lines.append(lines[i])
                        if i > 1 and ('"""' in line or "'''" in line):
                            break
                    else:
                        break
            callee_signatures.append({
                'label': callee_node.get('label', callee_id),
                'signature': '\n'.join(sig_lines)
            })
    
    return caller_snippets, callee_signatures

class ChatRequest(BaseModel):
    """The conversation so far, and what is selected (buildChatContext in App.js)."""
    messages: list[dict]
    context: dict

class NodeSourceRequest(BaseModel):
    node_id: str
    file_path: str

@app.post("/node-source")
async def node_source(req: NodeSourceRequest):
    """The source of a node, or of the whole file for a file node."""
    node = _nodes_by_id.get(req.node_id)
    if not node:
        return {"error": "Node not found", "code": ""}
    if "code" not in node:
        return {"error": "Source unavailable for this node.", "code": ""}
    return {"code": node.get("code", "")}

@app.post("/get-details")
async def get_details(req: DetailRequest):
    """
    Explains a node with the AI model, in a few sentences or in detail. Streams
    server-sent events: `content` with the next piece of text, then `done`, or
    `error`. Finished explanations are saved, and need no Ollama the next time.

    Only the latest request is worked on: whoever clicks through the graph
    does not wait for the nodes passed on the way.
    """
    global _latest_explanation
    this_request = _latest_explanation = object()

    def generate():
        try:
            actual_path = req.file_path
            if not os.path.exists(actual_path):  # a repository cloned from GitHub
                 rel_path = req.node_id.split(':')[1]
                 actual_path = os.path.join(TEMP_REPO_DIR, rel_path)

            repo_root = current_repo_path if current_repo_path else os.path.dirname(actual_path)

            doc_context = ""
            documentation_md = find_documentation_files(actual_path, repo_root)
            if documentation_md:
                doc_context += f"\n\nPROJECT DOCUMENTATION:\n---\n{documentation_md}\n---"

            node_code = _nodes_by_id.get(req.node_id, {}).get("code", "")

            if node_code:
                file_ext = os.path.splitext(actual_path)[1].lower()
                docstring_context = extract_docstring_context(
                    node_code, req.label.replace("()", ""), req.node_type, file_ext
                )
                if docstring_context:
                    doc_context += f"\n\nEXISTING DOCUMENTATION FOR '{req.label}':\n---\n{docstring_context}\n---"

            focus_code = node_code if node_code else ""
            caller_snippets, callee_signatures = build_contextual_prompt(req.node_id, req.label, req.node_type, focus_code)

            # The parts that stay the same for the next symbol come first, so
            # Ollama can reuse them, and the code to explain comes last, or the
            # model explains its callers instead
            prompt_parts = [f"PROJECT DOCUMENTATION:{doc_context}" if doc_context else ""]
            if caller_snippets:
                prompt_parts.append(f"CODE THAT USES `{req.label}`:")
                prompt_parts += [f"{c['label']}:\n```\n{c['code']}\n```" for c in caller_snippets]
            if callee_signatures:
                prompt_parts.append(f"WHAT `{req.label}` CALLS:")
                prompt_parts += [f"{c['label']}:\n```\n{c['signature']}\n```" for c in callee_signatures]
            if focus_code:
                prompt_parts.append(f"THE {req.node_type.upper()} TO EXPLAIN, `{req.label}`:\n```\n{focus_code}\n```")
            prompt_parts.append((EXPLAIN_IN_DETAIL if req.detailed else EXPLAIN_BRIEFLY).format(name=req.label))
            prompt = "\n\n".join(p for p in prompt_parts if p)

            payload = {
                "model": MODEL,
                "keep_alive": KEEP_ALIVE,
                "messages": [
                    {"role": "system", "content": EXPLAIN_RULES},
                    {"role": "user", "content": prompt}
                ],
                "stream": True,
                "options": {
                    "temperature": 0.2,
                    "top_p": 0.5,
                    "num_ctx": NUM_CTX,
                    "num_predict": MAX_ANSWER if req.detailed else MAX_BRIEF
                }
            }

            saved = _explanation_path(payload)
            if os.path.isfile(saved) and not req.regenerate:
                with open(saved, encoding="utf-8") as f:
                    yield f"data: {json.dumps({'content': f.read()})}\n\n"
                yield f"data: {json.dumps({'done': True})}\n\n"
                return

            time.sleep(SETTLE_TIME)
            if _latest_explanation is not this_request:
                return
            if not _is_ollama_alive():
                yield f"data: {json.dumps({'error': 'Ollama is not running.'})}\n\n"
                return

            text = ""
            with requests.post(OLLAMA_URL, json=payload, stream=True, timeout=300) as r:
                for line in r.iter_lines():
                    if _latest_explanation is not this_request:
                        return
                    if line:
                        chunk = json.loads(line)
                        if chunk.get("error"):
                            yield f"data: {json.dumps({'error': chunk['error']})}\n\n"
                            return
                        token = chunk.get("message", {}).get("content", "")
                        if token:
                            text += token
                            yield f"data: {json.dumps({'content': token})}\n\n"
                        if chunk.get("done"):
                            # "length" would mean that it was cut off
                            if text and chunk.get("done_reason", "stop") == "stop":
                                _save_explanation(saved, text)
                            break
            yield f"data: {json.dumps({'done': True})}\n\n"
        except Exception as e:
            logger.exception("CodeQL(CodeQL): get_details stream failed")
            yield f"data: {json.dumps({'error': 'Unable to generate details right now.'})}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

@app.post("/chat")
async def chat(req: ChatRequest):
    """
    Answers a chat message about the selected node, streaming the same events as
    /get-details. The prompt holds the node's source, up to 3 callers and 1
    callee, and the last 12 messages.
    """
    def generate():
        if not _is_ollama_alive():
            yield f"data: {json.dumps({'error': 'Ollama is not running.'})}\n\n"
            return
        try:
            ctx = req.context

            if not ctx.get('nodeId'):
                yield f"data: {json.dumps({'error': 'Select a node in the graph to start chatting.'})}\n\n"
                return

            node_label = ctx.get('nodeLabel', 'Unknown')
            node_type  = ctx.get('nodeType', 'Unknown')
            file_path  = ctx.get('filePath', 'Unknown')
            code       = ctx.get('code', '')

            ext = file_path.rsplit('.', 1)[-1].lower() if '.' in file_path else ''
            EXT_LANG = {
                'py': 'python', 'js': 'javascript', 'jsx': 'javascript',
                'ts': 'typescript', 'tsx': 'typescript', 'rs': 'rust',
                'go': 'go', 'java': 'java', 'cs': 'csharp',
                'cpp': 'cpp', 'c': 'c', 'rb': 'ruby', 'php': 'php',
            }
            lang = EXT_LANG.get(ext, ext or 'text')

            MAX_CALLER_SNIPPETS = 3
            MAX_CALLEE_SNIPPETS = 1
            MAX_SNIPPET_CHARS   = 1500

            node_id = ctx.get('nodeId', '')

            def _get_lang_for_node(nid: str) -> str:
                """The language to mark a node's code block with."""
                node_obj = _nodes_by_id.get(nid, {})
                np = node_obj.get('path', '') or ''
                ne = np.rsplit('.', 1)[-1].lower() if '.' in np else ''
                return EXT_LANG.get(ne, ne or 'text')

            def _format_snippet(nid: str, role: str) -> str:
                """A Markdown section with the source of one caller or callee."""
                node_obj = _nodes_by_id.get(nid)
                if not node_obj:
                    return ''
                body = (node_obj.get('code') or '')[:MAX_SNIPPET_CHARS]
                if not body:
                    return ''
                label  = node_obj.get('label', nid)
                npath  = node_obj.get('path', '')
                nlang  = _get_lang_for_node(nid)
                return (
                    f"\n### `{label}` — {npath}\n"
                    f"```{nlang}\n{body}\n```\n"
                )

            raw_callers = list(reverse_call_graph.get(node_id, []))
            # Callers in the same file first, then the ones that call the most
            def _caller_priority(cid: str):
                is_same_file = 1 if file_path in cid else 0
                degree = len(call_graph.get(cid, []))
                return (-is_same_file, -degree)
            raw_callers.sort(key=_caller_priority)
            selected_callers = raw_callers[:MAX_CALLER_SNIPPETS]

            raw_callees = list(call_graph.get(node_id, []))
            selected_callees = raw_callees[:MAX_CALLEE_SNIPPETS]

            caller_text = ''
            if selected_callers:
                caller_text = (
                    '\n## Caller Context\n\n'
                    'The following functions directly invoke the selected function.\n'
                    'These are provided as supporting evidence to help infer the selected function\'s '
                    'role, expected inputs, assumptions, and intended behavior.\n'
                    'Use this context to improve reasoning about the selected function.\n'
                    'Do not analyze these functions independently unless the user\'s question is specifically about them.\n'
                )
                for cid in selected_callers:
                    caller_text += _format_snippet(cid, 'caller')

            callee_text = ''
            if selected_callees:
                callee_text = (
                    '\n## Callee Context\n\n'
                    'The following functions are directly invoked by the selected function.\n'
                    'These are provided as supporting evidence to help understand the selected function\'s '
                    'dependencies and implementation.\n'
                    'Use this context when it helps explain the selected function.\n'
                    'Do not analyze these functions independently unless the user\'s question is specifically about them.\n'
                )
                for ceid in selected_callees:
                    callee_text += _format_snippet(ceid, 'callee')

            neighbors_text = ''
            raw_neighbors = ctx.get('neighbors', [])
            if isinstance(raw_neighbors, dict):
                # Sent while a call graph is open
                perspective = raw_neighbors.get('perspective', 'unknown')
                nodes_list  = raw_neighbors.get('nodes', [])
                neighbors_text = f"\n## Graph Context ({perspective} call graph)\n"
                neighbors_text += '\n'.join(f'- `{n}`' for n in nodes_list[:15])

            system_prompt = (
                f"{CHAT_RULES}\n---\n\n"
                f"# Selected {node_type.capitalize()}\n\n"
                f"**Name:** `{node_label}`\n\n"
                f"**File:** `{file_path}`\n"
            )

            if code:
                system_prompt += (
                    f"\n# Source Code\n\n"
                    f"```{lang}\n{code}\n```\n"
                )

            system_prompt += neighbors_text
            system_prompt += caller_text
            system_prompt += callee_text

            # Shortened before the system prompt is added, so that always stays
            MAX_HISTORY = 12
            trimmed_messages = req.messages[-MAX_HISTORY:]
            messages = [{"role": "system", "content": system_prompt}] + trimmed_messages


            payload = {
                "model": MODEL,
                "keep_alive": KEEP_ALIVE,
                "messages": messages,
                "stream": True,
                "options": {
                    "temperature": 0.3,
                    "top_p": 0.6,
                    "num_ctx": NUM_CTX,
                    "num_predict": MAX_ANSWER
                }
            }


            with requests.post(OLLAMA_URL, json=payload, stream=True, timeout=300) as r:
                for line in r.iter_lines():
                    if line:
                        chunk = json.loads(line)
                        if chunk.get("error"):
                            yield f"data: {json.dumps({'error': chunk['error']})}\n\n"
                            return
                        token = chunk.get("message", {}).get("content", "")
                        if token:
                            yield f"data: {json.dumps({'content': token})}\n\n"
                        if chunk.get("done"):
                            break
            yield f"data: {json.dumps({'done': True})}\n\n"
        except Exception as e:
            logger.exception("CodeQL(CodeQL): chat stream failed")
            yield f"data: {json.dumps({'error': 'Unable to generate chat response right now.'})}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

@app.get("/ollama-status")
def ollama_status():
    """Whether Ollama runs. Not `async`, so a slow check blocks nothing else."""
    return {"running": _is_ollama_alive()}

@app.post("/close-workspace")
async def close_workspace():
    """
    Forgets the open repository, unloads the AI model and deletes the temporary
    GitHub clone.
    Cached graphs are kept, so reopening it is instant.
    """
    global call_graph, reverse_call_graph, all_nodes, all_links, scc_map, scc_members, _nodes_by_id, current_repo_path
    call_graph = {}
    reverse_call_graph = {}
    all_nodes = []
    all_links = []
    scc_map = {}
    scc_members = {}
    _nodes_by_id = {}
    current_repo_path = ""
    _model_queue.submit(_use_model, False)
    try:
        force_rmtree(TEMP_REPO_DIR)
    except OSError:
        logger.exception("Loom: could not delete the temporary clone")
    return {"status": "ok"}

@app.delete("/graph-cache")
async def purge_graph_cache():
    """
    Deletes the cached graph of every repository, and all saved explanations.
    The open graph stays.
    """
    deleted = freed = 0
    try:
        for entry in os.scandir(CACHE_DIR) if os.path.isdir(CACHE_DIR) else ():
            if entry.is_file() and entry.name.endswith((".json", ".json.tmp")):
                size = entry.stat().st_size
                os.remove(entry.path)
                deleted += 1
                freed += size
        explanations = os.path.join(CACHE_DIR, "explanations")
        if os.path.isdir(explanations):
            freed += sum(entry.stat().st_size for entry in os.scandir(explanations))
            shutil.rmtree(explanations)
        return {"status": "ok", "deleted": deleted, "freed": freed}
    except OSError:
        logger.exception("Loom: purging the graph cache failed")
        return {"status": "error", "message": "Could not delete the graph cache."}

class ExportRequest(BaseModel):
    node_ids: list[str] = []  # empty for the whole graph

@app.post("/export-graph")
async def export_graph(req: ExportRequest = None):
    """
    The open graph as JSON for other tools: every symbol, and the calls between
    them. With `node_ids`, only those nodes and the calls among them. A file
    stands for everything declared in it.
    """
    if not all_nodes:
        return {"error": "No graph loaded. Scan a repository first."}
    
    ext_counts = {}
    for node in all_nodes:
        if node.get("type") == "file":
            ext = node.get("label", "").split(".")[-1].lower()
            ext_counts[ext] = ext_counts.get(ext, 0) + 1
    
    primary_lang = max(ext_counts, key=ext_counts.get) if ext_counts else "unknown"
    lang_map = {"py": "Python", "js": "JavaScript", "ts": "TypeScript", "jsx": "React", 
                "tsx": "React TypeScript", "java": "Java", "cs": "C#", "go": "Go", 
                "rs": "Rust", "c": "C", "cpp": "C++"}
    primary_lang = lang_map.get(primary_lang, primary_lang.upper())
    
    repo_name = os.path.basename(current_repo_path.rstrip("/")) if current_repo_path else "unknown"
    
    node_ids_filter = set(req.node_ids) if req and req.node_ids else None
    
    if node_ids_filter:
        files = {i.split(":", 1)[1] for i in node_ids_filter if i.startswith("file:")}
        node_ids_filter |= {n["id"] for n in all_nodes if n["id"].split(":", 2)[1:2] and n["id"].split(":", 2)[1] in files}
        export_nodes = [n for n in all_nodes if n["id"] in node_ids_filter]
        export_edges = [l for l in all_links if l.get("type") == "call" 
                        and l["source"] in node_ids_filter and l["target"] in node_ids_filter]
    else:
        export_nodes = all_nodes
        export_edges = [l for l in all_links if l.get("type") == "call"]
    
    formatted_nodes = []
    for node in export_nodes:
        if node.get("type") not in ("root", "file"):
            parts = node["id"].split(":")
            file_path = parts[1] if len(parts) >= 2 else ""
            formatted_nodes.append({
                "id": node["id"],
                "name": node.get("label", "").replace("()", ""),
                "file": file_path
            })
    
    formatted_edges = [
        {"from": e["source"], "to": e["target"], "type": "call"}
        for e in export_edges
    ]
    
    return {
        "schema_version": "1.0",
        "meta": {
            "repo": repo_name,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "language": primary_lang
        },
        "nodes": formatted_nodes,
        "edges": formatted_edges
    }

@app.post("/shutdown")
def shutdown(parent: int):
    """
    Stops the backend when its window closes. The packaged backend runs as a
    child of a small launcher, and killing the launcher alone would leave this
    process behind, holding the port. `parent` is the launcher's process ID, so
    a second Loom window cannot stop the backend of the first.
    """
    if parent != os.getppid():
        return {"status": "not yours"}
    threading.Timer(0.1, _exit).start()
    return {"status": "ok"}

def _exit() -> None:
    """Ends the backend at once, without leaving the model in graphics memory."""
    _use_model(False, timeout=1)
    os._exit(0)

def _exit_with_window() -> None:
    """Also stops if the window crashes: its end of our input then closes."""
    try:
        if stat.S_ISFIFO(os.fstat(0).st_mode):
            while os.read(0, 1024):
                pass
            _exit()
    except OSError:
        pass

if __name__ == "__main__":
    import uvicorn
    if getattr(sys, "frozen", False) and os.name == "posix":
        threading.Thread(target=_exit_with_window, daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=PORT)
    _use_model(False, timeout=1)  # stopped from a terminal
