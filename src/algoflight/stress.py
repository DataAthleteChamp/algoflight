"""Differential stress testing: hunt for an input that breaks a solution, then
make that input as small as it will go."""

from __future__ import annotations

import itertools
import json
import os
import shutil
import time
from pathlib import Path

from .api import Progress, _noop, build, compliance_stamp, make_judge
from .build import Built
from .config import Project
from .errors import CaseError, ConfigError
from .evaluate import Case, Judge, fill_generator_args, judge_case, make_scratch, reference_answer
from .provenance import now_iso
from .runner import execute, parallel_map
from .shrink import shrink_input
from .vault import new_entry

PREVIEW_BYTES = 2000
SIZE_LADDER = (1, 2, 3, 4, 6, 8, 12, 16, 24, 32, 48, 64, 80)
SEEDS_PER_SIZE = 40


def size_for(index: int) -> int:
    """Sizes sweep 1..100 and repeat, so small inputs are tried first and keep
    being tried: small counterexamples are the ones people can read."""
    return 1 + index % 100


def _generate(project: Project, generator: Built, template: list[str], seed: int, size: int, path: Path) -> None:
    argv = generator.argv + fill_generator_args(template, seed, size)
    result = execute(argv, stdout=path, timeout=120, cwd=project.root)
    if not result.ok:
        raise CaseError(
            f"generator '{generator.name}' failed for seed {seed} (size {size}): {result.describe()}"
            + (f"\n{result.stderr.strip()}" if result.stderr.strip() else "")
        )


