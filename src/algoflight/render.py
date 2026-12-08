"""Human-readable rendering of result dicts. Pure functions: dict in, text out."""

from __future__ import annotations

from .ui import (
    clip,
    glyph,
    memory,
    number,
    p_value,
    pad,
    percent,
    seconds,
    sparkline,
    style,
    table,
)

OK = "green"
BAD = "red"
WARN = "yellow"


def _mark(status: str) -> str:
    return {
        "pass": style(glyph("✓", "ok"), OK),
        "fail": style(glyph("✗", "FAIL"), BAD),
        "hold": style(glyph("•", "hold"), WARN),
        "skip": style(glyph("–", "-"), "dim"),
    }[status]


def _label(text: str, size: int = 12) -> str:
    return "  " + style(pad(text, size), "dim")


def _verdicts(summary: dict) -> str:
    parts = []
    for verdict, count in sorted(summary["verdicts"].items(), key=lambda item: item[0] != "AC"):
        if verdict == "AC":
            parts.append(style(f"{count} passed", OK))
        else:
            parts.append(style(f"{count} {verdict}", BAD))
    return " · ".join(parts)


def _measurements(record: dict) -> list[str]:
    summary = record["summary"]
    objective = record["eval"]["objective"]
    limit = record["eval"]["judge"]["time_limit"]
    lines = [_label("cases") + _verdicts(summary)]
    if summary["score_mean"] is not None:
        lines.append(
            _label("score") + style(number(summary["score_mean"]), "bold") + " mean"
            + style(f"  ({objective})   min {number(summary['score_min'])} · max {number(summary['score_max'])}", "dim")
        )
    time_bits = f"{seconds(summary['wall_median'])} median"
    if summary.get("wall_p95") is not None:
        time_bits += f" · {seconds(summary['wall_p95'])} p95"
    time_bits += f" · {seconds(summary['wall_max'])} max"
    lines.append(
        _label("time") + time_bits + style(f"   wall clock, limit {limit:g} s", "dim")
    )
    lines.append(_label("memory") + f"{memory(summary['rss_max_kb'])} peak")
    return lines


def _failures(record: dict, limit: int = 8) -> list[str]:
    failed = [case for case in record["cases"] if case["verdict"] != "AC"]
    if not failed:
        return []
    rows = [
        [style(case["verdict"], BAD), case["case"], clip(case["detail"] or "", 84)]
        for case in failed[:limit]
    ]
    lines = ["", "  " + style("failures", "dim"), table(rows, indent=4)]
    if len(failed) > limit:
        lines.append(style(f"    … and {len(failed) - limit} more", "dim"))
    return lines


def _comparison_lines(c: dict, heading: str) -> list[str]:
    lines = ["", "  " + style(heading, "dim")]
    if c["verdict"] == "no-common-cases":
        return lines + ["    no test cases in common"]
    if c["mean_change"] is not None:
        ci = c["ci"]
        interval = f"   95% CI [{percent(ci[0])}, {percent(ci[1])}]" if ci else ""
        lines.append(
            "    " + style(percent(c["mean_change"]), "bold") + " mean score" + interval
            + f"   {p_value(c['p_wilcoxon'])}"
        )
        lines.append(
            "    " + f"{c['wins']} better · {c['losses']} worse · {c['ties']} same"
            + style(f"   mean {number(c['mean_a'])} → {number(c['mean_b'])}", "dim")
        )
    else:
        lines.append(f"    {c['fixed']} fixed · {c['broken']} broken · {c['ties']} unchanged")
    if c.get("time_ratio"):
        lines.append(style(f"    total runtime {c['time_ratio']:.2f}× (cases ran in parallel: indicative only)", "dim"))
    color = {"improved": OK, "regressed": BAD}.get(c["verdict"], WARN)
    lines.append("    " + style(c["verdict"], color, "bold") + style(f": {c['summary']}", "dim"))
    return lines


def render_test(record: dict) -> str:
    head = f"  {style('test', 'bold')}  {record['target']} · {record['project']} · {record['summary']['cases']} cases"
    if record["variant"] == "sanitize":
        head += " · sanitizers on"
    return "\n".join(["", head, "", *_measurements(record), *_failures(record), ""])


