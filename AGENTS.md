# AGENTS.md

Rules for anyone, human or agent, changing this repository. Keep this file short.

## What this project is

AlgoFlight: a local tool that produces evidence about algorithms (correct? better?
reproducible?). Python 3.11+, standard library only at runtime. Read `docs/SPEC.md` for
scope and `docs/architecture.md` for the layout before changing code.

## Hard rules

1. **Never invent a number.** Every figure in output, docs, README or launch material comes
   from a run of this code. If you did not measure it, do not write it.
2. **Never report a feature as done unless its test passes.** Run `.venv/bin/pytest`.
3. **No runtime dependencies** without an entry in `research/DESIGN_DECISIONS.md`.
4. **No network code, no judge integration, no submission, no scraping.** Ever.
5. **No material from ongoing contests** and nothing copied from the owner's private
   repositories. Examples are original problems.
6. **Do not publish.** No `git push`, no package upload, no repository creation without the
   owner's explicit instruction in the current conversation.
7. Screenshots and recordings are captured from a real run (`docs/development.md`).

## Workflow

```sh
uv venv && uv pip install -e . pytest hypothesis ruff
.venv/bin/pytest && .venv/bin/ruff check src tests
algoflight demo /tmp/af-demo --force      # the end-to-end check a user would run
```

- `api.py` functions return dicts and never print; `render.py` turns dicts into text.
- New behaviour gets a test that fails without it. Statistics tests use hand-derived values.
- User-supplied text reaches HTML only via `textContent`.
- One focused commit per change, imperative subject, body says why.

## Checkpoint (update when it changes)

- **State (2026-12-08):** v0.1 MVP complete locally; 46 Python tests and the browser smoke
  test pass on macOS arm64. Not published anywhere.
- **Not verified:** Linux (CI workflow written, never run); live `perf` profiling; skills
  loaded inside a real agent; whether skills help.
- **Open decisions for the owner:** dashboard stack (D3 in `research/DESIGN_DECISIONS.md`),
  trademark check on the name, when to publish.
- **Next highest-value step:** run the suite on Linux, then `perf stat` counters in
  `benchmark` (see `docs/roadmap.md`).
