"""Quality gates: the only road to becoming champion.

Each gate is a deterministic check over measured results. The outcome is one
of three decisions:

    promote   every gate passed
    reject    at least one gate failed
    hold      nothing failed, but the evidence is not there (yet)

A language model may read these results and argue about them. It cannot
change them: the numbers come from the evaluator, and nowhere else.
"""

from __future__ import annotations

from .api import Prepared, Progress, gather_cases
from .compare import compare_records
from .config import Project
from .evaluate import cases_signature, eval_fingerprint, evaluate, summarize_results
from .store import Store


def _check(name: str, status: str, detail: str) -> dict:
    return {"name": name, "status": status, "detail": detail}


def run_gates(
    project: Project,
    store: Store,
    record: dict,
    champion: dict | None,
    comparison: dict | None,
    prepared: Prepared,
    jobs: int,
    progress: Progress,
) -> dict:
    checks = [_correctness(record)]
    if champion is not None and comparison is not None:
        checks.append(_evaluation(champion, comparison))
    checks.append(_objective(project, record, champion, comparison))
    if project.gate_max_time_ratio and comparison is not None and comparison.get("time_ratio"):
        checks.append(_runtime(project, comparison))

    holdout = None
    if project.holdout_seeds and all(check["status"] == "pass" for check in checks):
        holdout, check = _holdout(project, champion, prepared, jobs, progress)
        checks.append(check)

    failed = [check for check in checks if check["status"] == "fail"]
    held = [check for check in checks if check["status"] == "hold"]
    if failed:
        decision, reason = "reject", failed[0]["detail"]
    elif held:
        decision, reason = "hold", held[0]["detail"]
    else:
        decision = "promote"
        reason = next(check["detail"] for check in checks if check["name"] == "objective")
    return {
        "public": {
            "decision": decision,
            "reason": reason,
            "checks": checks,
            "config": {
                "min_improvement": project.gate_min_improvement,
                "alpha": project.gate_alpha,
                "max_time_ratio": project.gate_max_time_ratio,
                "holdout": bool(project.holdout_seeds),
            },
        },
        "holdout": holdout,
    }


def _correctness(record: dict) -> dict:
    summary = record["summary"]
    if summary["failed"] == 0:
        return _check("correctness", "pass", f"all {summary['cases']} cases passed")
    kinds = ", ".join(
        f"{count} {verdict}" for verdict, count in sorted(summary["verdicts"].items()) if verdict != "AC"
    )
    return _check("correctness", "fail", f"{summary['failed']} of {summary['cases']} cases failed ({kinds})")


def _evaluation(champion: dict, comparison: dict) -> dict:
    if comparison["comparable"]:
        extra = comparison["only_b"]
        note = f" ({extra} case(s) added since)" if extra else ""
        return _check("evaluation", "pass", f"measured the same way as {champion['id']}{note}")
    return _check(
        "evaluation",
        "hold",
        f"the evaluation changed since {champion['id']} ({'; '.join(comparison['differences'])}): "
        "scores are not comparable. Accept explicitly to re-base the champion on the new evaluation.",
    )


def _objective(project: Project, record: dict, champion: dict | None, comparison: dict | None) -> dict:
    if champion is None or comparison is None:
        return _check("objective", "pass", "first valid experiment: becomes the champion")
    if not comparison["comparable"]:
        return _check("objective", "skip", "not comparable with the champion")
    verdict = comparison["verdict"]
    if verdict == "regressed":
        return _check("objective", "fail", comparison["summary"])
    if verdict == "improved":
        change = comparison.get("mean_change")
        if change is not None and record["eval"]["objective"] in ("minimize", "maximize"):
            gain = -change if record["eval"]["objective"] == "minimize" else change
            if gain < project.gate_min_improvement:
                return _check(
                    "objective",
                    "hold",
                    f"improvement of {gain * 100:.2f}% is real but below the required "
                    f"{project.gate_min_improvement * 100:.2f}%",
                )
        return _check("objective", "pass", comparison["summary"])
    if verdict == "identical":
        return _check("objective", "hold", f"{comparison['summary']}: nothing to promote")
    return _check("objective", "hold", comparison["summary"])


def _runtime(project: Project, comparison: dict) -> dict:
    ratio, limit = comparison["time_ratio"], project.gate_max_time_ratio
    if ratio <= limit:
        return _check("runtime", "pass", f"total runtime {ratio:.2f}× the champion's (limit {limit:g}×)")
    return _check("runtime", "fail", f"total runtime grew to {ratio:.2f}× the champion's (limit {limit:g}×)")


def _holdout(project, champion, prepared: Prepared, jobs, progress) -> tuple[dict, dict]:
    """Measure the locked holdout set. It is consulted only for candidates that
    already passed every other gate, and only its summary is ever displayed,
    so it stays useless as a tuning signal."""
    progress("holdout")
    cases, generator = gather_cases(project, project.holdout_seeds, None, jobs)
    signature = cases_signature(cases, generator, project.generator_args)
    results = evaluate(project, prepared.solution, prepared.judge, cases, jobs)
    summary = summarize_results(results)
    holdout = {
        "eval": {
            "fingerprint": eval_fingerprint(prepared.judge, signature),
            "objective": prepared.judge.objective,
            "judge": prepared.judge.describe(),
            "cases": signature,
        },
        "summary": summary,
        "cases": results,
    }
    if summary["failed"]:
        return holdout, _check(
            "holdout", "fail", f"{summary['failed']} of {summary['cases']} holdout cases failed"
        )
    previous = (champion or {}).get("holdout")
    if not previous:
        return holdout, _check("holdout", "pass", f"all {summary['cases']} holdout cases passed")
    verdict = compare_records(
        {"id": champion["id"], **previous}, {"id": "candidate", **holdout}, project.gate_alpha
    )
    holdout["vs_parent"] = {key: verdict[key] for key in ("verdict", "mean_change", "ci", "p_wilcoxon")}
    if verdict["verdict"] == "regressed":
        return holdout, _check(
            "holdout",
            "fail",
            "better on the development cases but worse on the holdout set "
            f"({verdict['mean_change'] * 100:+.2f}%): likely tuned to the development cases",
        )
    return holdout, _check("holdout", "pass", f"holdout agrees ({verdict['verdict']})")