def render_experiment(record: dict) -> str:
    lines = [
        "",
        f"  {style(record['id'], 'bold')}  {record['target']} · {record['project']} · "
        f"{record['summary']['cases']} cases · {record['jobs']} parallel",
    ]
    if record.get("hypothesis"):
        lines.append(_label("hypothesis") + clip(record["hypothesis"], 100))
    lines += ["", *_measurements(record), *_failures(record)]
    if record.get("comparison"):
        lines += _comparison_lines(record["comparison"], f"against {record['comparison']['a']} (champion)")
    gates = record["gates"]
    lines += ["", "  " + style("gates", "dim")]
    for check in gates["checks"]:
        lines.append(f"    {_mark(check['status'])} {pad(check['name'], 12)} {clip(check['detail'], 96)}")
    lines.append("")
    status = record.get("status")
    if status == "accepted":
        lines.append("  " + style(f"{glyph('▲', '^')} promoted", OK, "bold") + f": {record['id']} is the champion")
    elif status == "rejected":
        lines.append("  " + style(f"{glyph('▼', 'v')} rejected", BAD, "bold") + f": champion stays {record.get('champion') or 'unset'}")
    else:
        lines.append("  " + style(f"{glyph('•', '*')} held", WARN, "bold") + style(
            f": no decision. `algoflight experiment accept {record['id']}` or `reject` settles it.", "dim"))
    lines.append("")
    return "\n".join(lines)


def render_compare(c: dict) -> str:
    title = f"  {style('compare', 'bold')}  {c['a']} ({c['target_a']})  →  {c['b']} ({c['target_b']})"
    lines = ["", title]
    lines += _comparison_lines(c, f"{c['common']} common cases, paired")
    for name, heading in (("improved", "largest gains"), ("regressed", "largest losses")):
        movers = c["movers"][name]
        if movers:
            rows = [[m["case"], number(m["a"]), glyph("→", "->"), number(m["b"]), percent(m["change"])] for m in movers]
            lines += ["", "  " + style(heading, "dim"), table(rows, align="<>^>>", indent=4)]
    if c["newly_failing"]:
        lines += ["", "  " + style("newly failing: ", BAD) + ", ".join(c["newly_failing"][:10])]
    lines.append("")
    return "\n".join(lines)


_STATUS_STYLE = {"accepted": OK, "rejected": BAD, "pending": WARN}


def render_list(listing: dict) -> str:
    rows = []
    scores = [e["score_mean"] for e in listing["experiments"] if e["score_mean"] is not None]
    for e in listing["experiments"]:
        flag = style(glyph("★", "*"), OK) if e["champion"] else " "
        rows.append([
            flag + " " + e["id"],
            style(e["status"], _STATUS_STYLE.get(e["status"], "dim")),
            e["target"] or "",
            number(e["score_mean"]) if e["score_mean"] is not None else (
                f"{e['cases'] - e['failed']}/{e['cases']}" if e["cases"] is not None else ""),
            percent(e["change_vs_parent"]) if e["change_vs_parent"] is not None else "",
            seconds(e["wall_max"]),
            clip(e["hypothesis"] or "", 52),
        ])
    if not rows:
        return "\n  no experiments yet: `algoflight experiment evaluate` records the first one\n"
    lines = [
        "",
        f"  {style(listing['project'], 'bold')} · {len(rows)} experiment(s) · champion {listing['champion'] or 'none'}"
        + (f"   {sparkline(scores)}" if len(scores) > 2 else ""),
        "",
        table(rows, ["  id", "status", "target", "score", "vs parent", "max time", "hypothesis"], align="<<<>>><"),
    ]
    if listing["next"]:
        lines += ["", "  " + style("next hypothesis  ", "dim") + clip(listing["next"], 100)]
    if listing["integrity"]:
        lines += ["", style(f"  WARNING: {len(listing['integrity'])} record(s) were modified after being written:", BAD)]
        lines += [f"    {p['id']}: {p['problem']}" for p in listing["integrity"]]
    lines.append("")
    return "\n".join(lines)


