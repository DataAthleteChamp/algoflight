"""Sampling profiles without leaving the terminal.

AlgoFlight does not implement a profiler. It drives the one the platform
already has (`sample` on macOS, `perf` on Linux), folds the result into the
standard "collapsed stacks" form, and renders a self-contained flame graph.
The `.folded` file it writes works with any other flame graph tool.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from importlib import resources
from pathlib import Path

from .api import Progress, _noop, build
from .config import Project
from .errors import AlgoFlightError
from .evaluate import generate_case
from .provenance import now_iso

Folded = Counter  # tuple[str, ...] (root first) -> samples

_SAMPLE_ROW = re.compile(r"^([ +!:|]*)(\d+) (.*)$")
_SAMPLE_FRAME = re.compile(r"^(.+?)\s+\(in ([^)]+)\)")
_PERF_FRAME = re.compile(r"^\s*[0-9a-fA-F]+\s+(.*?)(?:\s+\(([^()]*)\))?\s*$")


def parse_sample_output(text: str) -> Folded:
    """Fold the "Call graph" section of macOS `sample` output."""
    folded: Folded = Counter()
    stack: list[list] = []  # [column, name or None, count, samples seen in children]

    def close(node: list) -> None:
        own = node[2] - node[3]
        if own > 0:
            path = tuple(frame[1] for frame in stack if frame[1] is not None)
            if path:
                folded[path] += own

    in_graph = False
    for line in text.splitlines():
        if not in_graph:
            in_graph = line.startswith("Call graph:")
            continue
        match = _SAMPLE_ROW.match(line)
        if not line.strip() or match is None:
            break
        column, count, rest = len(match.group(1)), int(match.group(2)), match.group(3)
        while stack and stack[-1][0] >= column:
            close(stack[-1])
            stack.pop()
        frame = _SAMPLE_FRAME.match(rest)
        if frame is None:
            name = None  # a thread header row
        else:
            name = frame.group(1).strip()
            if name == "???":
                name = f"[{frame.group(2)}]"
        if stack:
            stack[-1][3] += count
        stack.append([column, name, count, 0])
    while stack:
        close(stack[-1])
        stack.pop()
    return folded


def parse_perf_script(text: str) -> Folded:
    """Fold `perf script` output (one block per sample, leaf frame first)."""
    folded: Folded = Counter()
    frames: list[str] = []

    def flush() -> None:
        if frames:
            folded[tuple(reversed(frames))] += 1
            frames.clear()

    for line in text.splitlines():
        if not line.strip():
            flush()
            continue
        if not line[0].isspace():
            flush()  # a new sample header
            continue
        match = _PERF_FRAME.match(line)
        if match is None:
            continue
        name = re.sub(r"\+0x[0-9a-fA-F]+$", "", match.group(1)).strip()
        if name in ("[unknown]", ""):
            dso = (match.group(2) or "unknown").rsplit("/", 1)[-1]
            name = f"[{dso}]"
        frames.append(name)
    flush()
    return folded


def tidy(folded: Folded, entry: str = "main") -> Folded:
    """Merge adjacent repeats of a frame, and when the program's `main` is
    visible, root every stack there and drop loader noise that never reached it."""
    has_entry = any(entry in path for path in folded)
    cleaned: Folded = Counter()
    for path, count in folded.items():
        if has_entry:
            if entry not in path:
                continue
            path = path[path.index(entry):]
        merged = [frame for i, frame in enumerate(path) if i == 0 or frame != path[i - 1]]
        cleaned[tuple(merged)] += count
    return cleaned


def top_functions(folded: Folded, limit: int = 15) -> dict:
    total = sum(folded.values())
    own: Counter = Counter()
    inclusive: Counter = Counter()
    for path, count in folded.items():
        own[path[-1]] += count
        for name in set(path):
            inclusive[name] += count

    def table(counter: Counter) -> list[dict]:
        return [
            {"function": name, "samples": count, "percent": 100 * count / total}
            for name, count in counter.most_common(limit)
        ]

    return {"samples": total, "self": table(own), "total": table(inclusive)}


def to_tree(folded: Folded) -> dict:
    root = {"n": "all", "v": 0, "c": {}}
    for path, count in folded.items():
        node = root
        node["v"] += count
        for name in path:
            node = node["c"].setdefault(name, {"n": name, "v": 0, "c": {}})
            node["v"] += count

    def finish(node: dict) -> dict:
        children = sorted(node["c"].values(), key=lambda child: -child["v"])
        return {"n": node["n"], "v": node["v"], "c": [finish(child) for child in children]}

    return finish(root)


def write_folded(folded: Folded, path: Path) -> None:
    lines = [f"{';'.join(stack)} {count}" for stack, count in sorted(folded.items())]
    path.write_text("\n".join(lines) + "\n")


def render_flamegraph(folded: Folded, title: str, subtitle: str) -> str:
    template = resources.files("algoflight").joinpath("templates/flame.html").read_text("utf-8")
    payload = json.dumps({"title": title, "subtitle": subtitle, "tree": to_tree(folded)})
    return template.replace("/*__DATA__*/null", payload.replace("</", "<\\/"))


def available_profiler() -> str | None:
    if sys.platform == "darwin" and shutil.which("sample"):
        return "sample"
    if sys.platform.startswith("linux") and shutil.which("perf"):
        return "perf"
    return None


def profile(
    project: Project,
    target: str | None = None,
    *,
    input: str | None = None,
    seed: int | None = None,
    duration: float = 30.0,
    progress: Progress = _noop,
) -> dict:
    tool = available_profiler()
    if tool is None:
        raise AlgoFlightError(
            "no supported profiler found: needs `sample` (macOS, ships with the system) "
            "or `perf` (Linux, package linux-tools / perf)"
        )
    built = build(project, target or project.solution, "profile", progress)
    stdin_path: Path | None = None
    label = "no input"
    if input:
        stdin_path = Path(input).resolve()
        if not stdin_path.is_file():
            raise AlgoFlightError(f"input file not found: {input}")
        label = stdin_path.name
    elif project.generator:
        seed = seed if seed is not None else 1
        generator = build(project, project.generator, progress=progress)
        stdin_path = generate_case(project, generator, project.generator_args, seed).input
        label = f"seed {seed}"

    out_dir = project.store_dir / "profiles"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    base = out_dir / f"{built.name}-{stamp}"
    progress("profile", tool=tool)
    started = time.perf_counter()
    if tool == "sample":
        raw = _run_sample(built.argv, stdin_path, duration, base.with_suffix(".sample.txt"), project.root)
        folded = parse_sample_output(raw)
        interval = "1 ms"
    else:
        raw = _run_perf(built.argv, stdin_path, duration, base.with_suffix(".perf.data"), project.root)
        folded = parse_perf_script(raw)
        interval = "999 Hz"
    elapsed = time.perf_counter() - started
    folded = tidy(folded)
    if not folded:
        raise AlgoFlightError(
            "the profiler captured no samples: the program probably finished before it could "
            "attach. Profile a larger input (--input / --seed)."
        )
    summary = top_functions(folded)
    folded_path = base.with_suffix(".folded")
    write_folded(folded, folded_path)
    html_path = base.with_suffix(".html")
    html_path.write_text(
        render_flamegraph(folded, f"{project.name} · {built.name}", f"{label} · {tool} @ {interval} · {summary['samples']} samples"),
        encoding="utf-8",
    )
    warnings = []
    if summary["samples"] < 100:
        warnings.append(
            f"only {summary['samples']} samples: percentages are rough. Use a larger input for a sharper picture."
        )
    result = {
        "kind": "profile",
        "created": now_iso(),
        "target": built.name,
        "input": label,
        "tool": tool,
        "elapsed_s": round(elapsed, 3),
        "samples": summary["samples"],
        "self": summary["self"],
        "total": summary["total"],
        "flamegraph": str(html_path.relative_to(project.root)),
        "folded": str(folded_path.relative_to(project.root)),
        "warnings": warnings,
    }
    (out_dir / "latest.json").write_text(json.dumps(result, indent=1) + "\n")
    return result


def _run_sample(argv, stdin_path, duration, out_path: Path, cwd: Path) -> str:
    stdin = open(stdin_path, "rb") if stdin_path else subprocess.DEVNULL
    try:
        child = subprocess.Popen(argv, stdin=stdin, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=cwd)
    finally:
        if stdin_path:
            stdin.close()
    try:
        subprocess.run(
            ["sample", str(child.pid), str(max(1, int(duration))), "1", "-mayDie", "-file", str(out_path)],
            capture_output=True, text=True, timeout=duration + 60,
        )
    except subprocess.TimeoutExpired:
        pass
    finally:
        if child.poll() is None:
            child.kill()
        child.wait()
    if not out_path.is_file():
        raise AlgoFlightError(
            "`sample` produced no report: the program probably exited before it could attach. "
            "Profile a larger input (--input / --seed)."
        )
    text = out_path.read_text(errors="replace")
    out_path.unlink(missing_ok=True)
    return text


def _run_perf(argv, stdin_path, duration, data_path: Path, cwd: Path) -> str:
    stdin = open(stdin_path, "rb") if stdin_path else subprocess.DEVNULL
    try:
        record = subprocess.run(
            ["perf", "record", "-F", "999", "-g", "-o", str(data_path), "--", *argv],
            stdin=stdin, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
            cwd=cwd, timeout=duration + 60,
        )
    except subprocess.TimeoutExpired:
        record = None
    finally:
        if stdin_path:
            stdin.close()
    if not data_path.is_file():
        hint = (record.stderr.strip()[-400:] if record else "timed out") or "no output"
        raise AlgoFlightError(
            f"`perf record` failed: {hint}\n"
            "On many systems perf needs `sudo sysctl kernel.perf_event_paranoid=1` first."
        )
    script = subprocess.run(
        ["perf", "script", "-i", str(data_path)], capture_output=True, text=True, timeout=300
    )
    data_path.unlink(missing_ok=True)
    return script.stdout
