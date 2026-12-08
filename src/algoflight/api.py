"""The operations behind the CLI and the dashboard.

Every function takes a `Project` and returns a plain dict that is safe to dump
as JSON. Rendering for humans lives in render.py; nothing here prints.
"""

from __future__ import annotations

import difflib
import os
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import __version__
from .build import Built, build_target
from .compare import compare_records
from .config import Project, Target, parse_seeds
from .errors import AlgoFlightError, ConfigError, StoreError
from .evaluate import (
    FULL_SIZE,
    Case,
    Judge,
    cases_signature,
    eval_fingerprint,
    evaluate,
    file_cases,
    generate_case,
    summarize_results,
)
from .provenance import detected_agent, git_info, machine_info, now_iso
from .runner import parallel_map
from .store import SCHEMA, Store, best_run

Progress = Callable[..., None]
DEFAULT_SEEDS = "1-20"
DIFF_LIMIT = 30_000


def _noop(*_args, **_kwargs) -> None:
    pass


@dataclass
class Prepared:
    solution: Built
    judge: Judge
    cases: list[Case]
    generator: Built | None
    signature: dict
    fingerprint: str


def build(project: Project, ref: str, variant: str = "release", progress: Progress = _noop) -> Built:
    built = build_target(project, project.target(ref), variant)
    progress("build", name=built.name, cached=built.cached, variant=variant)
    return built


def make_judge(
    project: Project,
    progress: Progress = _noop,
    time_limit: float | None = None,
    reference: str | None = None,
) -> Judge:
    """Build the judge programs the project's mode needs."""
    mode = project.effective_mode()
    if reference is not None:
        mode = "checker" if project.checker else "diff"
    judge = Judge(
        mode=mode,
        objective=project.objective if mode == "score" else "none",
        time_limit=time_limit if time_limit is not None else project.time_limit,
        memory_limit_kb=int(project.memory_limit_mb * 1024) if project.memory_limit_mb else None,
        float_tol=project.float_tol,
    )
    if mode == "score":
        if not project.scorer:
            raise ConfigError("judge mode 'score' needs `scorer` in [judge]")
        judge.scorer = build(project, project.scorer, progress=progress)
    if mode == "checker":
        if not project.checker:
            raise ConfigError("judge mode 'checker' needs `checker` in [judge]")
        judge.checker = build(project, project.checker, progress=progress)
    ref = reference or project.reference
    if mode in ("diff", "checker") and ref:
        judge.reference = build(project, ref, progress=progress)
    return judge


def gather_cases(
    project: Project,
    seeds: str | None,
    files: str | None,
    jobs: int,
    progress: Progress = _noop,
) -> tuple[list[Case], Built | None]:
    explicit = seeds is not None or files is not None
    seed_spec = seeds if explicit else project.seeds
    file_spec = files if explicit else project.files
    cases: list[Case] = []
    generator = None
    if file_spec:
        cases.extend(file_cases(project, file_spec, required=explicit or seed_spec is None))
    if seed_spec is None and not file_spec and project.generator:
        seed_spec = DEFAULT_SEEDS
    if seed_spec is not None:
        if not project.generator:
            raise ConfigError("seeds need a generator: set `generator` in [cases]")
        generator = build(project, project.generator, progress=progress)
        seed_list = parse_seeds(seed_spec)
        done = {"n": 0}

        def make(seed: int) -> Case:
            return generate_case(project, generator, project.generator_args, seed)

        def tick(_seed, _case) -> None:
            done["n"] += 1
            progress("generate", done=done["n"], total=len(seed_list))

        cases.extend(case for _, case in parallel_map(make, seed_list, jobs, on_result=tick))
    if not cases:
        raise ConfigError(
            "no test cases: set `seeds` (with a `generator`) or `files` in [cases], "
            "or pass --seeds / --files"
        )
    return cases, generator


