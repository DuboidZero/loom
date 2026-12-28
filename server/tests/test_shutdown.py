import os
import subprocess
import sys
import threading

import main


def test_only_the_window_that_started_the_backend_can_stop_it(monkeypatch):
    stopped = threading.Event()
    monkeypatch.setattr(os, "_exit", lambda code: stopped.set())
    assert main.shutdown(parent=1 if os.getppid() != 1 else 2) == {"status": "not yours"}
    assert not stopped.wait(0.3)
    assert main.shutdown(parent=os.getppid()) == {"status": "ok"}
    # If it came after this test, the real _exit() would end the run as a success
    assert stopped.wait(5)


def test_backend_stops_when_its_window_disappears():
    if os.name != "posix":
        return
    code = "import main, time; main._exit_with_window(); time.sleep(30)"
    process = subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE,
                               env={**os.environ, "OLLAMA_HOST": "127.0.0.1:9"},
                               cwd=os.path.dirname(main.__file__))
    process.stdin.close()
    assert process.wait(timeout=20) == 0
