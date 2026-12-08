"""A/B timing with the precautions that make the answer trustworthy.

* Commands are interleaved, in a fresh random order every round, so thermal
  drift and background load land on all of them equally.
* The comparison is a ratio of medians with a bootstrap confidence interval,
  plus a rank test. A difference is only called when the interval excludes 1
  *and* the effect is larger than `min_effect`.
* One command at a time, never in parallel.
"""

from __future__ import annotations

import os
import random
import shlex
import shutil
from pathlib import Path

from . import stats
from .api import Progress, _noop, build, compliance_stamp
from .config import Project, parse_seeds
from .errors import AlgoFlightError
from .evaluate import generate_case
from .provenance import machine_info, now_iso
from .runner import execute

TARGET_SECONDS = 3.0
MIN_RUNS, MAX_RUNS = 10, 100


def resolve_command(project: Project, spec: str, progress: Progress = _noop) -> tuple[str, list[str]]:
    """A bench subject is a declared target, a source file, or a shell-style
    command line. Returns (label, argv)."""
    spec = spec.strip()
    if spec in project.targets or (" " not in spec and _is_source(project, spec)):
        built = build(project, spec, progress=progress)
        return built.name if spec in project.targets else spec, built.argv
    argv = shlex.split(spec)
    if not argv:
        raise AlgoFlightError("empty bench command")
    if shutil.which(argv[0]) is None and not Path(argv[0]).exists():
        raise AlgoFlightError(f"bench: '{argv[0]}' is not a target, a source file, or a command")
    if not os.path.isabs(argv[0]) and Path(argv[0]).exists() and shutil.which(argv[0]) is None:
        argv[0] = str(Path(argv[0]).resolve())
    return spec, argv


def _is_source(project: Project, spec: str) -> bool:
    path = Path(spec)
    known = (".cpp", ".cc", ".cxx", ".c", ".py")
    return path.suffix in known and (path.is_file() or (project.root / path).is_file())


