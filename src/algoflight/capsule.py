"""Experiment Capsules: one experiment and its evidence, in a file you can share.

A capsule holds measurements, the comparison against a baseline, gate results,
environment and reproduction commands. It never holds source code unless asked
(`--include-source`), and it is scrubbed for local paths before it is written.
Nothing is uploaded anywhere: sharing the file is a decision a person makes.
"""

from __future__ import annotations

import getpass
import json
import os
import socket
from importlib import resources
from pathlib import Path

from . import __version__
from .compare import compare_records, paired_cases
from .config import Project
from .errors import AlgoFlightError
from .provenance import now_iso
from .store import Store

SCHEMA = "algoflight.capsule/1"


def _side(record: dict) -> dict:
    summary = record["summary"]
    git = record.get("git") or {}
    return {
        "id": record["id"],
        "target": record.get("target"),
        "hypothesis": record.get("hypothesis"),
        "created": record.get("created"),
        "cases": summary["cases"],
        "passed": summary["cases"] - summary["failed"],
        "verdicts": summary["verdicts"],
        "score_mean": summary.get("score_mean"),
        "score_min": summary.get("score_min"),
        "score_max": summary.get("score_max"),
        "wall_median": summary.get("wall_median"),
        "wall_p95": summary.get("wall_p95"),
        "wall_max": summary.get("wall_max"),
        "cpu_mean": summary.get("cpu_mean"),
        "rss_max_kb": summary.get("rss_max_kb"),
        "source_hash": record.get("source", {}).get("hash", "")[:16],
        "commit": (git.get("commit") or "")[:10] or None,
        "dirty": git.get("dirty"),
    }


def build_capsule(project: Project, ref: str, baseline: str | None, include_source: bool) -> dict:
    store = Store(project.root)
    record = store.load_run(store.resolve(ref))
    state = store.state()
    base_id = store.resolve(baseline) if baseline else record.get("parent")
    base = store.load_run(base_id) if base_id else None
    comparison = None
    if base is not None:
        comparison = compare_records(base, record, project.gate_alpha)
        comparison["pairs"] = [
            {key: row[key] for key in ("case", "a", "b", "change")} for row in paired_cases(base, record)
        ]
    decision = state["decisions"].get(record["id"], {})
    build = record.get("build", {})
    judge = record["eval"]["judge"]
    capsule = {
        "schema": SCHEMA,
        "generated": now_iso(),
        "algoflight": __version__,
        "project": record.get("project"),
        "objective": record["eval"]["objective"],
        "candidate": _side(record),
        "baseline": _side(base) if base else None,
        "comparison": comparison,
        "status": decision.get("status", "pending"),
        "reason": decision.get("reason"),
        "gates": record.get("gates"),
        "holdout": (
            {"cases": record["holdout"]["summary"]["cases"],
             "passed": record["holdout"]["summary"]["cases"] - record["holdout"]["summary"]["failed"],
             "score_mean": record["holdout"]["summary"].get("score_mean")}
            if record.get("holdout") else None
        ),
        "environment": {
            "compiler": build.get("compiler") or build.get("cmd"),
            "flags": build.get("flags"),
            "machine": record.get("machine"),
            "judge_mode": judge.get("mode"),
            "time_limit": judge.get("time_limit"),
            "memory_limit_kb": judge.get("memory_limit_kb"),
            "evaluation": record["eval"]["fingerprint"],
            "parallel_cases": record.get("jobs"),
        },
        "usage": record.get("usage"),
        "reproduce": [record.get("reproduce") or f"algoflight reproduce {record['id']}"]
        + ([f"algoflight compare {base['id']} {record['id']}"] if base else []),
        "source_diff": (record.get("source", {}).get("diff") if include_source else None),
        "methodology": [
            "Scores are compared pairwise on identical cases; the interval is a 95% percentile bootstrap "
            "over cases and the p-value a two-sided Wilcoxon signed-rank test.",
            "Times are wall-clock per case, measured while several cases ran in parallel: indicative, "
            "not a benchmark.",
            "Peak memory is the kernel's resident-set high-water mark for the process.",
        ],
    }
    return capsule


def review(text: str, project: Project) -> tuple[str, list[str]]:
    """Scrub things that identify this machine or person. Returns the cleaned
    text and a list of what was removed."""
    findings: list[str] = []
    replacements = {str(Path.home()): "~", str(project.root): "."}
    try:
        user = getpass.getuser()
        if len(user) >= 3:
            replacements[user] = "<user>"
    except (KeyError, OSError):
        pass
    host = socket.gethostname().split(".")[0]
    if len(host) >= 4:
        replacements[host] = "<host>"
    for needle, substitute in sorted(replacements.items(), key=lambda item: -len(item[0])):
        if needle and needle in text:
            findings.append(f"replaced {text.count(needle)} occurrence(s) of a local {'path' if os.sep in needle else 'name'}")
            text = text.replace(needle, substitute)
    return text, findings