def stress(
    project: Project,
    target: str | None = None,
    *,
    against: str | None = None,
    generator: str | None = None,
    generator_args: list[str] | None = None,
    count: int = 1000,
    time_budget: float | None = None,
    start_seed: int = 1,
    jobs: int | None = None,
    sanitize: bool = False,
    shrink: bool = True,
    shrink_time: float = 20.0,
    time_limit: float | None = None,
    actor: str = "cli",
    progress: Progress = _noop,
) -> dict:
    jobs = jobs or project.default_jobs()
    ref = target or project.solution
    if target is None and ref not in project.targets:
        raise ConfigError(f"nothing to stress: no '{ref}' target; pass a source file")
    gen_ref = generator or project.generator
    if not gen_ref:
        raise ConfigError("stress needs a generator: set `generator` in [cases] or pass --gen")
    template = generator_args or project.generator_args
    if generator_args is None and generator is not None and not project.has_config:
        template = ["{seed}"]
    sized = any("{size}" in arg for arg in template)

    solution = build(project, ref, "sanitize" if sanitize else "release", progress)
    gen = build(project, gen_ref, progress=progress)
    judge = make_judge(project, progress, time_limit, reference=against)
    validator = build(project, project.validator, progress=progress) if project.validator else None

    scratch = make_scratch(project)
    judge_answers = scratch / "answers"
    started = time.monotonic()
    state: dict = {"tested": 0, "failure": None}

    def attempt(index: int) -> dict:
        seed = start_seed + index
        size = size_for(index) if sized else 100
        path = scratch / f"s{seed}.in"
        _generate(project, gen, template, seed, size, path)
        case = Case(id=f"s{seed}", input=path, seed=seed, size=size)
        record = _judge(project, solution, judge, case, scratch, judge_answers)
        record["size"] = size
        record["index"] = index
        if record["verdict"] == "AC":
            path.unlink(missing_ok=True)
            (scratch / f"s{seed}.out").unlink(missing_ok=True)
        return record

    def on_result(_index: int, record: dict) -> None:
        state["tested"] += 1
        if record["verdict"] != "AC":
            best = state["failure"]
            if best is None or record["index"] < best["index"]:
                state["failure"] = record
        progress("stress", tested=state["tested"], total=count if not time_budget else None,
                 elapsed=time.monotonic() - started, failed=state["failure"] is not None)

    def stop() -> bool:
        if state["failure"] is not None:
            return True
        return time_budget is not None and time.monotonic() - started >= time_budget

    try:
        indices = range(count) if time_budget is None else itertools.count()
        parallel_map(attempt, indices, jobs, on_result=on_result, stop=stop)
        result = {
            "kind": "stress",
            "created": now_iso(),
            "target": solution.name,
            "against": judge.reference.name if judge.reference else None,
            "mode": judge.mode if judge.mode != "none" else "crash-only",
            "sanitize": sanitize,
            "tested": state["tested"],
            "elapsed_s": round(time.monotonic() - started, 3),
            "found": state["failure"] is not None,
            "failure": None,
            "compliance": compliance_stamp(project, actor),
        }
        failure = state["failure"]
        if failure is None:
            return result
        if failure["verdict"] == "JE":
            # the harness is broken, not the solution; shrinking would be meaningless
            result["failure"] = {**_public(failure), "harness_error": True}
            return result

        seed, size = failure["seed"], failure["size"]
        data = (scratch / f"s{seed}.in").read_bytes()
        original_bytes = len(data)
        methods: list[str] = []
        tests = 0
        deadline = time.monotonic() + shrink_time

        def still_fails(candidate: bytes) -> bool:
            probe = scratch / f"probe-{os.getpid()}.in"
            probe.write_bytes(candidate)
            if validator is not None:
                if not execute(validator.argv, stdin=probe, timeout=30, cwd=project.root).ok:
                    return False
            case = Case(id="probe", input=probe)
            return _judge(project, solution, judge, case, scratch, judge_answers)["verdict"] == failure["verdict"]

        if shrink and sized and size > 1:
            progress("shrink", method="smaller sizes")
            found = _descend_sizes(
                project, gen, template, size, scratch, deadline,
                lambda case: _judge(project, solution, judge, case, scratch, judge_answers),
                failure["verdict"],
            )
            tests += found["tests"]
            if found["case"] is not None and simpler(found["data"], data):
                data = found["data"]
                seed, size = found["seed"], found["size"]
                failure = {**failure, **found["record"], "seed": seed, "size": size}
                methods.append("generator size")
        if shrink and validator is not None and failure["verdict"] != "TLE":
            progress("shrink", method="delta debugging")
            remaining = max(1.0, deadline - time.monotonic())
            smaller, stats = shrink_input(data, still_fails, time_budget=remaining)
            tests += stats["tests"]
            if simpler(smaller, data):
                data = smaller
                methods.append("delta debugging")

        result["failure"] = _save_counterexample(
            project, solution, judge, failure, seed, size, data, scratch, judge_answers,
            shrunk={
                "from_bytes": original_bytes,
                "to_bytes": len(data),
                "methods": methods,
                "tests": tests,
                "validator": validator is not None,
            },
            reproducible_by_seed="delta debugging" not in methods,
            template=template,
            generator=gen,
        )
        return result
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def _judge(project, solution, judge: Judge, case: Case, scratch: Path, answers: Path) -> dict:
    out = scratch / f"{case.id}.out"
    return judge_case(project, solution, _with_answers(judge, answers), case, scratch, out)


def _with_answers(judge: Judge, answers: Path) -> Judge:
    judge.answer_dir = answers
    return judge


def simpler(a: bytes, b: bytes) -> bool:
    """Shortlex order: shorter is simpler; at equal length, the one that sorts
    first (so `7` beats `9`). The usual order for comparing counterexamples."""
    return (len(a), a) < (len(b), b)


def _descend_sizes(project, gen, template, failing_size, scratch, deadline, judge_fn, verdict) -> dict:
    """Look for a failure at a smaller generator size than the one that failed.
    At the smallest size that fails at all, every seed is tried and the
    simplest failing input wins."""
    tests = 0
    best: dict | None = None
    for size in SIZE_LADDER:
        if size >= failing_size or best is not None:
            break
        for seed in range(1, SEEDS_PER_SIZE + 1):
            if time.monotonic() >= deadline:
                break
            path = scratch / f"d{size}-{seed}.in"
            try:
                _generate(project, gen, template, seed, size, path)
            except CaseError:
                continue
            case = Case(id=f"d{size}-{seed}", input=path, seed=seed, size=size)
            record = judge_fn(case)
            tests += 1
            data = path.read_bytes()
            if record["verdict"] == verdict and (best is None or simpler(data, best["data"])):
                best = {"case": case, "data": data, "seed": seed, "size": size, "record": record}
            path.unlink(missing_ok=True)
    return {**(best or {"case": None}), "tests": tests}


