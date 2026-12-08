"""`algoflight demo`: the whole workflow on two small original problems.

It copies the bundled examples into a fresh directory and then runs ordinary
`algoflight` commands, printing each one first, so everything on screen can be
retyped by hand. All numbers are measured on this machine during the run;
nothing is canned.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from . import ui
from .errors import AlgoFlightError


def run_demo(folder: Path, force: bool = False, fast: bool = False) -> int:
    from . import api, cli
    from .config import load_project
    from .profile import available_profiler
    from .runner import execute

    source = cli.examples_dir()
    if source is None:
        raise AlgoFlightError("the bundled examples were not found in this installation")
    if folder.exists() and any(folder.iterdir()):
        if not force:
            raise AlgoFlightError(f"{folder} already exists (use --force to replace it)")
        shutil.rmtree(folder)
    for name in ("window-sum", "courier"):
        shutil.copytree(source / name, folder / name, ignore=shutil.ignore_patterns(".algoflight"))

    def heading(text: str) -> None:
        print("\n" + ui.style(f"━━ {text} ", "bold") if ui.UNICODE else f"\n== {text} ==")

    def say(text: str) -> None:
        print(ui.style(f"   {text}", "dim"))

    def step(project: str, *args: str, expect: tuple[int, ...] = (0,)) -> int:
        shown = " ".join(f'"{a}"' if " " in a else a for a in args)
        print("\n" + ui.style("$ ", "green", "bold") + ui.style(f"algoflight {shown}", "bold"))
        code = cli.main([args[0], "-C", str(folder / project), *args[1:]] if args[0] not in ("experiment",)
                        else [args[0], args[1], "-C", str(folder / project), *args[2:]])
        if code not in expect:
            raise AlgoFlightError(f"demo step `algoflight {shown}` ended with exit code {code}")
        return code

    print("\n" + ui.style("AlgoFlight demo", "bold") + f"  ·  working in {folder}")
    say("Two small problems written for this project. Every number below is measured now, on this machine.")

    heading("1 · A correct solution, and one with a boundary bug")
    say("window-sum: largest sum of a segment with at most k elements. main.cpp is O(n); naive.cpp is the reference.")
    step("window-sum", "test", *(("--seeds", "1-8") if fast else ()))
    say("buggy.cpp is main.cpp with the window one element too wide. Differential testing against naive.cpp:")
    step("window-sum", "stress", "buggy", "--seeds", "300" if fast else "1000", expect=(1,))
    say("The failing input is in the vault. Make it a permanent regression test:")
    step("window-sum", "vault", "promote", "cx-001")
    say("From now on every test run includes it. The buggy version cannot come back unnoticed:")
    step("window-sum", "test", "buggy", "--files", "tests/**/*.in", expect=(1,))

    heading("2 · Is the fast solution actually faster? By how much?")
    say("Interleaved runs on identical inputs, medians, and a bootstrap confidence interval:")
    step("window-sum", "benchmark", "naive", "main", "--seeds", "1" if fast else "1-3", *(("--runs", "8") if fast else ()))

    heading("3 · A heuristic, improved one hypothesis at a time")
    say("courier: a small travelling-salesman family, lower tour length is better. Each experiment states a")
    say("hypothesis, is measured on the same 40 cases, and must pass the quality gates to become champion.")
    step("courier", "experiment", "evaluate", "v1", "-m", "baseline: nearest-neighbour construction")
    step("courier", "experiment", "new", "2-opt removes the crossing edges nearest neighbour leaves behind")
    step("courier", "experiment", "evaluate", "v2")
    step("courier", "experiment", "evaluate", "v3", "-m", "Or-opt relocates stops that 2-opt cannot move", expect=(0, 1))
    say("Not every idea works. This one is measured exactly like the others, and the gates decide:")
    step("courier", "experiment", "evaluate", "v4", "-m",
         "a strip-tour start gives the local search a better basin than nearest neighbour", expect=(0, 1))
    step("courier", "experiment", "list")

    heading("4 · Evidence you can check and share")
    say("Rebuild the champion from its recorded source snapshot and measure it again:")
    step("courier", "reproduce", "champion", expect=(0, 1))
    if available_profiler():
        project = load_project(folder / "courier")
        generator = api.build(project, "gen")
        large = folder / "courier" / "large.in"
        execute(generator.argv + ["7", "1200" if fast else "2000"], stdout=large, timeout=60)
        say("Where does the champion spend its time? (a 2 000-stop instance, so there is something to sample)")
        champion = api.list_experiments(project)["champion"]
        target = next(e["target"] for e in api.list_experiments(project)["experiments"] if e["id"] == champion)
        try:
            step("courier", "profile", target, "--input", str(large))
        except AlgoFlightError as exc:
            say(f"profiling skipped: {exc}")
    else:
        say("profiling skipped: no supported profiler on this machine (sample on macOS, perf on Linux)")
    step("courier", "capsule", "champion")
    say("And the compact summary an agent, or you next week, would start from:")
    step("courier", "context")

    print("\n" + ui.style("That is the loop.", "bold") + " Look at it in the dashboard:")
    print(ui.style(f"\n  algoflight dashboard -C {folder / 'courier'}\n", "green"))
    return 0
