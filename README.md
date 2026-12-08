<p align="center">
  <img src="assets/wordmark.svg" alt="AlgoFlight" width="260">
</p>

<p align="center"><b>Engineer algorithms. Measure everything.</b></p>

<p align="center">
The open-source algorithm engineering lab for humans and AI agents.<br>
Stress-test, benchmark, profile and reproduce every improvement.
</p>

---

AlgoFlight is a local command-line tool that tells you, with evidence, whether your
algorithm is **correct** and whether your latest change made it **better**. It finds the
input that breaks your solution and shrinks it, compares variants case by case with
confidence intervals, and keeps every experiment as a tamper-evident record. It needs no
account, no network and no AI. If you do use a coding agent, AlgoFlight is what makes it
prove its claims.

![The AlgoFlight dashboard: champion, score trajectory and experiment history](assets/screenshots/overview.png)

<sub>Real screenshot of `algoflight dashboard` after `algoflight demo`. Nothing here is a mock-up.</sub>

<details>
<summary><b>More screenshots</b>: experiments, compare, counterexamples, performance, a shareable capsule</summary>

<br>

| Every experiment, with its gates and provenance | Two experiments, case by case |
|---|---|
| ![Experiments page](assets/screenshots/experiments.png) | ![Compare page](assets/screenshots/compare.png) |

| The counterexample vault | Where the time goes |
|---|---|
| ![Counterexamples page](assets/screenshots/counterexamples.png) | ![Performance page](assets/screenshots/performance.png) |

| A capsule: one experiment as a single shareable file | Light theme |
|---|---|
| ![Experiment capsule](assets/screenshots/capsule.png) | ![Overview in the light theme](assets/screenshots/overview-light.png) |

A short recorded walkthrough of the dashboard:

![Dashboard walkthrough](assets/demo.gif)

</details>

## Install

Requires Python 3.11+ and a C++ compiler on macOS or Linux (Windows: use WSL).
There are no Python dependencies.

```sh
git clone https://github.com/DataAthleteChamp/algoflight.git && cd algoflight
uv tool install .        # or: pipx install .   or: pip install .
algoflight doctor        # checks compiler, sanitizers, profiler, timing noise
```

> AlgoFlight is not on PyPI yet. Install from a checkout for now.

## One-command demo

```sh
algoflight demo
```

No API key, well under a minute on a recent laptop (33 s on the development machine). It copies two small original problems into `./algoflight-demo`
and runs the real workflow on them, printing each command so you can retype it:

1. finds a planted boundary bug by differential testing and shrinks the failing input
2. turns that input into a permanent regression test
3. measures a fast solution against a naive one
4. improves a routing heuristic over four experiments, one of which gets **rejected**
5. reproduces the champion from its source snapshot, profiles it, exports a report

Then `algoflight dashboard -C algoflight-demo/courier` shows the result.

## What it does

**Finds the input that breaks your code, then makes it small.**

```
$ algoflight stress buggy --seeds 1000

  ✗ WA after 5 inputs   wrong-answer: token 1: got '2', expected '1'
    shrunk 11 → 8 bytes   (generator size, delta debugging; 35 trial runs)

  input
    2 1
    1 1

  expected
    1

  actual
    2

  kept as cx-001 in the vault   .algoflight/vault/cx-001/input.txt
```

Random inputs against a slow reference, small sizes first, sanitizers on request
(`--sanitize`). Shrinking keeps inputs well-formed by checking them with your validator.
Every counterexample goes to a vault; `algoflight vault promote cx-001` makes it a test
that runs forever.

**Answers "is it faster?" with an interval, not a feeling.**

```
$ algoflight benchmark naive main --seeds 1-3

  command    median      mean       cpu  peak mem
  naive    235.4 ms  235.4 ms  229.8 ms    1.8 MB
  main      19.0 ms   18.9 ms   13.6 ms    1.9 MB

  main is 10.86× faster than naive [10.74×, 10.97×]
```

Runs are interleaved in random order, one process at a time; the verdict is a ratio of
medians with a 95% bootstrap interval. When the difference is inside the noise, it says so.

**Treats every change as an experiment with a verdict.**

```
$ algoflight experiment evaluate v4 -m "a strip-tour start gives the local search a better basin"

  against exp-003 (champion)
    +2.06% mean score   95% CI [+1.40%, +2.70%]   p < 0.0001
    6 better · 34 worse · 0 same   mean 9 092.1 → 9 306.0

  gates
    ✓ correctness  all 40 cases passed
    ✓ evaluation   measured the same way as exp-003
    ✗ objective    +2.06% mean score change over 40 paired cases (p < 0.0001)

  ▼ rejected: champion stays exp-003
```

