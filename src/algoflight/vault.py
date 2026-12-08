"""The Counterexample Vault: every failing input worth keeping.

    .algoflight/vault/cx-001/
        input.txt  expected.txt  actual.txt  info.json

A counterexample is evidence, so it is kept even after the bug is fixed.
`promote` turns one into a permanent regression test: a plain input/answer
pair in the project's test directory, picked up by `[cases] files`.
"""

from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path

from .config import Project
from .errors import AlgoFlightError

_ENTRY = re.compile(r"^cx-(\d+)$")
DEFAULT_REGRESSION_DIR = "tests/regress"


def vault_dir(project: Project) -> Path:
    return project.store_dir / "vault"


def new_entry(project: Project) -> tuple[str, Path]:
    """Claim the next `cx-NNN` directory."""
    base = vault_dir(project)
    base.mkdir(parents=True, exist_ok=True)
    numbers = [int(m.group(1)) for name in os.listdir(base) if (m := _ENTRY.match(name))]
    number = max(numbers, default=0) + 1
    while True:
        entry_id = f"cx-{number:03d}"
        try:
            (base / entry_id).mkdir()
            return entry_id, base / entry_id
        except FileExistsError:
            number += 1


def list_entries(project: Project) -> list[dict]:
    base = vault_dir(project)
    if not base.is_dir():
        return []
    entries = []
    for name in sorted(os.listdir(base)):
        info = base / name / "info.json"
        if _ENTRY.match(name) and info.is_file():
            try:
                entries.append(json.loads(info.read_text()))
            except ValueError:
                continue
    return entries


def resolve(project: Project, ref: str) -> str:
    match = re.fullmatch(r"(?:cx-?)?(\d+)", ref.strip())
    entries = [entry["id"] for entry in list_entries(project)]
    if ref.strip() == "last" and entries:
        return entries[-1]
    if match:
        entry_id = f"cx-{int(match.group(1)):03d}"
        if entry_id in entries:
            return entry_id
    raise AlgoFlightError(f"no such counterexample: {ref} (see `algoflight vault`)")


def load_entry(project: Project, ref: str) -> dict:
    entry_id = resolve(project, ref)
    return json.loads((vault_dir(project) / entry_id / "info.json").read_text())


def promote(project: Project, ref: str, directory: str | None = None) -> dict:
    """Copy a counterexample into the project as a regression test."""
    entry_id = resolve(project, ref)
    folder = vault_dir(project) / entry_id
    info = json.loads((folder / "info.json").read_text())
    target_dir = project.root / (directory or DEFAULT_REGRESSION_DIR)
    target_dir.mkdir(parents=True, exist_ok=True)
    test_input = target_dir / f"{entry_id}.in"
    shutil.copyfile(folder / "input.txt", test_input)
    written = [str(test_input.relative_to(project.root))]
    expected = folder / "expected.txt"
    if expected.is_file():
        answer = target_dir / f"{entry_id}.ans"
        shutil.copyfile(expected, answer)
        written.append(str(answer.relative_to(project.root)))
    info["status"] = "promoted"
    info["regression_test"] = written[0]
    (folder / "info.json").write_text(json.dumps(info, indent=1) + "\n")
    pattern = project.files
    covered = False
    if pattern:
        import glob

        covered = str(test_input) in glob.glob(str(project.root / pattern), recursive=True)
    return {
        "id": entry_id,
        "files": written,
        "covered_by_config": covered,
        "hint": None if covered else (
            f'add `files = "{directory or DEFAULT_REGRESSION_DIR}/*.in"` under [cases] in '
            "algoflight.toml so every test and experiment runs it"
        ),
    }
