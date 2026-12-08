"""The bundled skills must satisfy the Agent Skills specification
(https://agentskills.io/specification) and stay short enough to be worth loading."""

import re
from pathlib import Path

import pytest

from algoflight.context import list_skills, parse_frontmatter

SKILLS = Path(__file__).resolve().parents[1] / "skills"
NAMES = sorted(p.name for p in SKILLS.iterdir() if (p / "SKILL.md").is_file())
ALLOWED_KEYS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools",
                "author", "version"}  # the last two are metadata sub-keys in the flat parse


def test_the_expected_skills_exist():
    assert NAMES == ["benchmarking", "contest-compliance", "cpp-correctness", "cpp-performance",
                     "experiment-design", "stress-testing"]
    assert [skill["name"] for skill in list_skills()] == NAMES


@pytest.mark.parametrize("name", NAMES)
def test_skill_follows_the_specification(name):
    text = (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")
    assert text.startswith("---\n"), "SKILL.md must start with YAML frontmatter"
    meta = parse_frontmatter(text)
    assert meta["name"] == name, "name must match the directory"
    assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name) and len(name) <= 64
    description = meta["description"]
    assert 1 <= len(description) <= 1024
    assert "Use when" in description, "the description must say when to activate"
    assert set(meta) <= ALLOWED_KEYS
    body = text.split("\n---\n", 1)[1]
    assert len(body.splitlines()) <= 120, "keep skills short: move detail to references/"
    assert "## Outcome to check" in body, "every skill names a measurable outcome"