Scores are compared per case on identical cases. A candidate becomes champion only by
passing the quality gates; a failed correctness gate cannot be overridden. Rejected ideas
stay in the history, with the reason.

**Notices when the referee changes.** Scorer, checker, generator, cases and limits are
hashed into every record. Edit the scorer and the next experiment is flagged as not
comparable instead of quietly "improving". Records themselves are hashed into an
append-only journal, and `algoflight doctor` verifies them.

**Reproduces what it recorded.** Each experiment stores a snapshot of the exact source it
measured. `algoflight reproduce exp-003` rebuilds it and checks every case again.

**Shows where the time goes.** `algoflight profile` drives the platform sampler (`sample`
on macOS, `perf` on Linux) and writes a self-contained flame graph.

**Hands over the state in a few hundred tokens.** `algoflight context` prints champion,
accepted and rejected hypotheses, bottleneck and next step: enough for a colleague or a
coding agent to continue, without dumping logs.

**Exports a report worth attaching.** `algoflight capsule` writes one experiment against
its baseline as a self-contained HTML page or as Markdown for a pull request
([example](assets/screenshots/capsule.png)). No source code unless you ask; local paths
are scrubbed; nothing is uploaded.

All numbers above are from one demo run on an Apple M1 Pro. Yours will differ; that is the point.

## The loop

```sh
algoflight experiment new "cache distances: hypot is 74% of the profile"   # say what you expect
# ... edit code ...
algoflight test                      # still correct?
algoflight experiment evaluate       # measure, record, gate: promoted, rejected or held
algoflight context                   # where things stand
```

Every command takes `--json`. Exit codes are stable: `0` fine, `1` bad news (a failing
test, a counterexample, a rejected candidate), `2` could not run, `3` refused by policy.

## Your own problem

```sh
algoflight init            # writes a commented algoflight.toml
```

You describe targets (solution, reference, generator, scorer or checker, validator), cases
(files and/or seeds) and limits. C, C++ and Python build themselves; anything else is a
`cmd` with an optional `build`. See [docs/configuration.md](docs/configuration.md).
Loose files work without any configuration:

```sh
algoflight stress fast.cpp --against slow.cpp --gen gen.cpp --gen-args "{seed} {size}"
```

## With coding agents

AlgoFlight has no model inside and makes no API calls. An agent uses it the way you do:
stable commands, JSON output, exit codes. Six short [Agent Skills](skills/) teach the
procedures agents tend to skip (state a hypothesis, test before measuring, quote the
verdict). Whether those skills measurably help has not been tested yet, and we say so.

**Contests and coursework.** Whether AI help is allowed is set by the rules of your contest,
course or employer, not by this tool. Declare it in `[compliance]`; with
`ai_assistance = "forbidden"` AlgoFlight refuses to run for a detected agent. It never
submits to a judge, scrapes anything or fetches hidden tests. Read
[docs/compliance.md](docs/compliance.md), including what it cannot enforce.

## How it is built

```
algoflight.toml ──► build (cached by source + headers + compiler + flags)
                      │
     cases ──► run each case: wall, CPU, peak RSS (kernel accounting) ──► judge
                      │                                                    │
                      ▼                                                    ▼
        .algoflight/runs/exp-NNN.json  (immutable, hashed)        quality gates
        .algoflight/journal.jsonl      (append-only)          promote / reject / hold
                      │
        CLI · --json · dashboard (read-only, 127.0.0.1) · capsules
```

Plain files, no database, no daemon. Details: [docs/architecture.md](docs/architecture.md)
and how the statistics work, with their limits: [docs/statistics.md](docs/statistics.md).
Why it is built this way, and what it learned from existing tools and papers:
[research/](research/).

## Status and limits

Version 0.1, alpha. What is true today:

- Developed on macOS (Apple Silicon). The test suite and the demo also pass on Linux in CI
  (Ubuntu, GCC, Python 3.11 and 3.13). The `perf` profiling path has only been tested
  against sample output, not a live run.
- Isolation is **not** a sandbox: candidates get a scrubbed environment, a scratch
  directory and a time limit. Do not run code you do not trust. Container execution is planned.
- The memory limit is checked after the run, not enforced during it.
- Interactive problems, hardware counters, git-worktree workflows and token accounting
  dashboards are not built. See [docs/roadmap.md](docs/roadmap.md).

## Contributing

Bug reports with a failing command are the most useful thing you can send. See
[CONTRIBUTING.md](CONTRIBUTING.md) and the [roadmap](docs/roadmap.md). MIT licensed.