def export_capsule(
    project: Project,
    ref: str = "champion",
    *,
    baseline: str | None = None,
    fmt: str = "html",
    output: str | None = None,
    include_source: bool = False,
) -> dict:
    if fmt not in ("html", "md"):
        raise AlgoFlightError("capsule format must be html or md")
    capsule = build_capsule(project, ref, baseline, include_source)
    text = render_markdown(capsule) if fmt == "md" else render_html(capsule)
    text, findings = review(text, project)
    name = capsule["candidate"]["id"]
    path = Path(output) if output else project.store_dir / "capsules" / f"{name}.{fmt}"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    notes = [
        "source code is not included" if not include_source else "INCLUDES the source diff: check you may share it",
        *findings,
        "read it before you post it: sharing is your call",
    ]
    try:
        shown = str(path.resolve().relative_to(project.root.resolve()))
    except ValueError:
        shown = str(path)
    return {
        "experiment": name,
        "baseline": capsule["baseline"]["id"] if capsule["baseline"] else None,
        "format": fmt,
        "path": shown,
        "bytes": len(text.encode("utf-8")),
        "review": "review: " + "; ".join(notes),
        "includes_source": include_source,
    }


def render_html(capsule: dict) -> str:
    base = resources.files("algoflight")
    template = base.joinpath("templates/capsule.html").read_text("utf-8")
    payload = json.dumps(capsule).replace("</", "<\\/")
    return (
        template.replace("/*__CSS__*/", base.joinpath("web/app.css").read_text("utf-8"))
        .replace("/*__CHARTS__*/", base.joinpath("web/charts.js").read_text("utf-8"))
        .replace("/*__DATA__*/null", payload)
    )


def _num(value, digits: int = 1) -> str:
    if value is None:
        return "–"
    return f"{value:,.0f}" if float(value).is_integer() else f"{value:,.{digits}f}"


def _secs(value) -> str:
    if value is None:
        return "–"
    return f"{value:.2f} s" if value >= 1 else f"{value * 1e3:.1f} ms"


def _pct(value) -> str:
    return "–" if value is None else f"{value * 100:+.2f}%"


def render_markdown(capsule: dict) -> str:
    cand, base, comp = capsule["candidate"], capsule["baseline"], capsule["comparison"]
    env = capsule["environment"]
    machine = env.get("machine") or {}
    lines = [f"## AlgoFlight capsule: `{capsule['project']}` · {cand['id']}", ""]
    if cand.get("hypothesis"):
        lines += [f"**Hypothesis:** {cand['hypothesis']}", ""]
    if comp:
        lines += [f"**Verdict: {comp['verdict']}.** {comp['summary']}", ""]
    lines += [f"**Decision:** {capsule['status']}" + (f" ({capsule['reason']})" if capsule["reason"] else ""), ""]
    head = "| | " + (f"{base['id']} (baseline) | " if base else "") + f"{cand['id']} (candidate) |"
    lines += [head, "|---|" + ("---:|" if base else "") + "---:|"]

    def row(label: str, fn) -> None:
        lines.append(f"| {label} | " + (f"{fn(base)} | " if base else "") + f"{fn(cand)} |")

    row("target", lambda s: f"`{s['target']}`")
    row("cases passed", lambda s: f"{s['passed']}/{s['cases']}")
    if cand["score_mean"] is not None:
        row(f"mean score ({capsule['objective']})", lambda s: _num(s["score_mean"]))
    row("median case time", lambda s: _secs(s["wall_median"]))
    row("slowest case", lambda s: _secs(s["wall_max"]))
    row("peak memory", lambda s: f"{s['rss_max_kb'] / 1024:.1f} MB" if s["rss_max_kb"] else "–")
    lines.append("")
    if comp and comp["mean_change"] is not None:
        ci = comp["ci"]
        interval = f", 95% CI [{_pct(ci[0])}, {_pct(ci[1])}]" if ci else ""
        p = comp["p_wilcoxon"]
        p_text = "p < 0.0001" if p < 0.0001 else f"p = {p:.4f}"
        lines += [
            f"Mean score change **{_pct(comp['mean_change'])}**{interval}, {p_text} "
            f"(paired over {len(comp['pairs'])} cases: "
            f"{comp['wins']} better, {comp['losses']} worse, {comp['ties']} same).",
            "",
        ]
    if capsule["gates"]:
        marks = {"pass": "✅", "fail": "❌", "hold": "⏸", "skip": "➖"}
        lines += ["**Quality gates**", ""]
        lines += [f"- {marks[c['status']]} `{c['name']}`: {c['detail']}" for c in capsule["gates"]["checks"]]
        lines.append("")
    lines += [
        "<details><summary>Environment and reproduction</summary>",
        "",
        f"- compiler: `{env.get('compiler')}` `{' '.join(env.get('flags') or [])}`",
        f"- machine: {machine.get('cpu')}, {machine.get('cores')} cores, {machine.get('os')} {machine.get('arch')}",
        f"- judge: {env.get('judge_mode')}, time limit {env.get('time_limit')} s, evaluation `{env.get('evaluation')}`",
        f"- source: `{cand['source_hash']}`" + (f", commit `{cand['commit']}`" if cand["commit"] else ""),
        "",
        "```",
        *capsule["reproduce"],
        "```",
        "",
        *[f"- {note}" for note in capsule["methodology"]],
        "",
        "</details>",
        "",
        f"<sub>Measured with AlgoFlight {capsule['algoflight']} on {capsule['generated']}. Numbers come from the "
        "evaluator; none are estimated.</sub>",
        "",
    ]
    return "\n".join(lines)
