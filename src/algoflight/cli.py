"""The `algoflight` command line.

Conventions every subcommand follows:

* human-readable text on stdout by default, `--json` for the same result as JSON
* progress on stderr, and only when stderr is a terminal
* exit 0 = done and fine, 1 = done and the answer is bad news (a test failed,
  a counterexample exists, a candidate was rejected), 2 = could not run,
  3 = refused by the project's compliance policy
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from importlib import resources
from pathlib import Path

from . import __version__, api, render, ui
from .config import CONFIG_NAME, Project, load_project
from .errors import AlgoFlightError, BuildError, ComplianceError
from .provenance import detected_agent
from .runner import kill_all, raise_stack_limit

EPILOG = """\
the loop:
  algoflight experiment new "what you expect to improve, and why"
  algoflight experiment evaluate          measure, record, gate, promote or reject
  algoflight context                      where things stand, in a few hundred tokens

start here:
  algoflight demo                         a complete worked example, no API key needed
  algoflight init                         set up the current directory
"""

INIT_TEMPLATE = """\
# AlgoFlight project file. Reference: docs/configuration.md

[project]
name = "{name}"
objective = "none"            # "minimize" | "maximize" for score-based problems, else "none"
solution = "main"             # the target commands use when you name none

[targets]                     # name = "source file"  (C/C++ and Python build themselves)
main = "main.cpp"
# brute = "brute.cpp"
# gen = "gen.cpp"
# other = {{ cmd = "java -cp build Main", build = "javac -d build Main.java", watch = ["*.java"] }}

[cases]
files = "tests/**/*.in"       # inputs; a sibling .ans / .out file is the expected answer
# generator = "gen"           # invoked as: gen <generator_args>, prints one input
# generator_args = ["{{seed}}", "{{size}}"]
# seeds = "1-50"
# holdout_seeds = "1001-1050" # locked set: only consulted when promoting a champion

[judge]
time_limit = 2.0              # seconds, wall clock
# memory_limit_mb = 1024
# reference = "brute"         # trusted solution that supplies missing answers
# checker = "checker"         # checker <input> <output> [<answer>], exit 0 = accepted
# scorer = "scorer"           # scorer <input> <output>, prints the score
# validator = "validator"     # reads an input on stdin, exit 0 = well-formed (enables shrinking)

[gates]
min_improvement = 0.0         # relative gain a new champion must show, e.g. 0.005 = 0.5 %
alpha = 0.05                  # significance level for "improved" / "regressed"

