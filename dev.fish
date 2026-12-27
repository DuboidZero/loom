#!/usr/bin/env fish
# Runs Loom from the source code on Linux: the Python backend, then the window.
# Usage: ./dev.fish

set REPO_ROOT (realpath (dirname (status filename)))
set VENV_PYTHON $REPO_ROOT/loom-venv/bin/python
set SERVER_PY   $REPO_ROOT/server/main.py
set CLIENT_DIR  $REPO_ROOT/client

set BOLD    (set_color --bold)
set GREEN   (set_color green)
set CYAN    (set_color cyan)
set YELLOW  (set_color yellow)
set RED     (set_color red)
set RESET   (set_color normal)

echo ""
echo "$BOLD$CYAN  ██╗      ██████╗  ██████╗ ███╗   ███╗$RESET"
echo "$BOLD$CYAN  ██║     ██╔═══██╗██╔═══██╗████╗ ████║$RESET"
echo "$BOLD$CYAN  ██║     ██║   ██║██║   ██║██╔████╔██║$RESET"
echo "$BOLD$CYAN  ██║     ██║   ██║██║   ██║██║╚██╔╝██║$RESET"
echo "$BOLD$CYAN  ███████╗╚██████╔╝╚██████╔╝██║ ╚═╝ ██║$RESET"
echo "$BOLD$CYAN  ╚══════╝ ╚═════╝  ╚═════╝ ╚═╝     ╚═╝$RESET"
echo ""

if not test -f $VENV_PYTHON
    echo "$RED  ✗ Python venv not found at $VENV_PYTHON$RESET"
    echo "    Run: python -m venv loom-venv && loom-venv/bin/pip install -r server/requirements.txt"
    exit 1
end

if not command -q npm
    echo "$RED  ✗ npm not found. Install it with: sudo pacman -S nodejs npm$RESET"
    exit 1
end

if not command -q cargo
    echo "$YELLOW  ⚠ cargo not found — Tauri may fail to compile.$RESET"
    echo "    Install with: sudo pacman -S rustup && rustup default stable"
end

# If the window fails with a Wayland "protocol error", start it like this:
#   WEBKIT_DISABLE_DMABUF_RENDERER=1 ./dev.fish
# Only do so if you have to: it makes the graph about 15 times slower.

echo "$GREEN  → Starting Python backend...$RESET"
$VENV_PYTHON $SERVER_PY &
set BACKEND_PID $last_pid
echo "    PID $BACKEND_PID — listening on http://127.0.0.1:17845"

sleep 2

# It stops right away if something is wrong, such as a port in use
if not kill -0 $BACKEND_PID 2>/dev/null
    echo "$RED  ✗ Backend failed to start. Check server/main.py for errors.$RESET"
    exit 1
end
echo "$GREEN  ✓ Backend ready$RESET"
echo ""

# Stops the backend, however this script ends
function _loom_cleanup
    echo ""
    echo "$YELLOW  Shutting down backend (PID $BACKEND_PID)...$RESET"
    kill $BACKEND_PID 2>/dev/null
    wait $BACKEND_PID 2>/dev/null
    echo "$CYAN  Loom stopped.$RESET"
    echo ""
end

trap _loom_cleanup EXIT
trap _loom_cleanup INT

echo "$GREEN  → Starting Tauri dev app...$RESET"
echo "$YELLOW  (First run compiles Rust — this takes a few minutes)$RESET"
echo ""

cd $CLIENT_DIR
npm run tauri dev