def render_show(record: dict) -> str:
    git = record.get("git") or {}
    machine = record.get("machine", {})
    build = record.get("build", {})
    decision = record.get("decision") or {}
    info = [
        ["status", f"{record['status']}" + (f": {decision.get('reason')}" if decision.get("reason") else "")],
        ["hypothesis", record.get("hypothesis") or glyph("–", "-")],
        ["parent", record.get("parent") or glyph("–", "-")],
        ["created", record.get("created", "")],
        ["source", f"{record['source']['hash'][:12]}  ({len(record['source']['files'])} file(s))"],
        ["git", f"{(git.get('commit') or '')[:10]}{' (dirty)' if git.get('dirty') else ''}" if git else "not a git repository"],
        ["compiler", build.get("compiler") or build.get("cmd") or ""],
        ["flags", " ".join(build.get("flags") or [])],
        ["machine", f"{machine.get('cpu')} · {machine.get('cores')} cores · {machine.get('os')} {machine.get('arch')}"],
        ["evaluation", record["eval"]["fingerprint"]],
        ["reproduce", record.get("reproduce") or ""],
    ]
    lines = ["", f"  {style(record['id'], 'bold')}  {record['target']} · {record['project']}", ""]
    lines.append(table([[style(k, "dim"), clip(v, 110)] for k, v in info]))
    lines += ["", *_measurements(record), *_failures(record)]
    if record.get("gates"):
        lines += ["", "  " + style("gates", "dim")]
        for check in record["gates"]["checks"]:
            lines.append(f"    {_mark(check['status'])} {pad(check['name'], 12)} {clip(check['detail'], 96)}")
    diff = (record.get("source") or {}).get("diff")
    if diff:
        lines += ["", style(f"  source diff against {diff['against']}: +{diff['added']} −{diff['removed']} lines "
                            f"(`algoflight experiment show {record['id']} --diff`)", "dim")]
    lines.append("")
    return "\n".join(lines)


def render_stress(result: dict) -> str:
    head = (
        f"  {style('stress', 'bold')}  {result['target']}"
        + (f" against {result['against']}" if result["against"] else f" ({result['mode']})")
        + (" · sanitizers on" if result["sanitize"] else "")
    )
    lines = ["", head, ""]
    if not result["found"]:
        lines.append(
            "  " + style(f"{glyph('✓', 'ok')} no failure", OK, "bold")
            + f" in {number(result['tested'])} inputs ({result['elapsed_s']:.1f} s)"
        )
        lines.append(style("    absence of a counterexample is evidence, not proof", "dim"))
        return "\n".join(lines + [""])
    failure = result["failure"]
    if failure.get("harness_error"):
        lines.append("  " + style("harness error", BAD, "bold") + f": {failure['detail']}")
        return "\n".join(lines + [""])
    lines.append(
        "  " + style(f"{glyph('✗', 'FAIL')} {failure['verdict']}", BAD, "bold")
        + f" after {number(result['tested'])} inputs"
        + style(f"   {failure['classification']}: {clip(failure['detail'] or '', 80)}", "dim")
    )
    shrunk = failure["shrunk"]
    if shrunk["to_bytes"] < shrunk["from_bytes"]:
        lines.append(
            f"    shrunk {number(shrunk['from_bytes'])} → {style(number(shrunk['to_bytes']) + ' bytes', 'bold')}"
            + style(f"   ({', '.join(shrunk['methods'])}; {shrunk['tests']} trial runs)", "dim")
        )
    elif not shrunk["validator"]:
        lines.append(style("    not shrunk further: add a `validator` to [judge] to enable input reduction", "dim"))
    for name in ("input", "expected", "actual"):
        text = failure.get(name)
        if text is None:
            continue
        body = text.rstrip("\n").splitlines()[:12] or [""]
        lines += ["", "  " + style(name, "dim")]
        lines += ["    " + clip(row, 110) for row in body]
    lines += [
        "",
        f"  kept as {style(failure['id'], 'bold')} in the vault" + style(f"   {failure['input_path']}", "dim"),
        style(f"    algoflight vault replay {failure['id']}     run it again", "dim"),
        style(f"    algoflight vault promote {failure['id']}    make it a permanent regression test", "dim"),
        "",
    ]
    return "\n".join(lines)


def render_bench(result: dict) -> str:
    inputs = ", ".join(result["inputs"]) if len(result["inputs"]) <= 3 else f"{len(result['inputs'])} inputs"
    lines = [
        "",
        f"  {style('benchmark', 'bold')}  {result['runs']} runs each, interleaved · {inputs}",
        "",
    ]
    single = len(result["inputs"]) == 1
    rows = []
    for row in result["commands"]:
        cells = [clip(row["label"], 40), style(seconds(row["median"]), "bold"), seconds(row["mean"])]
        if single:
            cells += [f"± {seconds(row['stdev'])}", f"{seconds(row['min'])} … {seconds(row['max'])}"]
        cells += [seconds(row["cpu_median"]), memory(row["rss_max_kb"])]
        rows.append(cells)
    headers = ["command", "median", "mean"] + (["", "range"] if single else []) + ["cpu", "peak mem"]
    lines.append(table(rows, headers, align="<>>" + ("><" if single else "") + ">>"))
    lines.append("")
    for c in result["comparisons"]:
        color = {"faster": OK, "slower": BAD}.get(c["verdict"], WARN)
        extra = f"   Mann-Whitney {p_value(c['p_mann_whitney'])}" if c["p_mann_whitney"] is not None else ""
        lines.append("  " + style(c["summary"], color, "bold") + style(extra, "dim"))
    for warning in result["warnings"]:
        lines.append(style(f"  note: {warning}", WARN))
    summed = f"; times are summed over the {len(result['inputs'])} inputs" if len(result["inputs"]) > 1 else ""
    lines.append(style(f"  wall-clock medians; 95% bootstrap intervals; one process at a time{summed}", "dim"))
    lines.append("")
    return "\n".join(lines)