def prepare(
    project: Project,
    target: str | None = None,
    *,
    variant: str = "release",
    seeds: str | None = None,
    files: str | None = None,
    time_limit: float | None = None,
    jobs: int = 1,
    progress: Progress = _noop,
) -> Prepared:
    ref = target or project.solution
    if target is None and ref not in project.targets:
        raise ConfigError(
            f"nothing to run: no '{ref}' target. Pass a source file, or create "
            "algoflight.toml with `algoflight init`"
        )
    solution = build(project, ref, variant, progress)
    judge = make_judge(project, progress, time_limit)
    cases, generator = gather_cases(project, seeds, files, jobs, progress)
    signature = cases_signature(cases, generator, project.generator_args)
    return Prepared(solution, judge, cases, generator, signature, eval_fingerprint(judge, signature))


def compliance_stamp(project: Project, actor: str = "cli") -> dict:
    return {
        "ai_assistance": project.ai_policy(),
        "contest": project.compliance.get("contest") or None,
        "actor": actor,
        "agent_env": detected_agent(),
    }


def _measure(project, prepared: Prepared, jobs: int, progress: Progress) -> list[dict]:
    total = len(prepared.cases)
    done = {"n": 0}

    def tick(record: dict) -> None:
        done["n"] += 1
        progress("case", record=record, done=done["n"], total=total)

    progress("evaluate", total=total, jobs=jobs)
    return evaluate(project, prepared.solution, prepared.judge, prepared.cases, jobs, tick)


def _record(project, prepared: Prepared, results: list[dict], jobs: int, variant: str) -> dict:
    return {
        "schema": SCHEMA,
        "id": None,
        "kind": "experiment",
        "created": now_iso(),
        "algoflight": __version__,
        "project": project.name,
        "target": prepared.solution.name,
        "variant": variant,
        "jobs": jobs,
        "source": {
            "hash": prepared.solution.source_hash,
            "entry": prepared.solution.entry,
            "files": prepared.solution.files,
        },
        "build": prepared.solution.build,
        "eval": {
            "fingerprint": prepared.fingerprint,
            "objective": prepared.judge.objective,
            "judge": prepared.judge.describe(),
            "cases": prepared.signature,
        },
        "git": git_info(project.root),
        "machine": machine_info(),
        "compliance": compliance_stamp(project),
        "summary": summarize_results(results),
        "cases": results,
    }


def test(
    project: Project,
    target: str | None = None,
    *,
    seeds: str | None = None,
    files: str | None = None,
    jobs: int | None = None,
    time_limit: float | None = None,
    sanitize: bool = False,
    progress: Progress = _noop,
) -> dict:
    """Run a solution over the project's cases and judge it. Nothing is
    recorded: this is the quick inner loop."""
    jobs = jobs or project.default_jobs()
    variant = "sanitize" if sanitize else "release"
    prepared = prepare(
        project, target, variant=variant, seeds=seeds, files=files,
        time_limit=time_limit, jobs=jobs, progress=progress,
    )
    results = _measure(project, prepared, jobs, progress)
    record = _record(project, prepared, results, jobs, variant)
    record["kind"] = "test"
    return record


# experiments


