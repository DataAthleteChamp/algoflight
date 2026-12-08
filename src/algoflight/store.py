"""The local evidence store: `.algoflight/` inside the project.

    runs/exp-001.json  one immutable record per experiment (manifest + per-case results)
    objects/<sha>      content-addressed snapshots of the sources that were run
    journal.jsonl      append-only events: recorded (with record hash), promoted,
                       rejected, held, hypothesis. The champion is derived from it.
    vault/cx-001/      preserved counterexamples
    build/ cases/      caches, safe to delete at any time

Plain JSON files, no database: they diff, they merge, and they can be read
without AlgoFlight.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from .build import sha256_bytes
from .errors import StoreError
from .provenance import now_iso

SCHEMA = 1
_RUN_FILE = re.compile(r"^exp-(\d+)\.json$")
_GITIGNORE = "# caches: safe to delete, never worth committing\nbuild/\ncases/\ntmp/\nrepro/\n"


class Store:
    def __init__(self, root: Path):
        self.root = root
        self.dir = root / ".algoflight"

    def ensure(self) -> Path:
        self.dir.mkdir(parents=True, exist_ok=True)
        ignore = self.dir / ".gitignore"
        if not ignore.exists():
            ignore.write_text(_GITIGNORE)
        return self.dir

    # objects

    def put_object(self, data: bytes) -> str:
        digest = sha256_bytes(data)
        path = self.ensure() / "objects" / digest
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(f".tmp{os.getpid()}")
            tmp.write_bytes(data)
            os.replace(tmp, path)
        return digest

    def get_object(self, digest: str) -> bytes:
        path = self.dir / "objects" / digest
        if not path.is_file():
            raise StoreError(f"source snapshot {digest[:12]} is missing from {path.parent}")
        return path.read_bytes()

    # runs

    def run_ids(self) -> list[str]:
        folder = self.dir / "runs"
        if not folder.is_dir():
            return []
        numbers = sorted(
            int(match.group(1)) for name in os.listdir(folder) if (match := _RUN_FILE.match(name))
        )
        return [run_name(number) for number in numbers]

    def save_run(self, record: dict, consumed_hypothesis: bool = False) -> str:
        """Assign the next id, write the record once, and journal its hash.
        The id is claimed by exclusive file creation, so two writers cannot
        collide; the record is never rewritten afterwards."""
        folder = self.ensure() / "runs"
        folder.mkdir(exist_ok=True)
        ids = self.run_ids()
        number = int(ids[-1].split("-")[1]) + 1 if ids else 1
        while True:
            run_id = run_name(number)
            path = folder / f"{run_id}.json"
            try:
                handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
            except FileExistsError:
                number += 1
                continue
            record["id"] = run_id
            record["reproduce"] = f"algoflight reproduce {run_id}"
            data = (json.dumps(record, indent=1) + "\n").encode("utf-8")
            with os.fdopen(handle, "wb") as out:
                out.write(data)
            self.append_event(
                "recorded", id=run_id, sha256=sha256_bytes(data),
                consumed_hypothesis=consumed_hypothesis,
            )
            return run_id

    def load_run(self, run_id: str) -> dict:
        path = self.dir / "runs" / f"{run_id}.json"
        try:
            return json.loads(path.read_text())
        except FileNotFoundError:
            raise StoreError(f"no such experiment: {run_id}") from None
        except ValueError as exc:
            raise StoreError(f"{path} is not valid JSON: {exc}") from exc

    def load_all(self) -> list[dict]:
        return [self.load_run(run_id) for run_id in self.run_ids()]

    # journal: an append-only event log; state is derived by replaying it

    def append_event(self, event: str, **fields) -> dict:
        entry = {"t": now_iso(), "event": event, **fields}
        path = self.ensure() / "journal.jsonl"
        with open(path, "a", encoding="utf-8") as out:
            out.write(json.dumps(entry, separators=(",", ":")) + "\n")
        return entry

    def events(self) -> list[dict]:
        path = self.dir / "journal.jsonl"
        if not path.is_file():
            return []
        entries = []
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                entries.append(json.loads(line))
            except ValueError as exc:
                raise StoreError(f"{path}:{number} is not valid JSON: {exc}") from exc
        return entries

    def state(self) -> dict:
        """Champion, per-experiment decisions, open hypothesis and record
        hashes, as they stand after replaying the journal."""
        existing = set(self.run_ids())
        state = {"champion": None, "decisions": {}, "next": None, "hashes": {}, "lineage": []}
        for entry in self.events():
            kind, run_id = entry.get("event"), entry.get("id")
            if kind == "recorded":
                state["hashes"][run_id] = entry.get("sha256")
                if entry.get("consumed_hypothesis"):
                    state["next"] = None
            elif kind in ("promoted", "rejected", "held"):
                status = {"promoted": "accepted", "rejected": "rejected", "held": "pending"}[kind]
                state["decisions"][run_id] = {
                    "status": status,
                    "reason": entry.get("reason"),
                    "by": entry.get("by"),
                    "t": entry.get("t"),
                }
                # The champion is the most recently promoted experiment that is
                # still accepted: rejecting a champion hands the title back.
                if run_id in state["lineage"]:
                    state["lineage"].remove(run_id)
                if kind == "promoted" and run_id in existing:
                    state["lineage"].append(run_id)
            elif kind == "hypothesis":
                state["next"] = entry.get("text") or None
        state["champion"] = state["lineage"][-1] if state["lineage"] else None
        return state

    def champion(self) -> str | None:
        return self.state()["champion"]

    def verify(self) -> list[dict]:
        """Experiment records whose bytes no longer match the hash journaled
        when they were written, or that have gone missing."""
        problems = []
        for run_id, expected in self.state()["hashes"].items():
            path = self.dir / "runs" / f"{run_id}.json"
            if not path.is_file():
                problems.append({"id": run_id, "problem": "record file is missing"})
            elif expected and sha256_bytes(path.read_bytes()) != expected:
                problems.append({"id": run_id, "problem": "record was modified after it was written"})
        return problems

    # references

    def resolve(self, ref: str) -> str:
        """`exp-012`, `12`, `last`, `last~2`, `champion`, `best`, or a tag."""
        ids = self.run_ids()
        if not ids:
            raise StoreError("no experiments recorded yet (start with `algoflight experiment evaluate`)")
        ref = ref.strip()
        match = re.fullmatch(r"(?:last|@)(?:~(\d+))?", ref)
        if match:
            back = int(match.group(1) or 0)
            if back >= len(ids):
                raise StoreError(f"'{ref}': only {len(ids)} experiment(s) recorded")
            return ids[-1 - back]
        match = re.fullmatch(r"(?:exp-?)?(\d+)", ref)
        if match:
            run_id = run_name(int(match.group(1)))
            if run_id not in ids:
                raise StoreError(f"no such experiment: {run_id}")
            return run_id
        if ref == "champion":
            champion = self.champion()
            if champion is None:
                raise StoreError("no champion yet (accept an experiment with `algoflight accept`)")
            return champion
        runs = self.load_all()
        if ref == "best":
            best = best_run(runs, runs[-1])
            if best is None:
                raise StoreError("no scored experiment to call 'best'")
            return best["id"]
        tagged = [run["id"] for run in runs if run.get("tag") == ref]
        if tagged:
            return tagged[-1]
        raise StoreError(f"cannot resolve experiment reference '{ref}'")


def run_name(number: int) -> str:
    return f"exp-{number:03d}"


def best_run(runs: list[dict], like: dict) -> dict | None:
    """The best fully-valid run measured by the same evaluation as `like`."""
    fingerprint = like.get("eval", {}).get("fingerprint")
    objective = like.get("eval", {}).get("objective")
    candidates = [
        run
        for run in runs
        if run.get("eval", {}).get("fingerprint") == fingerprint
        and run.get("summary", {}).get("score_mean") is not None
        and run["summary"].get("failed", 0) == 0
    ]
    if not candidates or objective not in ("minimize", "maximize"):
        return None
    pick = min if objective == "minimize" else max
    return pick(candidates, key=lambda run: run["summary"]["score_mean"])
