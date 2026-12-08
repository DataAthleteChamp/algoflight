# Contributing

Thank you for considering it. The most valuable contributions, in order:

1. **A bug report with the command that fails** and the output of `algoflight doctor --json`.
2. **A counterexample to our statistics**: data where a verdict is wrong or misleading.
3. Fixes and features from [docs/roadmap.md](docs/roadmap.md).

## Setup

```sh
git clone https://github.com/DataAthleteChamp/algoflight.git && cd algoflight
uv venv && uv pip install -e . pytest hypothesis ruff
.venv/bin/pytest
.venv/bin/ruff check src tests
```

You need Python 3.11+ and a C++ compiler. Details: [docs/development.md](docs/development.md).

## Ground rules

- Read [AGENTS.md](AGENTS.md): it applies to people too. In particular, no invented
  numbers, no runtime dependencies without a recorded reason, no network code.
- Every behaviour change needs a test that fails without it.
- Keep pull requests to one topic. Say what you measured and how.
- Do not include problem statements, tests or solutions from any ongoing contest, or
  anything you do not have the right to publish under the MIT licence.
- If an AI assistant wrote part of your change, you are still its author: you have read it,
  run it, and can explain it.

## Example contributions

- *Small:* `algoflight vault promote --all` (loop in `cli.py`, one test in `test_integration.py`).
- *Medium:* a Rust example target under `examples/` using `cmd` / `build` / `watch`.
- *Larger:* `perf stat` counters in `bench.py`, with a parser test from recorded output.

## Reporting security problems

See [SECURITY.md](SECURITY.md). Please do not open a public issue for those.