def evaluate_experiment(
    project: Project,
    target: str | None = None,
    *,
    hypothesis: str | None = None,
    tag: str | None = None,
    jobs: int | None = None,
    usage: dict | None = None,
    decide: bool | None = None,
    progress: Progress = _noop,
) -> dict:
    """Measure a candidate on the project's evaluation, record it as an
    immutable experiment, and let the quality gates decide its fate."""
    from .gates import run_gates  # gates import api helpers

    jobs = jobs or project.default_jobs()
    store = Store(project.root)
    state = store.state()
    consumed = hypothesis is None and state["next"] is not None
    hypothesis = hypothesis or state["next"]

    prepared = prepare(project, target, jobs=jobs, progress=progress)
    results = _measure(project, prepared, jobs, progress)
    record = _record(project, prepared, results, jobs, "release")
    champion = store.load_run(state["champion"]) if state["champion"] else None
    record["parent"] = champion["id"] if champion else None
    record["hypothesis"] = hypothesis
    record["tag"] = tag
    record["usage"] = usage  # provider-reported token usage, or None: never estimated
    record["source"]["diff"] = _source_diff(project, store, champion, prepared.solution)

    comparison = compare_records(champion, record, project.gate_alpha) if champion else None
    gates = run_gates(project, store, record, champion, comparison, prepared, jobs, progress)
    record["gates"] = gates["public"]
    if gates.get("holdout") is not None:
        record["holdout"] = gates["holdout"]
    if comparison is not None:
        record["vs_parent"] = {
            key: comparison[key]
            for key in ("a", "verdict", "summary", "mean_change", "ci", "p_wilcoxon",
                        "wins", "losses", "ties", "fixed", "broken", "time_ratio", "comparable")
        }

    _snapshot_sources(project, store, prepared.solution)
    run_id = store.save_run(record, consumed_hypothesis=consumed)
    auto = project.gate_auto if decide is None else decide
    decision = gates["public"]["decision"]
    reason = gates["public"]["reason"]
    if auto and decision == "promote":
        store.append_event("promoted", id=run_id, reason=reason, by="gates")
    elif auto and decision == "reject":
        store.append_event("rejected", id=run_id, reason=reason, by="gates")
    else:
        store.append_event("held", id=run_id, reason=reason, by="gates")

    record = dict(record)
    if comparison is not None:
        comparison["b"] = run_id
        comparison["role"] = "champion"
    record["comparison"] = comparison
    record["status"] = store.state()["decisions"].get(run_id, {}).get("status")
    record["champion"] = store.champion()
    return record


def _snapshot_sources(project: Project, store: Store, built: Built) -> None:
    for rel, digest in built.files.items():
        if digest == "missing":
            continue
        path = Path(rel) if os.path.isabs(rel) else project.root / rel
        try:
            store.put_object(path.read_bytes())
        except OSError:
            pass


def _source_diff(project: Project, store: Store, parent: dict | None, built: Built) -> dict | None:
    """Unified diff of the candidate's entry file against the parent's."""
    if parent is None or not built.entry:
        return None
    old_entry = parent.get("source", {}).get("entry")
    old_digest = parent.get("source", {}).get("files", {}).get(old_entry or "")
    try:
        old = store.get_object(old_digest).decode("utf-8", "replace") if old_digest else ""
        new_path = Path(built.entry) if os.path.isabs(built.entry) else project.root / built.entry
        new = new_path.read_text(encoding="utf-8", errors="replace")
    except (StoreError, OSError):
        return None
    lines = list(difflib.unified_diff(
        old.splitlines(), new.splitlines(), old_entry or "(none)", built.entry, lineterm="", n=2,
    ))
    added = sum(1 for line in lines if line.startswith("+") and not line.startswith("+++"))
    removed = sum(1 for line in lines if line.startswith("-") and not line.startswith("---"))
    text = "\n".join(lines)
    return {
        "against": parent["id"],
        "added": added,
        "removed": removed,
        "truncated": len(text) > DIFF_LIMIT,
        "text": text[:DIFF_LIMIT],
    }


def decide(project: Project, ref: str, accept: bool, reason: str | None = None) -> dict:
    """A person overrides or settles a decision. Promotion still cannot skip a
    failed deterministic check: an experiment with failing cases stays out."""
    store = Store(project.root)
    run_id = store.resolve(ref)
    record = store.load_run(run_id)
    if accept:
        failed = record.get("summary", {}).get("failed", 0)
        if failed:
            raise AlgoFlightError(
                f"{run_id} failed {failed} case(s); a failed correctness gate cannot be overridden. "
                "Fix the failures and evaluate again."
            )
        store.append_event("promoted", id=run_id, reason=reason or "accepted manually", by="user")
    else:
        store.append_event("rejected", id=run_id, reason=reason or "rejected manually", by="user")
    return {"id": run_id, "status": "accepted" if accept else "rejected", "champion": store.champion()}


