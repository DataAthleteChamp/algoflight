# Architecture

```
src/algoflight/
  cli.py          argparse front end; every command: text or --json, stable exit codes
  render.py ui.py result dict -> terminal text
  api.py          operations: test, evaluate_experiment, compare, reproduce, decide
  gates.py        deterministic promotion rules
  evaluate.py     cases, judging (diff / checker / score), evaluation fingerprint
  runner.py       one child process: timeout, wall, CPU, peak RSS; parallel map
  build.py        compile cache keyed by compiler + flags + source and header contents
  store.py        runs/*.json (immutable), objects/ (snapshots), journal.jsonl
  compare.py stats.py   paired comparison, bootstrap, Wilcoxon, Mann-Whitney
  stress.py shrink.py vault.py   differential testing, delta debugging, counterexamples
  bench.py        interleaved timing
  profile.py      sample / perf -> folded stacks -> flame graph
  context.py      compact research summary; bundled skills lookup
  capsule.py      shareable HTML / Markdown export
  dashboard.py    read-only local HTTP API + static frontend (web/)
  demo.py doctor.py
```

## Layers

1. **Execution** (`runner`, `build`, `evaluate`). Knows nothing about experiments. Given a
   built target, cases and a judge, returns one record per case.
2. **Evidence** (`store`, `compare`, `stats`, `gates`). Records are written once. Anything
   mutable (champion, decisions, next hypothesis) is an event appended to the journal;
   current state is a replay of that log.
3. **Surfaces** (`cli`, `dashboard`, `capsule`, `context`). All read the same dicts. None
   computes a number the layers below did not produce.

## An experiment record

`.algoflight/runs/exp-007.json`, schema 1:

```
id, parent, hypothesis, created, tag, usage (tokens, or null)
source   { hash, entry, files: {path: sha256}, diff vs parent }
build    { compiler, flags, variant }
eval     { fingerprint, objective, judge: {mode, limits, program hashes}, cases: {seeds, files, generator} }
git      { commit, branch, dirty }      machine { cpu, cores, os, arch, python }
compliance { ai_assistance, contest, actor, agent_env }
summary  { cases, verdicts, failed, score_*, wall_*, cpu_mean, rss_max_kb }
cases    [ { case, seed, verdict, score, wall_s, cpu_s, rss_kb, detail } ]
gates    { decision, reason, checks: [ {name, status, detail} ] }
vs_parent, holdout (summary + cases, shown only as a summary), reproduce
```

No hostname, username or absolute home path is recorded.

## Integrity

- `objects/<sha256>` holds the exact bytes of every source file an experiment measured.
- `journal.jsonl` gets a `recorded` event with the SHA-256 of the record file. `doctor`,
  `experiment list` and the dashboard re-hash and report mismatches.
- The **evaluation fingerprint** covers judge programs (by source hash), limits, generator
  and case set. Comparisons across fingerprints are flagged; the gates hold such candidates.

This is tamper *evidence*, not tamper *proofing*: someone with write access can delete the
store or rewrite both a record and the journal. It catches accidents and quiet edits.

## Isolation

Candidates (the code under test) run with an allow-listed environment (`PATH`, locale,
`TMPDIR`, sanitizer options, plus `[sandbox] env`), in a scratch directory under
`.algoflight/tmp/`, in their own process group, killed at 1.25× the time limit.
Generators, scorers and checkers are treated as trusted project code.

**This is not a security boundary.** A candidate can still read your files and use the
network. Git worktrees, which some agent workflows use for isolation, are not one either:
they separate edits, not privileges. Run untrusted code in a container or VM.

## Dashboard

`dashboard.py` serves five GET routes on 127.0.0.1 and a static frontend. No route writes
or executes anything; requests with a non-local `Host` header are refused; a
Content-Security-Policy restricts the page to its own origin. The frontend is plain
JavaScript with hand-written SVG charts and has no build step.

| route | returns |
|---|---|
| `/api/state` | experiments, champion, vault summary, latest profile, context |
| `/api/experiment/<id>` | one full record with its decision |
| `/api/compare?a=&b=` | paired comparison with per-case rows |
| `/api/vault/<id>` | one counterexample |
| `/profiles/<file>.html` | a flame graph written by `profile` |
