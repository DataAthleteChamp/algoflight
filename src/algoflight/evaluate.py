"""Cases, judging, and the evaluation fingerprint.

The contracts between AlgoFlight and user programs are small on purpose:

    generator   argv = generator_args with {seed} / {size} filled in; prints one input
    solution    reads the input on stdin, writes its answer to stdout
    scorer      `scorer <input> <output>`; prints the score; non-zero exit = invalid output
    checker     `checker <input> <output> [<answer>]` (testlib order); exit 0 = accepted
    validator   reads an input on stdin; exit 0 = well-formed

docs/protocols.md is the long form.
"""

from __future__ import annotations

import glob
import math
import os
import re
import shutil
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .build import Built, sha256_bytes, sha256_json
from .config import Project
from .errors import CaseError, ConfigError
from .runner import ExecResult, execute, parallel_map
from .stats import median, quantile

FULL_SIZE = 100
_NUMBER = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_SCORE_LABEL = re.compile(
    r"score\s*[=:]\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)", re.IGNORECASE
)
# The SUMMARY line is the most useful one (error kind plus location); fall back
# to the ERROR line, then to a UBSan "runtime error" line.
_SANITIZER_PATTERNS = (
    re.compile(r"SUMMARY: (\w+Sanitizer: [^\n]*)"),
    re.compile(r"ERROR: (\w+Sanitizer: [^\n]*)"),
    re.compile(r"([^\n]*runtime error: [^\n]*)"),
)


@dataclass
class Case:
    id: str
    input: Path
    answer: Path | None = None
    seed: int | None = None
    size: int | None = None


@dataclass
class Judge:
    mode: str
    objective: str
    time_limit: float
    memory_limit_kb: int | None = None
    float_tol: float | None = None
    scorer: Built | None = None
    checker: Built | None = None
    reference: Built | None = None
    answer_dir: Path | None = None  # where computed reference answers are cached

    def describe(self) -> dict:
        return {
            "mode": self.mode,
            "objective": self.objective,
            "time_limit": self.time_limit,
            "memory_limit_kb": self.memory_limit_kb,
            "float_tol": self.float_tol,
            "scorer": self.scorer.source_hash if self.scorer else None,
            "checker": self.checker.source_hash if self.checker else None,
            "reference": self.reference.source_hash if self.reference else None,
        }


# cases


def fill_generator_args(template: list[str], seed: int, size: int) -> list[str]:
    return [arg.replace("{seed}", str(seed)).replace("{size}", str(size)) for arg in template]


def generate_case(
    project: Project, generator: Built, template: list[str], seed: int, size: int = FULL_SIZE
) -> Case:
    """Produce (or fetch from cache) the input for one seed."""
    family = sha256_json([generator.source_hash, template])[:16]
    folder = project.store_dir / "cases" / family
    sized = any("{size}" in arg for arg in template)
    name = f"s{seed}-z{size}" if sized and size != FULL_SIZE else f"s{seed}"
    path = folder / f"{name}.in"
    if not path.is_file():
        folder.mkdir(parents=True, exist_ok=True)
        tmp = folder / f".{name}.{os.getpid()}.{id(path)}.tmp"
        argv = generator.argv + fill_generator_args(template, seed, size)
        result = execute(argv, stdout=tmp, timeout=120, cwd=project.root)
        if not result.ok:
            tmp.unlink(missing_ok=True)
            raise CaseError(
                f"generator '{generator.name}' failed for seed {seed}: {result.describe()}"
                + (f"\n{result.stderr.strip()}" if result.stderr.strip() else "")
            )
        os.replace(tmp, path)
    return Case(id=name, input=path, seed=seed, size=size)


def file_cases(project: Project, pattern: str, required: bool = True) -> list[Case]:
    paths = sorted(glob.glob(str(project.root / pattern), recursive=True))
    cases = []
    for raw in paths:
        path = Path(raw)
        if not path.is_file():
            continue
        answer = next(
            (c for ext in (".ans", ".out", ".a") if (c := path.with_suffix(ext)).is_file() and c != path),
            None,
        )
        cases.append(Case(id=path.stem, input=path, answer=answer))
    if not cases and required:
        raise ConfigError(f"no input files match '{pattern}'")
    ids = [case.id for case in cases]
    if len(set(ids)) != len(ids):
        for case in cases:
            case.id = str(case.input.relative_to(project.root))
    return cases


def cases_signature(cases: list[Case], generator: Built | None, template: list[str]) -> dict:
    seeds = [[case.seed, case.size] for case in cases if case.seed is not None]
    files = {
        case.id: sha256_bytes(case.input.read_bytes()) for case in cases if case.seed is None
    }
    return {
        "generator": generator.source_hash if generator and seeds else None,
        "generator_args": template if seeds else None,
        "seeds": seeds,
        "files": files,
    }


def eval_fingerprint(judge: Judge, signature: dict) -> str:
    """Two runs are comparable exactly when this matches: same cases, same
    judge programs, same limits. Changing the scorer changes the fingerprint,
    which is how a quietly edited evaluator gets noticed."""
    return sha256_json({"judge": judge.describe(), "cases": signature})[:16]


