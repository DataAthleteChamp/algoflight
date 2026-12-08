"""`algoflight context`: the smallest text that lets a person or an agent pick
up the research loop where it stopped.

It is a summary of evidence already on disk, never a dump: full logs, per-case
tables and source stay in `.algoflight/` and are fetched with other commands
when they are actually needed. The token figure is an estimate and says so.
"""

from __future__ import annotations

import json
import math
import re
from importlib import resources
from pathlib import Path

from .config import Project
from .store import Store
from .ui import clip
from .vault import list_entries

CHARS_PER_TOKEN = 4  # rough rule of thumb for English and code; not a measurement


def skills_dir() -> Path | None:
    """The bundled Agent Skills: inside an installed package, or the repo checkout."""
    packaged = resources.files("algoflight").joinpath("_skills")
    if packaged.is_dir():
        return Path(str(packaged))
    checkout = Path(__file__).resolve().parents[2] / "skills"
    return checkout if checkout.is_dir() else None


def list_skills() -> list[dict]:
    base = skills_dir()
    if base is None:
        return []
    skills = []
    for folder in sorted(base.iterdir()):
        manifest = folder / "SKILL.md"
        if not manifest.is_file():
            continue
        meta = parse_frontmatter(manifest.read_text(encoding="utf-8"))
        skills.append({
            "name": meta.get("name", folder.name),
            "description": meta.get("description", ""),
            "path": str(manifest),
        })
    return skills


def parse_frontmatter(text: str) -> dict:
    """The flat `key: value` subset of YAML that SKILL.md frontmatter uses."""
    match = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not match:
        return {}
    meta: dict = {}
    key = None
    for line in match.group(1).splitlines():
        if re.match(r"^[A-Za-z][\w-]*:", line):
            key, _, value = line.partition(":")
            meta[key.strip()] = value.strip().strip("\"'")
        elif key and line.startswith((" ", "\t")) and isinstance(meta.get(key), str):
            meta[key] = (meta[key] + " " + line.strip()).strip()
    return meta


def _bottleneck(project: Project) -> dict | None:
    path = project.store_dir / "profiles" / "latest.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text())
    except ValueError:
        return None
    inclusive = [row for row in data.get("total", []) if row["function"] not in ("main", "all")]
    own = data.get("self", [])
    if not inclusive and not own:
        return None
    return {
        "target": data.get("target"),
        "created": data.get("created"),
        "samples": data.get("samples"),
        "hot_subtree": inclusive[0] if inclusive else None,
        "hot_self": own[0] if own else None,
        "flamegraph": data.get("flamegraph"),
    }


def _relevant_skills(ctx: dict) -> list[str]:
    available = {skill["name"] for skill in list_skills()}
    wanted: list[str] = []
    if ctx["counterexamples"] or ctx["champion"] is None or (ctx["latest"] or {}).get("failed"):
        wanted += ["stress-testing", "cpp-correctness"]
    if ctx["bottleneck"] or ctx["task"]["objective"] != "none":
        wanted += ["cpp-performance", "benchmarking"]
    if not ctx["next"]:
        wanted.append("experiment-design")
    if ctx["ai_assistance"] != "allowed":
        wanted.append("contest-compliance")
    return [name for name in dict.fromkeys(wanted) if name in available]


def build_context(project: Project, budget: int | None = None) -> dict:
    store = Store(project.root)
    runs = store.load_all()
    state = store.state()
    by_id = {run["id"]: run for run in runs}
    champion = by_id.get(state["champion"])

    def brief(run: dict) -> dict:
        decision = state["decisions"].get(run["id"], {})
        return {
            "id": run["id"],
            "target": run.get("target"),
            "hypothesis": run.get("hypothesis"),
            "status": decision.get("status", "pending"),
            "reason": decision.get("reason"),
            "score_mean": run.get("summary", {}).get("score_mean"),
            "change": (run.get("vs_parent") or {}).get("mean_change"),
            "failed": run.get("summary", {}).get("failed"),
        }

    briefs = [brief(run) for run in runs]
    ctx = {
        "project": project.name,
        "task": {
            "objective": project.objective if project.effective_mode() == "score" else "none",
            "judge": project.effective_mode(),
            "time_limit": project.time_limit,
            "holdout": bool(project.holdout_seeds),
        },
        "ai_assistance": project.ai_policy(),
        "champion": None,
        "latest": briefs[-1] if briefs else None,
        "accepted": [b for b in briefs if b["status"] == "accepted" and b["id"] != state["champion"]],
        "rejected": [b for b in briefs if b["status"] == "rejected"],
        "pending": [b for b in briefs if b["status"] == "pending"],
        "counterexamples": [
            {"id": e["id"], "target": e.get("target"), "verdict": e.get("verdict"),
             "classification": e.get("classification"), "input_bytes": e.get("input_bytes")}
            for e in list_entries(project) if e.get("status") == "open"
        ],
        "bottleneck": _bottleneck(project),
        "next": state["next"],
        "experiments": len(runs),
        "holdout_looks": sum(1 for run in runs if run.get("holdout")),
        "integrity": store.verify(),
    }
    if champion is not None:
        summary = champion["summary"]
        ctx["champion"] = {
            **brief(champion),
            "cases": summary["cases"],
            "wall_max": summary.get("wall_max"),
            "commit": ((champion.get("git") or {}).get("commit") or "")[:7] or None,
        }
    ctx["skills"] = _relevant_skills(ctx)

    limit = 5
    text = render_context(ctx, limit)
    while budget and estimate_tokens(text) > budget and limit > 1:
        limit -= 1
        text = render_context(ctx, limit)
    ctx["text"] = text
    ctx["tokens_estimate"] = estimate_tokens(text)
    ctx["tokens_method"] = f"estimate: characters / {CHARS_PER_TOKEN}"
    ctx["budget"] = budget
    ctx["over_budget"] = bool(budget and ctx["tokens_estimate"] > budget)
    return ctx


