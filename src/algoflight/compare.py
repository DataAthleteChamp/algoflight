"""Compare two recorded runs, paired by test case.

`a` is the baseline, `b` the candidate. The verdict answers one question:
is there evidence that `b` is better or worse than `a` on this evaluation?
"""

from __future__ import annotations

from . import stats

ALPHA = 0.05
MIN_PAIRS = 6  # below this an exact two-sided Wilcoxon test cannot reach p < 0.05


def eval_differences(a: dict, b: dict) -> list[str]:
    """Human-readable reasons why two runs were not measured the same way."""
    ea, eb = a.get("eval", {}), b.get("eval", {})
    if ea.get("fingerprint") == eb.get("fingerprint"):
        return []
    reasons = []
    ja, jb = ea.get("judge", {}), eb.get("judge", {})
    labels = {
        "mode": "judge mode",
        "objective": "objective",
        "time_limit": "time limit",
        "memory_limit_kb": "memory limit",
        "float_tol": "float tolerance",
        "scorer": "scorer program",
        "checker": "checker program",
        "reference": "reference solution",
    }
    for key, label in labels.items():
        if ja.get(key) != jb.get(key):
            if key in ("scorer", "checker", "reference"):
                reasons.append(f"{label} changed")
            else:
                reasons.append(f"{label}: {ja.get(key)} → {jb.get(key)}")
    ca, cb = ea.get("cases", {}), eb.get("cases", {})
    seeds_a, seeds_b = ca.get("seeds") or [], cb.get("seeds") or []
    generator_matters = bool(seeds_a) and bool(seeds_b)
    if generator_matters and (
        ca.get("generator") != cb.get("generator") or ca.get("generator_args") != cb.get("generator_args")
    ):
        reasons.append("case generator changed")
    files_a, files_b = ca.get("files") or {}, cb.get("files") or {}
    changed = [name for name, digest in files_a.items() if name in files_b and files_b[name] != digest]
    if changed:
        reasons.append(f"{len(changed)} input file(s) changed content")
    removed = [name for name in files_a if name not in files_b]
    dropped = [pair for pair in seeds_a if pair not in seeds_b]
    if removed or dropped:
        reasons.append(f"{len(removed) + len(dropped)} baseline case(s) are missing from the candidate")
    # Cases only *added* to the candidate (a new regression test, more seeds)
    # leave every baseline case intact, so the paired comparison is still valid.
    return reasons


def compare_records(a: dict, b: dict, alpha: float = ALPHA) -> dict:
    objective = b.get("eval", {}).get("objective", "none")
    differences = eval_differences(a, b)
    by_id_a = {record["case"]: record for record in a.get("cases", [])}
    by_id_b = {record["case"]: record for record in b.get("cases", [])}
    common = [case for case in by_id_b if case in by_id_a]

    wins = losses = ties = fixed = broken = 0
    changes: list[float] = []
    scores_a: list[float] = []
    scores_b: list[float] = []
    movers: list[dict] = []
    newly_failing: list[str] = []
    unpaired_zero = 0
    sign = -1.0 if objective == "minimize" else 1.0

    for case in common:
        ra, rb = by_id_a[case], by_id_b[case]
        ok_a, ok_b = ra["verdict"] == "AC", rb["verdict"] == "AC"
        if ok_a and not ok_b:
            broken += 1
            losses += 1
            newly_failing.append(case)
            continue
        if ok_b and not ok_a:
            fixed += 1
            wins += 1
            continue
        if not ok_a and not ok_b:
            ties += 1
            continue
        sa, sb = ra.get("score"), rb.get("score")
        if sa is None or sb is None or objective == "none":
            ties += 1
            continue
        scores_a.append(sa)
        scores_b.append(sb)
        gain = sign * (sb - sa)
        if gain > 0:
            wins += 1
        elif gain < 0:
            losses += 1
        else:
            ties += 1
        if sa != 0:
            change = (sb - sa) / abs(sa)
        elif sb == 0:
            change = 0.0
        else:
            unpaired_zero += 1
            continue
        changes.append(change)
        movers.append({"case": case, "a": sa, "b": sb, "change": change})

    wall_a = [by_id_a[c]["wall_s"] for c in common]
    wall_b = [by_id_b[c]["wall_s"] for c in common]
    time_ratio = None
    if common and sum(wall_a) > 0:
        time_ratio = sum(wall_b) / sum(wall_a)

    result = {
        "a": a.get("id"),
        "b": b.get("id"),
        "target_a": a.get("target"),
        "target_b": b.get("target"),
        "objective": objective,
        "comparable": not differences,
        "differences": differences,
        "common": len(common),
        "only_a": len(by_id_a) - len(common),
        "only_b": len(by_id_b) - len(common),
        "pairs": len(changes),
        "mean_a": stats.mean(scores_a) if scores_a else None,
        "mean_b": stats.mean(scores_b) if scores_b else None,
        "mean_change": None,
        "median_change": None,
        "ci": None,
        "confidence": 0.95,
        "wins": wins,
        "losses": losses,
        "ties": ties,
        "fixed": fixed,
        "broken": broken,
        "newly_failing": newly_failing[:20],
        "p_wilcoxon": None,
        "p_exact": None,
        "p_sign": stats.sign_test(wins, losses),
        "time_ratio": time_ratio,
        "movers": {"improved": [], "regressed": []},
    }

    if changes:
        result["mean_change"] = stats.mean(changes)
        result["median_change"] = stats.median(changes)
        if len(changes) >= 2:
            result["ci"] = list(stats.paired_bootstrap_ci(changes))
        test = stats.wilcoxon_signed_rank(changes)
        result["p_wilcoxon"] = test["p"]
        result["p_exact"] = test["exact"]
        ranked = sorted(movers, key=lambda m: sign * m["change"], reverse=True)
        result["movers"]["improved"] = [m for m in ranked[:3] if sign * m["change"] > 0]
        result["movers"]["regressed"] = [m for m in reversed(ranked[-3:]) if sign * m["change"] < 0]

    verdict, summary = _verdict(result, sign, alpha)
    result["verdict"] = verdict
    result["summary"] = summary
    return result


