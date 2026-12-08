# Product specification and status

## The product in one line

A local tool that produces *evidence* about algorithms: is it correct, is it better, can
that be reproduced.

## Who it is for

Competitive programmers, C++ developers, optimisation researchers, quantitative and systems
engineers, and the coding agents they work with. It must be fully useful with no AI.

## Principles

1. The evaluator is the authority for numbers.
2. Correctness outranks performance.
3. Every claim carries its uncertainty and its method.
4. Failures are kept: rejected experiments and failing inputs are assets.
5. Local, private, no network. Sharing is an explicit act by a person.
6. Small surface, plain files, no required services.

## MVP scope and where it stands (v0.1)

| # | scope | status | evidence |
|---|---|---|---|
| 1 | Initialisation and environment checks | done | `init`, `doctor`; `test_init_and_doctor` |
| 2 | C++ compilation and deterministic execution | done | header-aware build cache, kernel-accounted timing |
| 3 | Correctness and stress testing | done | `test`, `stress`, sanitizers, shrinking; 4 end-to-end tests |
| 4 | Reproducible benchmark comparisons | done | `benchmark`, `compare`, `reproduce` |
| 5 | Experiment history and champion tracking | done | immutable records, journal, gates, holdout |
| 6 | Counterexample preservation | done | vault, `replay`, `promote` |
| 7 | A working local dashboard | done, 5 pages | Overview, Experiments, Compare, Counterexamples, Performance |
| 8 | A small set of useful agent skills | written, **effect unmeasured** | 6 skills, spec-validated |
| 9 | A complete runnable example | done | `algoflight demo` |
| 10 | Real screenshots and documentation | done | `assets/`, `docs/` |

## Deliberately not in v0.1

Tokens and Research dashboard pages (no real data to show), container sandboxing, hardware
counters, interactive problems, git-worktree orchestration, an MCP server, a PyPI release.
See `roadmap.md`.

## Acceptance test for a release

From a fresh checkout on a machine with Python 3.11+ and a C++ compiler:
`pip install . && algoflight doctor && algoflight demo` completes with exit code 0, the
test suite passes, and the dashboard shows the demo's four experiments.