def bench(
    project: Project,
    specs: list[str],
    *,
    inputs: list[str] | None = None,
    seeds: str | None = None,
    runs: int | None = None,
    warmup: int = 1,
    timeout: float | None = None,
    min_effect: float = 0.01,
    shuffle_seed: int = 1,
    actor: str = "cli",
    progress: Progress = _noop,
) -> dict:
    if not specs:
        raise AlgoFlightError("bench needs at least one command or target")
    commands = [resolve_command(project, spec, progress) for spec in specs]
    labels = [label for label, _ in commands]
    if len(set(labels)) != len(labels):
        labels = [f"{label} #{index + 1}" for index, label in enumerate(labels)]

    input_paths: list[tuple[str, Path | None]] = []
    for raw in inputs or []:
        path = Path(raw)
        if not path.is_file():
            raise AlgoFlightError(f"bench: input file not found: {raw}")
        input_paths.append((path.name, path.resolve()))
    if seeds:
        if not project.generator:
            raise AlgoFlightError("bench --seeds needs a generator in [cases]")
        generator = build(project, project.generator, progress=progress)
        for seed in parse_seeds(seeds):
            case = generate_case(project, generator, project.generator_args, seed)
            input_paths.append((f"seed {seed}", case.input))
    if not input_paths:
        input_paths = [("(no input)", None)]

    samples: list[list[dict]] = [
        [{"wall": [], "cpu": [], "rss": []} for _ in input_paths] for _ in commands
    ]

    def one(ci: int, ii: int, record: bool) -> float:
        result = execute(commands[ci][1], stdin=input_paths[ii][1], timeout=timeout, cwd=None)
        if not result.ok:
            raise AlgoFlightError(
                f"bench: '{labels[ci]}' failed on {input_paths[ii][0]}: {result.describe()}"
                + (f"\n{result.stderr.strip()[-500:]}" if result.stderr.strip() else "")
            )
        if record:
            cell = samples[ci][ii]
            cell["wall"].append(result.wall_s)
            cell["cpu"].append(result.cpu_s)
            cell["rss"].append(result.rss_kb)
        return result.wall_s

    rng = random.Random(shuffle_seed)
    order = [(ci, ii) for ci in range(len(commands)) for ii in range(len(input_paths))]

    round_time = 0.0
    for index in range(max(1, warmup)):
        progress("bench", phase="warmup", done=index, total=max(1, warmup))
        round_time = sum(one(ci, ii, record=False) for ci, ii in order)
    if runs is None:
        estimate = int(TARGET_SECONDS * len(order) / max(round_time, 1e-6))
        runs = max(MIN_RUNS, min(MAX_RUNS, estimate))
    for index in range(runs):
        progress("bench", phase="measure", done=index, total=runs)
        rng.shuffle(order)
        for ci, ii in order:
            one(ci, ii, record=True)
    progress("bench", phase="measure", done=runs, total=runs)

    rows = []
    for ci, label in enumerate(labels):
        per_input = [stats.summarize(cell["wall"]) for cell in samples[ci]]
        walls = [value for cell in samples[ci] for value in cell["wall"]]
        single = len(input_paths) == 1
        rows.append({
            "label": label,
            "argv": commands[ci][1],
            "median": sum(summary["median"] for summary in per_input),
            "mean": sum(summary["mean"] for summary in per_input),
            "stdev": per_input[0]["stdev"] if single else None,
            "min": per_input[0]["min"] if single else None,
            "max": per_input[0]["max"] if single else None,
            "cv": max(summary["cv"] for summary in per_input),
            "cpu_median": sum(stats.median(cell["cpu"]) for cell in samples[ci]),
            "rss_max_kb": max(max(cell["rss"]) for cell in samples[ci]),
            "per_input": [
                {"input": input_paths[ii][0], **per_input[ii]} for ii in range(len(input_paths))
            ],
            "samples": walls if single else None,
        })

    comparisons = [
        _compare(labels[0], labels[ci], samples[0], samples[ci], min_effect)
        for ci in range(1, len(commands))
    ]
    noisy = [row["label"] for row in rows if row["cv"] > 0.10]
    return {
        "kind": "bench",
        "created": now_iso(),
        "runs": runs,
        "warmup": max(1, warmup),
        "inputs": [name for name, _ in input_paths],
        "min_effect": min_effect,
        "commands": rows,
        "comparisons": comparisons,
        "warnings": (
            [f"high run-to-run variation (over 10%) for: {', '.join(noisy)}. "
             "Close other programs or raise --runs; the confidence intervals already reflect it."]
            if noisy else []
        ),
        "machine": machine_info(),
        "compliance": compliance_stamp(project, actor),
    }


def _ratio(base_cells: list[list[float]], other_cells: list[list[float]]) -> float:
    """Geometric mean over inputs of median(other) / median(base)."""
    return stats.geomean([
        stats.median(other) / stats.median(base)
        for base, other in zip(base_cells, other_cells, strict=True)
    ])


def _compare(base_label, label, base, other, min_effect) -> dict:
    base_cells = [cell["wall"] for cell in base]
    other_cells = [cell["wall"] for cell in other]
    count = len(base_cells)

    def statistic(*drawn):
        return _ratio(list(drawn[:count]), list(drawn[count:]))

    ratio = _ratio(base_cells, other_cells)
    low, high = stats.bootstrap_ci(base_cells + other_cells, statistic)
    p = stats.mann_whitney_u(base_cells[0], other_cells[0])["p"] if count == 1 else None
    if high < 1 and ratio <= 1 - min_effect:
        verdict = "faster"
        summary = f"{label} is {1 / ratio:.2f}× faster than {base_label} [{1 / high:.2f}×, {1 / low:.2f}×]"
    elif low > 1 and ratio >= 1 + min_effect:
        verdict = "slower"
        summary = f"{label} is {ratio:.2f}× slower than {base_label} [{low:.2f}×, {high:.2f}×]"
    else:
        verdict = "no-difference"
        summary = (
            f"no measurable difference between {label} and {base_label} "
            f"(ratio {ratio:.3f}, 95% CI [{low:.3f}, {high:.3f}])"
        )
    return {
        "baseline": base_label,
        "candidate": label,
        "ratio": ratio,
        "ci": [low, high],
        "confidence": 0.95,
        "p_mann_whitney": p,
        "verdict": verdict,
        "summary": summary,
    }