# judging

_ENV_ALLOWED = ("PATH", "LANG", "LC_ALL", "LC_CTYPE", "TZ", "TMPDIR", "ASAN_OPTIONS", "UBSAN_OPTIONS")


def candidate_env(project: Project) -> dict[str, str]:
    """The environment a candidate program sees: a short allowlist, so tokens
    and keys exported in the shell never reach code under test."""
    names = (*_ENV_ALLOWED, *project.env_passthrough)
    return {name: os.environ[name] for name in names if name in os.environ}


def candidate_cwd(project: Project, solution: Built, scratch: Path) -> Path:
    """Compiled and single-file targets run in a throwaway directory; custom
    commands may rely on project-relative paths and run in the project root."""
    if solution.build.get("kind") in ("compiled", "python"):
        return scratch
    return project.root


def tokens_equal(actual: bytes, expected: bytes, tol: float | None = None) -> tuple[bool, str]:
    got, want = actual.split(), expected.split()
    for index, (g, w) in enumerate(zip(got, want, strict=False)):
        if g == w:
            continue
        if tol is not None:
            try:
                a, b = float(g), float(w)
                if math.isfinite(a) and abs(a - b) <= tol * max(1.0, abs(b)):
                    continue
            except ValueError:
                pass
        return False, (
            f"token {index + 1}: got '{_clip(g)}', expected '{_clip(w)}'"
        )
    if len(got) != len(want):
        return False, f"got {len(got)} tokens, expected {len(want)}"
    return True, ""


def _clip(token: bytes, limit: int = 40) -> str:
    text = token.decode("utf-8", "replace")
    return text if len(text) <= limit else text[: limit - 1] + "…"


def parse_score(stdout: str, stderr: str = "") -> float | None:
    """The score a scorer reported: a `Score = X` label anywhere, else the last
    number on its last non-empty line of stdout."""
    for stream in (stdout, stderr):
        labelled = _SCORE_LABEL.findall(stream)
        if labelled:
            return _finite(labelled[-1])
    lines = [line for line in stdout.splitlines() if line.strip()]
    if lines:
        numbers = _NUMBER.findall(lines[-1])
        if numbers:
            return _finite(numbers[-1])
    return None


def _finite(text: str) -> float | None:
    try:
        value = float(text)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def _first_line(text: str, limit: int = 200) -> str:
    for line in text.splitlines():
        if line.strip():
            return line.strip()[:limit]
    return ""


def failure_detail(result: ExecResult) -> str:
    for pattern in _SANITIZER_PATTERNS:
        found = pattern.search(result.stderr)
        if found:
            return f"{result.describe()}: {found.group(1).strip()[:200]}"
    tail = _first_line("\n".join(reversed(result.stderr.splitlines())))
    return f"{result.describe()}" + (f": {tail}" if tail else "")


def reference_answer(project: Project, judge: Judge, case: Case) -> Path:
    if case.answer is not None:
        return case.answer
    if judge.reference is None:
        raise CaseError(f"case {case.id}: no answer file and no reference solution configured")
    key = sha256_json([sha256_bytes(case.input.read_bytes()), judge.reference.source_hash])[:24]
    folder = judge.answer_dir or project.store_dir / "cases" / "answers"
    path = folder / f"{key}.ans"
    if not path.is_file():
        folder.mkdir(parents=True, exist_ok=True)
        tmp = folder / f".{key}.{os.getpid()}.{id(case)}.tmp"
        result = execute(
            judge.reference.argv,
            stdin=case.input,
            stdout=tmp,
            timeout=max(30.0, judge.time_limit * 20),
            cwd=project.root,
        )
        if not result.ok:
            tmp.unlink(missing_ok=True)
            raise CaseError(
                f"reference '{judge.reference.name}' failed on case {case.id}: {failure_detail(result)}"
            )
        os.replace(tmp, path)
    return path


def judge_case(
    project: Project,
    solution: Built,
    judge: Judge,
    case: Case,
    scratch: Path,
    output_path: Path | None = None,
) -> dict:
    """Run the solution on one case and judge the output."""
    out = output_path or scratch / f"{_safe(case.id)}.{id(case)}.out"
    hard_limit = judge.time_limit * 1.25 + 0.25
    result = execute(
        solution.argv,
        stdin=case.input,
        stdout=out,
        timeout=hard_limit,
        cwd=candidate_cwd(project, solution, scratch),
        env=candidate_env(project),
    )
    record = {
        "case": case.id,
        "seed": case.seed,
        "verdict": "AC",
        "score": None,
        "wall_s": round(result.wall_s, 6),
        "cpu_s": round(result.cpu_s, 6),
        "rss_kb": result.rss_kb,
        "detail": None,
    }

    def fail(verdict: str, detail: str) -> dict:
        record["verdict"] = verdict
        record["detail"] = detail or None
        return record

    if result.status == "timeout":
        return fail("TLE", f"still running at {result.wall_s:.2f}s, limit {judge.time_limit:g}s: stopped")
    if result.ok and result.wall_s > judge.time_limit:
        return fail("TLE", f"finished in {result.wall_s:.2f}s, limit {judge.time_limit:g}s")
    if not result.ok:
        return fail("RE", failure_detail(result))
    if judge.memory_limit_kb and result.rss_kb > judge.memory_limit_kb:
        return fail("MLE", f"{result.rss_kb // 1024} MB > {judge.memory_limit_kb // 1024} MB limit")

    try:
        if judge.mode == "score":
            return _judge_score(project, judge, case, out, scratch, record, fail)
        if judge.mode == "diff":
            answer = reference_answer(project, judge, case)
            same, detail = tokens_equal(out.read_bytes(), answer.read_bytes(), judge.float_tol)
            return record if same else fail("WA", detail)
        if judge.mode == "checker":
            return _judge_checker(project, judge, case, out, scratch, record, fail)
    except CaseError as exc:
        return fail("JE", str(exc))
    return record