def set_hypothesis(project: Project, text: str) -> dict:
    """`experiment new`: state what the next experiment is meant to show,
    before any code is measured."""
    text = " ".join(text.split())
    if not text:
        raise AlgoFlightError("a hypothesis needs words: say what you expect to improve, and why")
    store = Store(project.root)
    store.append_event("hypothesis", text=text)
    return {"next": text, "champion": store.champion()}


def list_experiments(project: Project, limit: int | None = None) -> dict:
    store = Store(project.root)
    runs = store.load_all()
    state = store.state()
    best = best_run(runs, runs[-1]) if runs else None
    rows = []
    for run in runs:
        summary = run.get("summary", {})
        git = run.get("git") or {}
        decision = state["decisions"].get(run["id"], {})
        vs = run.get("vs_parent") or {}
        rows.append({
            "id": run["id"],
            "parent": run.get("parent"),
            "created": run.get("created"),
            "target": run.get("target"),
            "hypothesis": run.get("hypothesis"),
            "tag": run.get("tag"),
            "status": decision.get("status", "pending"),
            "reason": decision.get("reason"),
            "decided_by": decision.get("by"),
            "cases": summary.get("cases"),
            "failed": summary.get("failed"),
            "score_mean": summary.get("score_mean"),
            "change_vs_parent": vs.get("mean_change"),
            "wall_max": summary.get("wall_max"),
            "wall_median": summary.get("wall_median"),
            "rss_max_kb": summary.get("rss_max_kb"),
            "fingerprint": run.get("eval", {}).get("fingerprint"),
            "objective": run.get("eval", {}).get("objective"),
            "commit": (git.get("commit") or "")[:7] or None,
            "dirty": git.get("dirty"),
            "source": run.get("source", {}).get("hash", "")[:8],
            "usage": run.get("usage"),
            "champion": run["id"] == state["champion"],
            "best": best is not None and run["id"] == best["id"],
            "reproduce": run.get("reproduce"),
        })
    if limit:
        rows = rows[-limit:]
    return {
        "project": project.name,
        "champion": state["champion"],
        "next": state["next"],
        "integrity": store.verify(),
        "experiments": rows,
    }


def show(project: Project, ref: str = "last") -> dict:
    store = Store(project.root)
    record = store.load_run(store.resolve(ref))
    decision = store.state()["decisions"].get(record["id"], {})
    record["status"] = decision.get("status", "pending")
    record["decision"] = decision or None
    return record


def compare(project: Project, a: str | None = None, b: str = "last") -> dict:
    """Compare experiment `b` against `a`. With no `a`: the champion, or if
    `b` is the champion, the experiment before it."""
    store = Store(project.root)
    b_id = store.resolve(b)
    if a is None:
        champion = store.champion()
        if champion and champion != b_id:
            a_id = champion
        else:
            ids = store.run_ids()
            index = ids.index(b_id)
            if index == 0:
                raise StoreError("nothing to compare against: only one experiment recorded")
            a_id = ids[index - 1]
    else:
        a_id = store.resolve(a)
    return compare_records(store.load_run(a_id), store.load_run(b_id), project.gate_alpha)


