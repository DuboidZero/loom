import re
from pathlib import Path

import main

ROOT = Path(main.__file__).resolve().parents[1]


def test_setup_screen_installs_the_model_the_backend_uses():
    installer = (ROOT / "client/src/OllamaInstaller.js").read_text(encoding="utf-8")
    assert re.search(r"MODEL_NAME = '([^']+)'", installer).group(1) == main.MODEL
    assert f"ollama pull {main.MODEL}" in (ROOT / "README.md").read_text(encoding="utf-8")
