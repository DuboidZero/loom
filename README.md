<div align="center">

<img src="client/src/logo.png" alt="Loom Logo" width="96" />

# Loom

**Understand any codebase. In minutes.**

*A local-first codebase analysis tool. Interactive call graphs, dependency analysis, and source exploration — entirely on your machine.*

<br />

[![GitHub release](https://img.shields.io/github/v/release/DuboidZero/loom?style=flat-square&color=6c63ff&label=version)](https://github.com/DuboidZero/loom/releases)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux-brightgreen?style=flat-square)](https://github.com/DuboidZero/loom/releases)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue?style=flat-square)](LICENSE)
[![Built with Tauri](https://img.shields.io/badge/built%20with-Tauri%20v2-orange?style=flat-square&logo=tauri)](https://tauri.app)
[![Python](https://img.shields.io/badge/backend-Python%203-3776ab?style=flat-square&logo=python&logoColor=white)](https://python.org)
[![React](https://img.shields.io/badge/frontend-React%2019-61dafb?style=flat-square&logo=react&logoColor=black)](https://react.dev)

<br />

[**Download**](#installation) · [**How It Works**](#how-it-works) · [**Architecture**](#architecture) · [**Philosophy**](#philosophy)

</div>

---

[![Demo](client/images/demo.webm)](https://github.com/user-attachments/assets/43ebfe10-2d1f-4789-87a2-65fcc48e8a79)

<div align="center">

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

🟩 &nbsp;**100% Local** &nbsp;&nbsp;·&nbsp;&nbsp; 🕸 &nbsp;**Interactive 3D Graphs** &nbsp;&nbsp;·&nbsp;&nbsp; ⚡ &nbsp;**GitHub Import** &nbsp;&nbsp;·&nbsp;&nbsp; 🤖 &nbsp;**Optional AI**

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

</div>

---

## Why Loom?

Jumping into an unfamiliar codebase is one of the most expensive things a developer does.

You open a file. It calls ten things. Each of those calls ten more. You lose the thread. You start over.

Loom fixes that. Drop in any repository — local or GitHub — and within seconds you have a **navigable 3D map** of every function, class, and module, and every relationship between them. Click a node. See who calls it, what it calls, where it lives.

Understanding a new codebase used to take days. With Loom, it takes minutes.

---

## Screenshots

<div align="center">

| 3D Call Graph | AI Code Assistant |
|:---:|:---:|
| ![A file and its functions in the 3D graph](client/images/screenshot-graph.png) | ![An answer with the order of calls above it](client/images/screenshot-ai.png) |

| Reverse Call Graph | Source Viewer |
|:---:|:---:|
| ![Every function that uses the selected one](client/images/screenshot-callgraph.png) | ![The source code below the graph](client/images/screenshot-source.png) |

| Explanations | Welcome Screen |
|:---:|:---:|
| ![A short explanation of the selected function](client/images/screenshot-explain.png) | ![The welcome screen](client/images/screenshot-welcome.png) |

</div>

---

## Features

| Feature | Description |
|---|---|
| 🕸 **Interactive 3D Call Graph** | Interactive 3D call graph built with Three.js. Rotate, zoom, and explore your entire codebase spatially. Large repositories stay smooth. |
| 👁 **Integrated Source Viewer** | Click any node to read its full implementation inline, with syntax highlighting, without leaving Loom. |
| ⎇ **GitHub Import** | Paste a GitHub URL. Loom clones and analyzes the repo automatically. |
| 🔁 **Reverse Call Graph** | Flip the graph instantly — see everything that calls a given function, not just what it calls. |
| 🔴 **SCC Detection** | Strongly Connected Components are detected and highlighted. Spot recursive cycles and architectural knots at a glance. |
| 📤 **JSON & SVG Export** | Export the full call graph as structured JSON for downstream tooling, or as SVG. |
| ⚡ **Graph Caching** | Large repos are cached after the first scan. Subsequent loads are instant. |
| 🌐 **Multi-language Support** | Broad language support, including Python, JavaScript/TypeScript, Go, Rust, Java, C/C++, C#, and more. |
| 🧹 **Only Your Code** | Files that Git ignores, virtual environments and minified code are left out, so the graph shows what you wrote. |
| 🤖 **AI Code Assistant** | Short, direct answers about any function, class or whole file, with more detail on request. They are based on the call graph, and explanations are saved, so each is written only once. |
| 🧭 **Call Order** | Ask how something works, and Loom lists the calls in order above the answer. Click one to open that function. |
| 🔄 **Automatic Updates** | New versions install when you close Loom (`.exe`, AppImage) or with one click (`.msi`, `.deb`). Every update is signed. |

---

## Supported Languages

<div align="center">

| Language | Extension(s) | Language | Extension(s) |
|---|---|---|---|
| Python | `.py`, `.ipynb` | Rust | `.rs` |
| JavaScript | `.js`, `.jsx` | Java | `.java` |
| TypeScript | `.ts`, `.tsx` | C# | `.cs` |
| Go | `.go` | C / C++ | `.c`, `.cpp`, `.h`, `.hpp` |
| Ruby | `.rb` | Swift | `.swift` |
| Kotlin | `.kt`, `.kts` | Dart | `.dart` |
| PHP | `.php` | Elixir | `.ex`, `.exs` |
| Lua | `.lua` | Zig | `.zig` |
| Scala | `.scala` | Bash / Shell | `.sh`, `.bash` |
| R | `.r` | Perl | `.pl`, `.pm` |

</div>

---

## Architecture

Loom is a [Tauri v2](https://tauri.app) desktop application. A Python backend handles all the heavy lifting — parsing, graph construction, analysis — and exposes a local FastAPI server. The React frontend consumes that API and renders everything in Three.js.

```mermaid
flowchart TD
    A([Repository]) --> B[File Scanner]
    B --> C{Language Parser}

    C --> PY[Python AST]
    C --> TS[tree-sitter\n15 languages]
    C --> RE[Regex\nElixir, Zig, Scala, R, Perl]

    PY & TS & RE --> D[Symbols + References]
    D --> E[Scope-aware\nCall Resolution]
    E --> F[Call Graph Builder\nNodes + Edges]

    F --> G[SCC Analysis\nTarjan's Algorithm]
    F --> H[Reverse Call Graph]

    G & H --> I[(Graph Cache\n~/.loom/)]

    I --> J[FastAPI Server\nlocalhost]

    J --> K[React Frontend]
    K --> L[Three.js\n3D Graph]
    K --> M[Monaco\nSource Viewer]
    K --> N[Ollama\nAI Assistant]
```

### Data Flow

```
Repository path or GitHub URL
        ↓
  File collection (gitignore-aware, venv-safe)
        ↓
  Per-language parsing → symbol extraction
        ↓
  Scope-aware reference matching → edge discovery
        ↓
  Graph: nodes (classes, methods, functions, ...) + edges (calls)
        ↓
  Tarjan SCC pass → cycle detection
        ↓
  JSON cache persisted to ~/.loom/graph_cache/
        ↓
  FastAPI REST API served at localhost
        ↓
  React / Three.js renders the live 3D graph
```

---

## Installation

### Prerequisites

- **[Ollama](https://ollama.com)** — only needed for the AI features. On Windows, Loom can install it for you, along with the model. On Linux, install it, then get the model:
  ```bash
  ollama pull qwen2.5-coder:7b
  ```
- **Git** — only needed to import GitHub repositories. On Windows, Loom fetches its own copy if you have none.

---

<details>
<summary><strong>🪟 Windows</strong></summary>
<br />

1. Go to [Releases](https://github.com/DuboidZero/loom/releases) and download the latest `.msi` or `.exe` installer.
2. Run the installer. Windows may show a SmartScreen prompt — click **More info → Run anyway**.
3. Launch **Loom** from the Start Menu.

> Ollama is auto-detected. If it isn't found, Loom walks you through setup on first launch.

</details>

<details>
<summary><strong>🐧 Linux</strong></summary>
<br />

Download the latest `.AppImage` or `.deb` from [Releases](https://github.com/DuboidZero/loom/releases), and run these where you saved it.

**AppImage (universal)**
```bash
chmod +x Loom_*_amd64.AppImage
./Loom_*_amd64.AppImage
```

Keep it in a folder you can write to, so that it can update itself.

**Debian / Ubuntu (.deb)**
```bash
sudo apt install ./Loom_*_amd64.deb
```

> Tested on Arch Linux. Should work on any modern x86-64 distribution.

</details>

<details>
<summary><strong>🔨 Build from Source</strong></summary>
<br />

**Requirements:** Node.js 22+, Python 3.11+, Rust (stable)

```bash
# 1. Clone
git clone https://github.com/DuboidZero/loom.git
cd loom

# 2. Frontend dependencies
cd client && npm install && cd ..

# 3. Backend dependencies
python -m venv loom-venv && loom-venv/bin/pip install -r server/requirements.txt   # Linux
pip install -r server/requirements.txt                                             # Windows

# 4. Dev mode: starts the backend and the window
./dev.fish   # Linux
dev.bat      # Windows
```

**Produce a distributable:**
```bash
cd client

# Linux (AppImage + .deb)
npm run build:linux

# Windows (.msi + .exe)
npm run build:windows
```

</details>

---

### Updates

Loom looks for a new version when it starts, downloads it in the background, and installs it when you close Loom. You can turn this off under **Settings > Configuration > Updates**.

- The `.msi` and `.deb` need your permission to install, so Loom shows a button in the menu bar instead.
- To look for a version, Loom contacts GitHub, which sees your IP address, as with any download. Your code is never sent.
- Every update is signed, and Loom refuses files that are not.
- Versions up to 5.2.0 cannot update themselves. Download a newer one once.

---

## How It Works

### 1 · Open a Repository

Drop in a local folder or paste a GitHub URL. Loom clones and indexes it automatically.

### 2 · Graph Construction

Loom parses every source file with a real parser: Python's own `ast`, and [tree-sitter](https://tree-sitter.github.io) for 15 other languages. (Elixir, Zig, Scala, R and Perl use simpler pattern matching.) It extracts classes, methods, functions, interfaces, structs, enums, types, components, macros, constants and properties, each nested under whatever contains it.

Calls are then matched from the closest scope outwards: the same class, the same file, then the rest of the repository. If several functions fit equally well, Loom draws no edge instead of guessing.

### 3 · Analysis

- **Forward call graph** — what does this function call?
- **Reverse call graph** — what calls this function?
- **SCC detection** — which functions are in a mutual call cycle?

Results are persisted to `~/.loom/graph_cache/` and keyed by a fingerprint of the repository state. The second time you open a repo, the graph is instant.

### 4 · Explore

Navigate the 3D graph freely. Click any node to open its source in the integrated viewer. Toggle between forward and reverse perspectives. Search it, or filter it by language and type. In a call graph, choose how many calls deep it goes.

### 5 · Ask the AI (Optional)

With [Ollama](https://ollama.com) on your computer, Loom includes an AI assistant. Select any node, open the chat, and ask a question. Nothing is sent to the AI until you ask. It then gets:

- The selected code
- Up to 8 functions that it calls, and up to 3 that use it
- Functions that you name in your question
- The order of calls, if you ask how something works
- Your recent messages

Everything has to fit into what the model can read at once. If the selected code is too long for that, Loom tells you how many lines it left out.

It's a useful tool for getting oriented in unfamiliar code. It is not the point of Loom.

---

## Philosophy

Loom is built around one principle: the repository is the source of truth.

Instead of asking developers to manually describe their codebase, Loom analyzes it directly. It reads the code, maps the relationships, and surfaces the structure — automatically.

Everything happens locally. No uploads. No accounts. No cloud. Just your repository and the tools to understand it.

The graph is the product. Everything else — the source viewer, the AI assistant, the export — exists to make the graph more useful.

---

## Tech Stack

<details>
<summary><strong>Show full stack</strong></summary>
<br />

| Layer | Technology |
|---|---|
| Desktop shell | [Tauri v2](https://tauri.app) (Rust) |
| Frontend framework | [React 19](https://react.dev) |
| 3D visualization | [Three.js](https://threejs.org) + [React Three Fiber](https://github.com/pmndrs/react-three-fiber) |
| Code editor | [Monaco Editor](https://microsoft.github.io/monaco-editor/) |
| Backend | [FastAPI](https://fastapi.tiangolo.com) + [Uvicorn](https://www.uvicorn.org) |
| Parsing | [tree-sitter](https://tree-sitter.github.io) + Python `ast` |
| Git integration | [GitPython](https://gitpython.readthedocs.io) |
| AI inference | [Ollama](https://ollama.com) (local) |
| Packaging | [PyInstaller](https://pyinstaller.org) + Tauri bundler |

</details>

---

## Project Status

Loom is actively developed in my spare time.

New releases are shipped when they're ready rather than on a fixed schedule. The focus is on building reliable functionality over chasing deadlines.

---

## Contributing

Contributions are welcome. If you're adding a parser for a new language or fixing a graph bug, open a PR. If you're unsure whether something fits, open an issue first.

```bash
# Backend (hot-reload). The window expects it on this port
cd server
uvicorn main:app --reload --port 17845

# Frontend
cd client
npm start

# Backend tests
pip install -r server/requirements-dev.txt
python -m pytest server/tests
```

To add a language, create a definition in `server/parsing/languages/`, register its extensions in that folder's `__init__.py`, and add a sample to `server/tests/test_languages.py`.

---

## License

Apache 2.0 © [DuboidZero](https://github.com/DuboidZero)

---

<div align="center">

*Built because reading other people's code shouldn't feel like archaeology.*

**[⬆ Back to top](#loom)**

</div>
