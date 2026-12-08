<p align="center">
  <img src="assets/wordmark.svg" alt="AlgoFlight" width="240">
</p>

<p align="center">
  <b>Engineer algorithms. Measure everything.</b><br>
  The open-source algorithm engineering lab for humans and AI agents.
</p>

<p align="center">
  <img src="assets/hero.png" alt="AlgoFlight dashboard: current champion, score trajectory across experiments, and experiment history" width="100%">
</p>

AlgoFlight tells you, with evidence, whether your algorithm is **correct** and whether your
last change made it **better**. One local command-line tool. No account, no network, no AI required.

```sh
git clone https://github.com/DataAthleteChamp/algoflight.git && cd algoflight
uv tool install .      # or: pipx install .   (Python 3.11+, a C++ compiler, macOS or Linux)
algoflight demo        # the whole workflow on real code in under a minute
```

## What it does

- **Breaks your solution.** `stress` hunts for a failing input against a slow reference, then shrinks it. In the demo: found on the 5th input, reduced to 8 bytes.
- **Proves "faster".** `benchmark` interleaves runs and gives the speed-up with a confidence interval, or says there is no measurable difference.
- **Judges every change.** `experiment evaluate` compares case by case and promotes, rejects or holds. Rejected ideas stay on record, with the reason.
- **Keeps the referee honest.** Scorer, test cases and records are hashed. A changed evaluator is flagged, not trusted.
- **Reproduces and shares.** `reproduce` rebuilds an experiment from its source snapshot. `capsule` exports the evidence as [one file](assets/screenshots/capsule.png).

<p align="center">
  <img src="assets/strip.png" alt="Experiments with quality gates and provenance; a case-by-case comparison; the counterexample vault" width="100%">
</p>

```
$ algoflight experiment evaluate v4 -m "a strip-tour start gives the local search a better basin"

  against exp-003 (champion)
    +2.06% mean score   95% CI [+1.40%, +2.70%]   p < 0.0001
    6 better · 34 worse · 0 same

  ▼ rejected: champion stays exp-003
```

## The loop

```sh
algoflight experiment new "what you expect to improve, and why"
algoflight test                   # still correct?
algoflight experiment evaluate    # measure, record, gate
algoflight context                # the state in a few hundred tokens, for you or your agent
algoflight dashboard              # everything above, in the browser
```

Every command takes `--json` and returns a stable exit code, so a coding agent uses the same
gates you do. It never submits to a judge, and [whether AI help is allowed](docs/compliance.md)
stays your call.

## More

[Quick start](docs/quickstart.md) · [Configuration](docs/configuration.md) ·
[How the statistics work](docs/statistics.md) · [Architecture](docs/architecture.md) ·
[Agent Skills](skills/) · [Roadmap](docs/roadmap.md) · [Contributing](CONTRIBUTING.md)

Alpha (0.1). Screenshots and numbers are from a real demo run. Not a sandbox: do not evaluate
code you do not trust. MIT licensed.
