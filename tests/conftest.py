import os
import shutil
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
EXAMPLES = REPO / "examples"

# Tests drive the CLI from inside whatever shell runs them, possibly an AI
# agent's. Agent markers are removed so that compliance behaviour is tested
# explicitly rather than by accident.
for _name in ("ALGOFLIGHT_AGENT", "CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CURSOR_AGENT",
              "CODEX_SANDBOX", "GEMINI_CLI", "AI_AGENT", "ALGOFLIGHT_AI_ASSISTANCE"):
    os.environ.pop(_name, None)
os.environ["NO_COLOR"] = "1"

needs_cxx = pytest.mark.skipif(shutil.which("c++") is None, reason="needs a C++ compiler")


@pytest.fixture
def example(tmp_path):
    """Copy a bundled example into a temp directory and return its path."""

    def make(name: str) -> Path:
        target = tmp_path / name
        shutil.copytree(EXAMPLES / name, target, ignore=shutil.ignore_patterns(".algoflight"))
        return target

    return make