def _public(record: dict) -> dict:
    return {key: record.get(key) for key in ("seed", "size", "verdict", "detail", "wall_s", "rss_kb")}


def _preview(data: bytes) -> str | None:
    if len(data) > PREVIEW_BYTES:
        return None
    return data.decode("utf-8", "replace")


def _save_counterexample(
    project, solution, judge, failure, seed, size, data, scratch, answers, *,
    shrunk, reproducible_by_seed, template, generator,
) -> dict:
    """Re-run the final input once more and file everything needed to act on
    it in the Counterexample Vault."""
    entry_id, folder = new_entry(project)
    input_path = folder / "input.txt"
    input_path.write_bytes(data)
    case = Case(id="final", input=input_path, seed=seed, size=size)
    actual_path = folder / "actual.txt"
    record = judge_case(project, solution, _with_answers(judge, answers), case, scratch, actual_path)
    expected = None
    if judge.mode in ("diff", "checker") and (judge.reference is not None):
        try:
            answer = reference_answer(project, judge, case)
            expected = answer.read_bytes()
            (folder / "expected.txt").write_bytes(expected)
        except CaseError:
            expected = None
    actual = actual_path.read_bytes() if actual_path.is_file() else b""
    replay = (
        " ".join([generator.name, *fill_generator_args(template, seed, size)])
        if reproducible_by_seed else None
    )
    info = {
        "id": entry_id,
        "created": now_iso(),
        "status": "open",
        **_public({**failure, **record, "seed": seed, "size": size}),
        "classification": _classify(record if record["verdict"] != "AC" else failure),
        "target": solution.name,
        "source_hash": solution.source_hash,
        "build": {"compiler": solution.build.get("compiler"), "flags": solution.build.get("flags")},
        "against": judge.reference.name if judge.reference else None,
        "input_path": str(input_path.relative_to(project.root)),
        "input_bytes": len(data),
        "input": _preview(data),
        "expected": _preview(expected) if expected is not None else None,
        "actual": _preview(actual),
        "shrunk": shrunk,
        "flaky": record["verdict"] == "AC",
        "generator_command": replay,
        "replay": f"algoflight vault replay {entry_id}",
    }
    (folder / "info.json").write_text(json.dumps(info, indent=1) + "\n")
    return info


def _classify(record: dict) -> str:
    """A coarse failure class, for grouping: wrong-answer, crash, sanitizer,
    timeout, memory."""
    verdict, detail = record.get("verdict"), record.get("detail") or ""
    if verdict == "WA":
        return "wrong-answer"
    if verdict == "TLE":
        return "timeout"
    if verdict == "MLE":
        return "memory-limit"
    if "Sanitizer" in detail or "runtime error" in detail:
        return "sanitizer"
    if verdict == "RE":
        return "crash"
    return "other"


def replay(project: Project, ref: str, target: str | None = None, sanitize: bool = False,
           progress: Progress = _noop) -> dict:
    """Run a target on a preserved counterexample: does it still fail?"""
    from .vault import load_entry, vault_dir

    info = load_entry(project, ref)
    folder = vault_dir(project) / info["id"]
    name = target or info["target"]
    solution = build(project, name if name in project.targets else (target or project.solution),
                     "sanitize" if sanitize else "release", progress)
    judge = make_judge(project, progress, reference=info.get("against"))
    scratch = make_scratch(project)
    try:
        expected = folder / "expected.txt"
        case = Case(id=info["id"], input=folder / "input.txt",
                    answer=expected if expected.is_file() else None)
        record = judge_case(project, solution, judge, case, scratch)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    return {
        "id": info["id"],
        "target": solution.name,
        "verdict": record["verdict"],
        "detail": record["detail"],
        "still_fails": record["verdict"] != "AC",
        "original_verdict": info["verdict"],
    }