def _judge_score(project, judge, case, out, scratch, record, fail) -> dict:
    if judge.scorer is None:
        raise ConfigError("judge mode 'score' needs a `scorer` target")
    report = scratch / f"{_safe(case.id)}.{id(case)}.score"
    result = execute(
        judge.scorer.argv + [str(case.input), str(out)],
        stdout=report,
        timeout=max(30.0, judge.time_limit * 10),
        cwd=project.root,
    )
    text = report.read_text(errors="replace") if report.is_file() else ""
    if result.status in ("timeout", "signal", "spawn_error"):
        return fail("JE", f"scorer {result.describe()}")
    if result.status == "nonzero":
        return fail("WA", _first_line(result.stderr) or _first_line(text) or "scorer rejected the output")
    score = parse_score(text, result.stderr)
    if score is None:
        return fail("JE", "scorer printed no score")
    record["score"] = score
    return record


def _judge_checker(project, judge, case, out, scratch, record, fail) -> dict:
    if judge.checker is None:
        raise ConfigError("judge mode 'checker' needs a `checker` target")
    argv = judge.checker.argv + [str(case.input), str(out)]
    if case.answer is not None or judge.reference is not None:
        argv.append(str(reference_answer(project, judge, case)))
    report = scratch / f"{_safe(case.id)}.{id(case)}.check"
    result = execute(argv, stdout=report, timeout=max(30.0, judge.time_limit * 10), cwd=project.root)
    if result.status in ("timeout", "signal", "spawn_error"):
        return fail("JE", f"checker {result.describe()}")
    if result.status == "nonzero":
        text = report.read_text(errors="replace") if report.is_file() else ""
        return fail("WA", _first_line(result.stderr) or _first_line(text) or "checker rejected the output")
    return record


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", name)[-80:]


def make_scratch(project: Project) -> Path:
    base = project.store_dir / "tmp"
    base.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix="eval-", dir=base))


def warm_up(project: Project, solution: Built, cases: list[Case], scratch: Path) -> None:
    """Run the solution once, briefly, and throw the result away.

    The first execution of a freshly built binary pays one-off operating
    system costs (code-signature checks on macOS, a cold page cache) that can
    exceed 100 ms. Without this, whichever case happens to run first would be
    charged for them."""
    if cases:
        execute(
            solution.argv,
            stdin=cases[0].input,
            timeout=0.5,
            cwd=candidate_cwd(project, solution, scratch),
            env=candidate_env(project),
        )


def evaluate(
    project: Project,
    solution: Built,
    judge: Judge,
    cases: list[Case],
    jobs: int,
    on_result: Callable[[dict], None] | None = None,
) -> list[dict]:
    scratch = make_scratch(project)
    try:
        warm_up(project, solution, cases, scratch)
        done = parallel_map(
            lambda case: judge_case(project, solution, judge, case, scratch),
            cases,
            jobs,
            on_result=(lambda _case, record: on_result(record)) if on_result else None,
        )
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    return [record for _, record in done]


def summarize_results(results: list[dict]) -> dict:
    verdicts: dict[str, int] = {}
    for record in results:
        verdicts[record["verdict"]] = verdicts.get(record["verdict"], 0) + 1
    scores = [record["score"] for record in results if record["score"] is not None]
    walls = [record["wall_s"] for record in results]
    summary = {
        "cases": len(results),
        "verdicts": verdicts,
        "failed": len(results) - verdicts.get("AC", 0),
        "scored": len(scores),
        "score_mean": (math.fsum(scores) / len(scores)) if scores else None,
        "score_total": math.fsum(scores) if scores else None,
        "score_min": min(scores) if scores else None,
        "score_max": max(scores) if scores else None,
        "wall_max": max(walls) if walls else 0.0,
        "wall_mean": (math.fsum(walls) / len(walls)) if walls else 0.0,
        "wall_median": median(walls) if walls else 0.0,
        # a 95th percentile of fewer than 20 samples is just the maximum
        "wall_p95": quantile(walls, 0.95) if len(walls) >= 20 else None,
        "cpu_mean": (math.fsum(r["cpu_s"] for r in results) / len(results)) if results else 0.0,
        "rss_max_kb": max((r["rss_kb"] for r in results), default=0),
    }
    return summary