def render_profile(result: dict) -> str:
    lines = [
        "",
        f"  {style('profile', 'bold')}  {result['target']} · {result['input']} · "
        f"{number(result['samples'])} samples ({result['tool']})",
        "",
    ]
    rows = [
        [f"{row['percent']:5.1f}%", clip(row["function"], 90)] for row in result["self"][:10]
    ]
    lines += ["  " + style("where the time goes (self)", "dim"), table(rows, align="><", indent=4), ""]
    rows = [
        [f"{row['percent']:5.1f}%", clip(row["function"], 90)]
        for row in result["total"][:8] if row["function"] != "main"
    ]
    if rows:
        lines += ["  " + style("heaviest call trees (inclusive)", "dim"), table(rows, align="><", indent=4), ""]
    lines.append(f"  flame graph  {result['flamegraph']}")
    lines.append(style(f"  folded stacks  {result['folded']}", "dim"))
    for warning in result["warnings"]:
        lines.append(style(f"  note: {warning}", WARN))
    lines.append("")
    return "\n".join(lines)


def render_reproduce(result: dict) -> str:
    lines = ["", f"  {style('reproduce', 'bold')}  {result['experiment']}", ""]
    if result["reproduced"]:
        lines.append(
            "  " + style(f"{glyph('✓', 'ok')} reproduced", OK, "bold")
            + f": {result['matched']}/{result['cases']} cases gave the same verdict and score"
        )
    else:
        lines.append(
            "  " + style(f"{glyph('✗', 'FAIL')} not reproduced", BAD, "bold")
            + f": {result['mismatch_count']} of {result['cases']} cases differ"
        )
        for m in result["mismatches"][:8]:
            lines.append(
                f"    {m['case']}: recorded {m['recorded']['verdict']} {number(m['recorded']['score'])}"
                f" → now {m['now']['verdict']} {number(m['now']['score'])}"
            )
    notes = list(result["notes"])
    if result["evaluation_changed"]:
        notes.append("the evaluation (cases, judge or limits) is not the one that was recorded")
    if result["compiler_changed"]:
        notes.append("a different compiler version was used than the one recorded")
    if not result["same_machine"]:
        notes.append("this is a different machine: timings are not comparable")
    if result["time_ratio"]:
        notes.append(f"total runtime {result['time_ratio']:.2f}× the recorded one")
    lines += [style(f"    {note}", "dim") for note in notes]
    lines.append("")
    return "\n".join(lines)


def render_vault_list(entries: list[dict]) -> str:
    if not entries:
        return "\n  the vault is empty: `algoflight stress` files what it finds here\n"
    rows = [
        [e["id"], style(e["status"], OK if e["status"] == "promoted" else WARN), e["target"],
         e["verdict"], e.get("classification", ""), f"{e['input_bytes']} B", clip(e.get("detail") or "", 50)]
        for e in entries
    ]
    return "\n" + table(rows, ["id", "status", "target", "verdict", "class", "input", "detail"]) + "\n"


def render_vault_entry(info: dict) -> str:
    lines = [
        "",
        f"  {style(info['id'], 'bold')}  {info['target']} · {info['verdict']} · {info.get('classification')} · {info['status']}",
        style(f"    {info.get('detail') or ''}", "dim"),
    ]
    for name in ("input", "expected", "actual"):
        text = info.get(name)
        if text is None:
            continue
        lines += ["", "  " + style(name, "dim")]
        lines += ["    " + clip(row, 110) for row in (text.rstrip("\n").splitlines()[:20] or [""])]
    if info.get("generator_command"):
        lines += ["", style(f"  regenerate: {info['generator_command']}", "dim")]
    lines += [style(f"  files: {info['input_path'].rsplit('/', 1)[0]}/", "dim"), ""]
    return "\n".join(lines)


def render_doctor(report: dict) -> str:
    lines = ["", f"  {style('doctor', 'bold')}  algoflight {report['version']}", ""]
    for check in report["checks"]:
        lines.append(f"  {_mark(check['status'])} {pad(check['name'], 16)} {check['detail']}")
    lines.append("")
    return "\n".join(lines)