[compliance]
# Whether AI assistance is permitted is decided by the rules of your contest or
# employer, not by this tool. State it; see docs/compliance.md.
ai_assistance = "unspecified" # "allowed" | "forbidden" | "unspecified"
"""


def examples_dir() -> Path | None:
    packaged = resources.files("algoflight").joinpath("_examples")
    if packaged.is_dir():
        return Path(str(packaged))
    checkout = Path(__file__).resolve().parents[2] / "examples"
    return checkout if checkout.is_dir() else None


def _emit(args, result, renderer) -> None:
    if args.json:
        print(json.dumps(result, indent=1, default=str))
    else:
        print(renderer(result))


def _project(args) -> Project:
    project = load_project(getattr(args, "project", None))
    if project.ai_policy() == "forbidden" and args.command not in ("doctor",):
        marker = detected_agent()
        if marker:
            raise ComplianceError(
                f"this project declares ai_assistance = \"forbidden\" and an AI coding agent "
                f"appears to be driving this shell ({marker} is set). Refusing to run.\n"
                "If a person is typing, unset that variable; see docs/compliance.md."
            )
    return project


def _progress(args) -> ui.Progress:
    return ui.Progress(enabled=False if args.json else None)


# commands


def cmd_init(args) -> int:
    folder = Path(args.dir or ".").resolve()
    if args.example:
        source = examples_dir()
        if source is None or not (source / args.example).is_dir():
            names = ", ".join(sorted(p.name for p in source.iterdir() if p.is_dir())) if source else "none found"
            raise AlgoFlightError(f"unknown example '{args.example}' (available: {names})")
        if folder.exists() and any(folder.iterdir()) and not args.force:
            raise AlgoFlightError(f"{folder} is not empty (use --force to copy into it anyway)")
        shutil.copytree(source / args.example, folder, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns(".algoflight", "__pycache__"))
        print(f"\n  copied the '{args.example}' example to {folder}\n  next: cd {folder} && algoflight test\n")
        return 0
    config = folder / CONFIG_NAME
    if config.exists() and not args.force:
        raise AlgoFlightError(f"{config} already exists (use --force to overwrite)")
    folder.mkdir(parents=True, exist_ok=True)
    config.write_text(INIT_TEMPLATE.format(name=folder.name))
    print(f"\n  wrote {config}\n  next: edit [targets] and [cases], then run `algoflight doctor`\n")
    return 0


def cmd_doctor(args) -> int:
    from .doctor import doctor

    report = doctor(load_project(args.project))
    _emit(args, report, render.render_doctor)
    return 1 if any(check["status"] == "fail" for check in report["checks"]) else 0


def cmd_test(args) -> int:
    project = _project(args)
    progress = _progress(args)
    try:
        record = api.test(
            project, args.target, seeds=args.seeds, files=args.files, jobs=args.jobs,
            time_limit=args.time_limit, sanitize=args.sanitize, progress=progress,
        )
    finally:
        progress.clear()
    _emit(args, record, render.render_test)
    return 1 if record["summary"]["failed"] else 0


def cmd_stress(args) -> int:
    from .stress import stress

    project = _project(args)
    start, count = 1, 1000
    if args.seeds:
        spec = str(args.seeds)
        if "-" in spec:
            low, high = spec.split("-", 1)
            start, count = int(low), int(high) - int(low) + 1
        else:
            count = int(spec)
    progress = _progress(args)
    try:
        result = stress(
            project, args.target, against=args.against, generator=args.gen,
            generator_args=args.gen_args.split() if args.gen_args else None,
            count=count, start_seed=start, time_budget=args.time, jobs=args.jobs,
            sanitize=args.sanitize, shrink=not args.no_shrink, shrink_time=args.shrink_time,
            time_limit=args.time_limit, progress=progress,
        )
    finally:
        progress.clear()
    _emit(args, result, render.render_stress)
    return 1 if result["found"] else 0


def cmd_benchmark(args) -> int:
    from .bench import bench

    project = _project(args)
    progress = _progress(args)
    try:
        result = bench(
            project, args.commands, inputs=args.input, seeds=args.seeds, runs=args.runs,
            warmup=args.warmup, timeout=args.timeout, min_effect=args.min_effect, progress=progress,
        )
    finally:
        progress.clear()
    if args.save:
        Path(args.save).write_text(json.dumps(result, indent=1) + "\n")
    _emit(args, result, render.render_bench)
    return 0


def cmd_compare(args) -> int:
    project = _project(args)
    if args.candidate is None and args.baseline is not None:
        result = api.compare(project, None, args.baseline)
    else:
        result = api.compare(project, args.baseline, args.candidate or "last")
    _emit(args, result, render.render_compare)
    return 1 if args.fail_on_regression and result["verdict"] == "regressed" else 0


def cmd_experiment(args) -> int:
    project = _project(args)
    action = args.action
    if action == "new":
        result = api.set_hypothesis(project, " ".join(args.hypothesis))
        _emit(args, result, lambda r: (
            f"\n  next hypothesis recorded\n    {r['next']}\n\n"
            "  now change the code, then: algoflight experiment evaluate\n"))
        return 0
    if action == "evaluate":
        usage = None
        if args.tokens_in is not None or args.tokens_out is not None:
            usage = {"input_tokens": args.tokens_in, "output_tokens": args.tokens_out,
                     "model": args.model, "source": "reported by caller"}
        progress = _progress(args)
        try:
            record = api.evaluate_experiment(
                project, args.target, hypothesis=args.message, tag=args.tag, jobs=args.jobs,
                usage=usage, decide=False if args.no_decide else None, progress=progress,
            )
        finally:
            progress.clear()
        _emit(args, record, render.render_experiment)
        return 1 if record["status"] == "rejected" else 0
    if action == "list":
        _emit(args, api.list_experiments(project, args.limit), render.render_list)
        return 0
    if action == "show":
        record = api.show(project, args.ref)
        if args.diff and not args.json:
            diff = (record.get("source") or {}).get("diff")
            print(diff["text"] if diff and diff["text"] else "no source diff recorded for this experiment")
            return 0
        _emit(args, record, render.render_show)
        return 0
    if action in ("accept", "reject"):
        result = api.decide(project, args.ref, action == "accept", args.message)
        _emit(args, result, lambda r: f"\n  {r['id']} {r['status']} · champion is {r['champion'] or 'unset'}\n")
        return 0
    raise AlgoFlightError(f"unknown experiment action '{action}'")


def cmd_reproduce(args) -> int:
    project = _project(args)
    progress = _progress(args)
    try:
        result = api.reproduce(project, args.ref, jobs=args.jobs, progress=progress)
    finally:
        progress.clear()
    _emit(args, result, render.render_reproduce)
    return 0 if result["reproduced"] else 1


def cmd_context(args) -> int:
    from .context import build_context

    ctx = build_context(_project(args), args.budget)
    if args.json:
        print(json.dumps(ctx, indent=1))
    else:
        print(ctx["text"], end="")
        over = " (over budget: nothing more can be cut)" if ctx["over_budget"] else ""
        print(f"\n[~{ctx['tokens_estimate']} tokens, {ctx['tokens_method']}{over}]", file=sys.stderr)
    return 0


def cmd_profile(args) -> int:
    from .profile import profile

    project = _project(args)
    progress = _progress(args)
    try:
        result = profile(project, args.target, input=args.input, seed=args.seed,
                         duration=args.duration, progress=progress)
    finally:
        progress.clear()
    _emit(args, result, render.render_profile)
    return 0


def cmd_vault(args) -> int:
    from . import vault
    from .stress import replay

    project = _project(args)
    if args.action == "list":
        _emit(args, vault.list_entries(project), render.render_vault_list)
        return 0
    if args.action == "show":
        _emit(args, vault.load_entry(project, args.ref), render.render_vault_entry)
        return 0
    if args.action == "replay":
        result = replay(project, args.ref, args.target, args.sanitize)
        _emit(args, result, lambda r: (
            f"\n  {r['id']} on {r['target']}: "
            + (ui.style(f"still fails ({r['verdict']}: {r['detail']})", "red") if r["still_fails"]
               else ui.style("passes now", "green")) + "\n"))
        return 1 if result["still_fails"] else 0
    if args.action == "promote":
        result = vault.promote(project, args.ref, args.dir)
        _emit(args, result, lambda r: (
            f"\n  {r['id']} is now a regression test: {', '.join(r['files'])}\n"
            + (f"  note: {r['hint']}\n" if r["hint"] else "")))
        return 0
    raise AlgoFlightError(f"unknown vault action '{args.action}'")


def cmd_capsule(args) -> int:
    from .capsule import export_capsule

    result = export_capsule(_project(args), args.ref, baseline=args.baseline, fmt=args.format,
                            output=args.output, include_source=args.include_source)
    _emit(args, result, lambda r: (
        f"\n  capsule for {r['experiment']} written to {r['path']}\n"
        f"  {r['review']}\n"))
    return 0


def cmd_dashboard(args) -> int:
    from .dashboard import serve

    return serve(_project(args), port=args.port, open_browser=not args.no_open)


def cmd_demo(args) -> int:
    from .demo import run_demo

    return run_demo(Path(args.dir).resolve(), force=args.force, fast=args.fast)


def cmd_skills(args) -> int:
    from .context import list_skills, skills_dir

    skills = list_skills()
    if args.action == "install":
        source = skills_dir()
        if source is None:
            raise AlgoFlightError("the bundled skills directory was not found in this installation")
        destination = Path(args.dir).resolve()
        destination.mkdir(parents=True, exist_ok=True)
        for skill in skills:
            shutil.copytree(source / skill["name"], destination / skill["name"], dirs_exist_ok=True)
        result = {"installed": [skill["name"] for skill in skills], "to": str(destination)}
        _emit(args, result, lambda r: f"\n  copied {len(r['installed'])} skills to {r['to']}\n")
        return 0
    _emit(args, skills, lambda rows: "\n" + ui.table(
        [[row["name"], ui.clip(row["description"], 96)] for row in rows], ["skill", "use it when"]) + "\n")
    return 0


# parser


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="print the result as JSON")
    common.add_argument("-C", "--project", metavar="DIR", help="project directory (default: search upward from here)")

    parser = argparse.ArgumentParser(
        prog="algoflight",
        description="Engineer algorithms. Measure everything.",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"algoflight {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="<command>")

    def add(name: str, handler, help_text: str, **kwargs) -> argparse.ArgumentParser:
        p = sub.add_parser(name, parents=[common], help=help_text, description=help_text,
                           formatter_class=argparse.RawDescriptionHelpFormatter, **kwargs)
        p.set_defaults(handler=handler)
        return p

    p = add("init", cmd_init, "create algoflight.toml, or copy a bundled example")
    p.add_argument("dir", nargs="?", help="directory to set up (default: here)")
    p.add_argument("--example", metavar="NAME", help="copy a bundled example: window-sum, courier")
    p.add_argument("--force", action="store_true", help="overwrite / copy into a non-empty directory")

    add("doctor", cmd_doctor, "check the toolchain, the project file and the integrity of recorded experiments")

    def evaluation_options(p):
        p.add_argument("target", nargs="?", help="target name or source file (default: [project] solution)")
        p.add_argument("-j", "--jobs", type=int, help="cases to run in parallel (default: half the cores)")

    p = add("test", cmd_test, "run a solution on the project's cases and judge it (nothing is recorded)")
    evaluation_options(p)
    p.add_argument("--seeds", help='generated cases to use, e.g. "1-100" (overrides [cases])')
    p.add_argument("--files", help='input file glob, e.g. "tests/*.in" (overrides [cases])')
    p.add_argument("--time-limit", type=float, metavar="SEC")
    p.add_argument("--sanitize", action="store_true", help="build with AddressSanitizer and UBSan")

    p = add("stress", cmd_stress,
            "search random inputs for one that breaks a solution, then shrink it",
            epilog="examples:\n  algoflight stress --seeds 1000\n"
                   "  algoflight stress fast.cpp --against slow.cpp --gen gen.cpp --gen-args '{seed} {size}'\n"
                   "  algoflight stress --sanitize --time 60")
    evaluation_options(p)
    p.add_argument("--seeds", help='how many inputs to try (e.g. 1000), or a seed range "5000-6000"')
    p.add_argument("--time", type=float, metavar="SEC", help="keep going for this long instead of a fixed count")
    p.add_argument("--against", metavar="TARGET", help="reference solution to compare outputs with")
    p.add_argument("--gen", metavar="TARGET", help="generator (default: [cases] generator)")
    p.add_argument("--gen-args", metavar="ARGS", help='generator arguments, e.g. "{seed} {size}"')
    p.add_argument("--sanitize", action="store_true", help="build the solution with ASan + UBSan")
    p.add_argument("--no-shrink", action="store_true", help="keep the first failing input as it is")
    p.add_argument("--shrink-time", type=float, default=30.0, metavar="SEC",
                   help="time allowed for shrinking a counterexample (default 30)")
    p.add_argument("--time-limit", type=float, metavar="SEC")

    p = add("benchmark", cmd_benchmark,
            "time commands against each other with interleaved runs and confidence intervals",
            aliases=["bench"],
            epilog="each COMMAND is a target name, a source file, or a quoted command line;\n"
                   "the first one is the baseline.\n\nexamples:\n"
                   "  algoflight benchmark naive main --seeds 1-5\n"
                   "  algoflight benchmark './a.out' './b.out' --input big.txt --runs 30")
    p.add_argument("commands", nargs="+", metavar="COMMAND")
    p.add_argument("--input", action="append", metavar="FILE", help="file fed to stdin (repeatable)")
    p.add_argument("--seeds", help="generated cases to feed, e.g. 1-5")
    p.add_argument("--runs", type=int, help="measured runs per command (default: about 3 s worth, 10 to 100)")
    p.add_argument("--warmup", type=int, default=1)
    p.add_argument("--timeout", type=float, metavar="SEC")
    p.add_argument("--min-effect", type=float, default=0.01, help="smallest ratio change worth reporting (default 0.01)")
    p.add_argument("--save", metavar="FILE", help="also write the full result as JSON")

    p = add("compare", cmd_compare, "paired, per-case comparison of two recorded experiments",
            epilog="references: exp-012, 12, last, last~2, champion, best, or a tag\n"
                   "with one argument: champion vs that experiment; with none: champion vs last")
    p.add_argument("baseline", nargs="?")
    p.add_argument("candidate", nargs="?")
    p.add_argument("--fail-on-regression", action="store_true", help="exit 1 if the candidate regressed")

    p = sub.add_parser(
        "experiment", aliases=["exp"],
        help="the flight recorder: hypotheses, measured experiments, decisions",
        description="the flight recorder: hypotheses, measured experiments, decisions",
    )
    p.set_defaults(handler=cmd_experiment)
    actions = p.add_subparsers(dest="action", metavar="<action>", required=True)

    def action(name: str, help_text: str) -> argparse.ArgumentParser:
        return actions.add_parser(name, parents=[common], help=help_text, description=help_text)

    a = action("new", "state the hypothesis the next experiment will test")
    a.add_argument("hypothesis", nargs="+")
    a = action("evaluate", "measure a candidate, record it, and run the quality gates")
    evaluation_options(a)
    a.add_argument("-m", "--message", metavar="HYPOTHESIS", help="hypothesis (default: the one from `experiment new`)")
    a.add_argument("--tag")
    a.add_argument("--no-decide", action="store_true", help="record and gate, but leave the decision to a person")
    a.add_argument("--tokens-in", type=int, help="provider-reported input tokens spent producing this candidate")
    a.add_argument("--tokens-out", type=int, help="provider-reported output tokens")
    a.add_argument("--model", help="model that produced the candidate, if any")
    a = action("list", "the experiment history")
    a.add_argument("--limit", type=int)
    a = action("show", "one experiment in full")
    a.add_argument("ref", nargs="?", default="last")
    a.add_argument("--diff", action="store_true", help="print the source diff against the parent")
    for name, text in (("accept", "promote an undecided experiment to champion"),
                       ("reject", "reject an experiment, with a reason")):
        a = action(name, text)
        a.add_argument("ref", nargs="?", default="last")
        a.add_argument("-m", "--message", metavar="REASON")

    p = add("reproduce", cmd_reproduce, "rebuild an experiment from its source snapshot and re-measure it")
    p.add_argument("ref", nargs="?", default="last", metavar="EXPERIMENT_ID")
    p.add_argument("-j", "--jobs", type=int)

    p = add("context", cmd_context, "a compact summary of the research state, for a person or an agent")
    p.add_argument("--budget", type=int, metavar="TOKENS", help="trim the summary to roughly this many tokens")

    p = add("profile", cmd_profile, "sample where the time goes and write a flame graph")
    p.add_argument("target", nargs="?")
    p.add_argument("--input", metavar="FILE")
    p.add_argument("--seed", type=int)
    p.add_argument("--duration", type=float, default=30.0, metavar="SEC", help="stop sampling after this long")

    p = add("vault", cmd_vault, "the counterexample vault: failing inputs, kept as evidence")
    p.add_argument("action", nargs="?", default="list", choices=["list", "show", "replay", "promote"])
    p.add_argument("ref", nargs="?", default="last")
    p.add_argument("--target", help="replay: run this target instead of the one that failed")
    p.add_argument("--sanitize", action="store_true")
    p.add_argument("--dir", help="promote: where the regression test goes (default tests/regress)")

    p = add("capsule", cmd_capsule, "export a shareable report of one experiment against its baseline")
    p.add_argument("ref", nargs="?", default="champion")
    p.add_argument("--baseline", help="experiment to compare against (default: its parent)")
    p.add_argument("--format", choices=["html", "md"], default="html")
    p.add_argument("-o", "--output", metavar="FILE")
    p.add_argument("--include-source", action="store_true", help="embed the source diff (off by default)")

    p = add("dashboard", cmd_dashboard, "serve the local dashboard (binds to 127.0.0.1 only)")
    p.add_argument("--port", type=int, default=8642)
    p.add_argument("--no-open", action="store_true", help="do not open a browser")

    p = add("demo", cmd_demo, "run the complete worked example: find a bug, benchmark, improve a heuristic")
    p.add_argument("dir", nargs="?", default="algoflight-demo")
    p.add_argument("--force", action="store_true", help="replace an existing demo directory")
    p.add_argument("--fast", action="store_true", help="fewer cases and runs (for CI)")

    p = add("skills", cmd_skills, "list the bundled Agent Skills, or copy them somewhere")
    p.add_argument("action", nargs="?", default="list", choices=["list", "install"])
    p.add_argument("dir", nargs="?", default=".claude/skills")
    return parser


def _unknown_command(parser: argparse.ArgumentParser, argv: list[str]) -> str | None:
    """A friendlier message than argparse's for a mistyped command name."""
    import difflib

    if not argv or argv[0].startswith("-"):
        return None
    choices = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction)).choices
    if argv[0] in choices:
        return None
    close = difflib.get_close_matches(argv[0], list(choices), n=1, cutoff=0.5)
    hint = f" Did you mean `algoflight {close[0]}`?" if close else ""
    return f"unknown command '{argv[0]}'.{hint} Run `algoflight --help` for the list."


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    argv = sys.argv[1:] if argv is None else list(argv)
    problem = _unknown_command(parser, argv)
    if problem:
        print(ui.style("error: ", "red", "bold") + problem, file=sys.stderr)
        return 2
    args = parser.parse_args(argv)
    if not getattr(args, "handler", None):
        parser.print_help()
        return 0
    raise_stack_limit()
    try:
        return args.handler(args)
    except BuildError as exc:
        print(ui.style("error: ", "red", "bold") + str(exc), file=sys.stderr)
        if exc.log:
            print(exc.log, file=sys.stderr)
        return exc.exit_code
    except AlgoFlightError as exc:
        print(ui.style("error: ", "red", "bold") + str(exc), file=sys.stderr)
        return exc.exit_code
    except KeyboardInterrupt:
        kill_all()
        print("\ninterrupted", file=sys.stderr)
        return 130
    except BrokenPipeError:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