def _verdict(r: dict, sign: float, alpha: float) -> tuple[str, str]:
    if r["common"] == 0:
        return "no-common-cases", "the two runs share no test cases"
    if not r["comparable"]:
        return (
            "not-comparable",
            "the runs were measured differently (" + "; ".join(r["differences"]) + "); "
            "numbers are shown for orientation only",
        )
    if r["broken"]:
        return (
            "regressed",
            f"{r['broken']} case(s) that passed in {r['a']} now fail; correctness outranks score",
        )
    if r["objective"] == "none" or r["pairs"] == 0:
        if r["fixed"]:
            return "improved", f"{r['fixed']} previously failing case(s) now pass, none broke"
        return "identical", "same verdict on every common case"
    if r["wins"] == 0 and r["losses"] == 0:
        return "identical", f"identical scores on all {r['common']} common cases"

    gain = sign * r["mean_change"]
    ci = r["ci"]
    ci_excludes_zero = ci is not None and (ci[0] > 0 or ci[1] < 0)
    significant = r["p_wilcoxon"] is not None and r["p_wilcoxon"] < alpha and ci_excludes_zero
    change = f"{r['mean_change'] * 100:+.2f}% mean score change"
    if r["pairs"] < MIN_PAIRS:
        return (
            "inconclusive",
            f"{change}, but {r['pairs']} paired case(s) are too few to tell signal from noise "
            f"(need at least {MIN_PAIRS})",
        )
    if significant:
        word = "improved" if gain > 0 else "regressed"
        return word, f"{change} over {r['pairs']} paired cases ({_p(r['p_wilcoxon'])})"
    return (
        "inconclusive",
        f"{change} over {r['pairs']} paired cases is within noise ({_p(r['p_wilcoxon'])})",
    )


def _p(p: float) -> str:
    if p < 0.0001:
        return "p < 0.0001"
    return f"p = {p:.4f}" if p < 0.01 else f"p = {p:.3f}"


def paired_cases(a: dict, b: dict) -> list[dict]:
    """Per-case rows for the cases two experiments share, for tables and charts."""
    by_id_a = {record["case"]: record for record in a.get("cases", [])}
    rows = []
    for rb in b.get("cases", []):
        ra = by_id_a.get(rb["case"])
        if ra is None:
            continue
        sa, sb = ra.get("score"), rb.get("score")
        change = None
        if sa is not None and sb is not None:
            change = (sb - sa) / abs(sa) if sa != 0 else (0.0 if sb == 0 else None)
        rows.append({
            "case": rb["case"], "a": sa, "b": sb, "change": change,
            "verdict_a": ra["verdict"], "verdict_b": rb["verdict"],
            "wall_a": ra["wall_s"], "wall_b": rb["wall_s"],
        })
    return rows
