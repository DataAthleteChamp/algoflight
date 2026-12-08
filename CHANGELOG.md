# Changelog

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions follow
semantic versioning once 1.0 is reached; before that, minor versions may break things.

## [0.1.0] - unreleased

First working version. Source is public on GitHub; there is no tagged release or package yet.

### Added
- `test`: run a solution on file and generated cases; diff, checker and scorer judging;
  wall time, CPU time and peak memory per case; `--sanitize` builds.
- `stress`: differential testing against a reference with a size ramp; shrinking by
  generator size and by validator-guarded delta debugging.
- Counterexample vault: `vault`, `vault show`, `vault replay`, `vault promote`.
- `benchmark`: interleaved timing with a bootstrap interval on the ratio of medians.
- `experiment new / evaluate / list / show / accept / reject`: immutable experiment records
  with parent, hypothesis, source snapshot and diff; append-only journal; quality gates
  (correctness, evaluation fingerprint, objective, runtime, locked holdout).
- `compare`: paired per-case comparison with an exact Wilcoxon signed-rank test.
- `reproduce`: rebuild from the recorded snapshot and re-measure.
- `profile`: `sample` (macOS) and `perf` (Linux) to folded stacks and a flame graph.
- `context`: compact research summary with a labelled token estimate and `--budget`.
- `capsule`: shareable HTML or Markdown report of an experiment against its baseline.
- `dashboard`: read-only local web UI (Overview, Experiments, Compare, Counterexamples,
  Performance), dark and light.
- `demo`, `doctor`, `init`, `skills`.
- Six Agent Skills; two original example problems; `research/` notes.
- Declared compliance policy with best-effort refusal for detected agents.

### Known limits
- Developed on macOS arm64; tests and the demo also pass on Linux in CI. The Linux `perf`
  profiling path is tested against sample output, not a live run.
- Process isolation is not a sandbox; memory limits are checked after the run.
