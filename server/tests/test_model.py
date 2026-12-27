import re
from pathlib import Path

import main

ROOT = Path(main.__file__).resolve().parents[1]


def test_setup_screen_installs_the_model_the_backend_uses():
    installer = (ROOT / "client/src/OllamaInstaller.js").read_text(encoding="utf-8")
    assert re.search(r"MODEL_NAME = '([^']+)'", installer).group(1) == main.MODEL
    assert f"ollama pull {main.MODEL}" in (ROOT / "README.md").read_text(encoding="utf-8")


def test_every_part_uses_the_same_port():
    assert f":{main.PORT}'" in (ROOT / "client/src/api.js").read_text(encoding="utf-8")
    assert f"BACKEND_PORT: u16 = {main.PORT};" in (ROOT / "client/src-tauri/src/lib.rs").read_text(encoding="utf-8")