def estimate_tokens(text: str) -> int:
    return math.ceil(len(text) / CHARS_PER_TOKEN)


def _score(value) -> str:
    if value is None:
        return "n/a"
    return f"{value:.1f}" if not float(value).is_integer() else f"{int(value)}"


def render_context(ctx: dict, limit: int = 5) -> str:
    task = ctx["task"]
    lines = [f"# {ctx['project']}: research context"]
    objective = f"{task['objective']} score" if task["objective"] != "none" else "pass every case"
    lines.append(f"Objective: {objective} (judge: {task['judge']}, time limit {task['time_limit']:g}s)")

    champion = ctx["champion"]
    if champion is None:
        lines.append("Current champion: none yet. Run `algoflight experiment evaluate`.")
    else:
        score = f", mean score {_score(champion['score_mean'])}" if champion["score_mean"] is not None else ""
        lines.append(f"Current champion: {champion['id']} ({champion['target']}{score})")
        lines.append(
            f"Correctness: all {champion['cases']} required cases passed"
            if not champion["failed"] else f"Correctness: {champion['failed']} of {champion['cases']} cases FAIL"
        )
    if ctx["integrity"]:
        lines.append(f"WARNING: {len(ctx['integrity'])} experiment record(s) changed after being written.")

    def section(title: str, rows: list[str]) -> None:
        if rows:
            lines.append("")
            lines.append(f"{title}:")
            lines.extend(f"- {row}" for row in rows)

    def change(item: dict) -> str:
        return f" ({item['change'] * 100:+.2f}%)" if item.get("change") is not None else ""

    accepted = ctx["accepted"][-limit:] + ([champion] if champion else [])
    section("Recent accepted changes", [
        f"{a['id']}: {clip(a['hypothesis'] or a['target'], 90)}{change(a)}" for a in accepted[-limit:]
    ])
    section("Rejected hypotheses", [
        f"{r['id']}: {clip(r['hypothesis'] or r['target'], 70)} -> {clip(r['reason'] or 'rejected', 110)}"
        for r in ctx["rejected"][-limit:]
    ])
    section("Undecided", [
        f"{p['id']}: {clip(p['hypothesis'] or p['target'], 70)} -> {clip(p['reason'] or 'pending', 110)}"
        for p in ctx["pending"][-limit:]
    ])
    section("Open counterexamples", [
        f"{c['id']}: {c['target']} {c['classification']} ({c['input_bytes']} byte input); "
        f"`algoflight vault show {c['id']}`"
        for c in ctx["counterexamples"][-limit:]
    ])
    hot = ctx["bottleneck"]
    if hot:
        rows = []
        if hot["hot_subtree"]:
            rows.append(f"{hot['hot_subtree']['percent']:.0f}% of CPU samples under {clip(hot['hot_subtree']['function'], 60)}")
        if hot["hot_self"]:
            rows.append(f"hottest function itself: {clip(hot['hot_self']['function'], 60)} ({hot['hot_self']['percent']:.0f}%)")
        rows.append(f"from a profile of {hot['target']} ({hot['samples']} samples, {hot['created']})")
        section("Current bottleneck", rows)
    section("Next hypothesis", [ctx["next"]] if ctx["next"] else
            ["none recorded. State one with `algoflight experiment new \"...\"` before changing code."])
    section("Relevant skills", ctx["skills"])
    if task["holdout"]:
        lines.append("")
        lines.append(
            f"Holdout: locked set consulted {ctx['holdout_looks']} time(s). "
            "It only gates promotion; do not tune against it."
        )
    if ctx["ai_assistance"] != "allowed":
        lines.append("")
        lines.append(
            f"AI assistance for this project is '{ctx['ai_assistance']}'. "
            "An agent must not work on it until a person sets it to 'allowed'."
        )
    return "\n".join(lines) + "\n"