def reproduce(
    project: Project, ref: str = "last", *, jobs: int | None = None, progress: Progress = _noop
) -> dict:
    """Rebuild a recorded experiment from its source snapshot and check that
    the same evaluation gives the same verdicts and scores."""
    store = Store(project.root)
    original = store.load_run(store.resolve(ref))
    run_id = original["id"]
    recorded_build = original.get("build", {})
    kind = recorded_build.get("kind")
    files: dict[str, str] = original.get("source", {}).get("files", {})

    workdir = project.store_dir / "repro" / run_id
    shutil.rmtree(workdir, ignore_errors=True)
    notes: list[str] = []
    try:
        if kind in ("compiled", "python"):
            entry = original.get("source", {}).get("entry")
            if not entry or os.path.isabs(entry) or entry not in files:
                raise AlgoFlightError(f"{run_id} has no in-project source snapshot to rebuild")
            for rel, digest in files.items():
                if os.path.isabs(rel) or digest == "missing":
                    notes.append(f"{rel} lies outside the project and was used in place")
                    continue
                destination = workdir / rel
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(store.get_object(digest))
            target = Target(
                name=original["target"],
                source=str((workdir / entry).relative_to(project.root)),
                flags=recorded_build.get("flags"),
                cxx=recorded_build.get("compiler_cmd"),
            )
            solution = build_target(project, target, "release")
        else:
            solution = build_target(project, project.target(original["target"]), "release")
            if solution.source_hash != original["source"]["hash"]:
                raise AlgoFlightError(
                    f"{run_id} used a custom-built target whose sources have changed since; "
                    "check out the recorded commit to reproduce it"
                )
        progress("build", name=solution.name, cached=solution.cached, variant="snapshot")
        compiler_changed = (
            kind == "compiled" and solution.build.get("compiler") != recorded_build.get("compiler")
        )

        recorded_eval = original["eval"]
        use_jobs = jobs or original.get("jobs") or 1
        judge = make_judge(project, progress, recorded_eval["judge"].get("time_limit"))
        cases, generator = _recorded_cases(project, original, use_jobs, progress)
        signature = cases_signature(cases, generator, project.generator_args)
        evaluation_changed = eval_fingerprint(judge, signature) != recorded_eval["fingerprint"]

        done = {"n": 0}

        def tick(record: dict) -> None:
            done["n"] += 1
            progress("case", record=record, done=done["n"], total=len(cases))

        progress("evaluate", total=len(cases), jobs=use_jobs)
        results = evaluate(project, solution, judge, cases, use_jobs, tick)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    before = {record["case"]: record for record in original["cases"]}
    mismatches = []
    matched = 0
    for record in results:
        old = before.get(record["case"])
        if old is None:
            continue
        if old["verdict"] == record["verdict"] and old["score"] == record["score"]:
            matched += 1
        else:
            mismatches.append({
                "case": record["case"],
                "recorded": {"verdict": old["verdict"], "score": old["score"]},
                "now": {"verdict": record["verdict"], "score": record["score"]},
            })
    old_wall = sum(record["wall_s"] for record in original["cases"])
    new_wall = sum(record["wall_s"] for record in results)
    return {
        "experiment": run_id,
        "reproduced": not mismatches and not evaluation_changed,
        "cases": len(results),
        "matched": matched,
        "mismatches": mismatches[:20],
        "mismatch_count": len(mismatches),
        "time_ratio": (new_wall / old_wall) if old_wall > 0 else None,
        "compiler_changed": compiler_changed,
        "evaluation_changed": evaluation_changed,
        "same_machine": original.get("machine") == machine_info(),
        "notes": notes,
    }


def _recorded_cases(
    project: Project, original: dict, jobs: int, progress: Progress
) -> tuple[list[Case], Built | None]:
    signature = original["eval"]["cases"]
    cases: list[Case] = []
    generator = None
    if signature.get("files"):
        if not project.files:
            raise AlgoFlightError("the experiment used input files but [cases] files is no longer set")
        wanted = set(signature["files"])
        cases.extend(case for case in file_cases(project, project.files) if case.id in wanted)
    if signature.get("seeds"):
        if not project.generator:
            raise AlgoFlightError("the experiment used generated cases but no generator is configured")
        generator = build(project, project.generator, progress=progress)
        pairs = [(seed, size or FULL_SIZE) for seed, size in signature["seeds"]]
        made = parallel_map(
            lambda pair: generate_case(project, generator, project.generator_args, pair[0], pair[1]),
            pairs,
            jobs,
        )
        cases.extend(case for _, case in made)
    return cases, generator
