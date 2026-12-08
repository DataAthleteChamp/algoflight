# Landscape

What exists, what each project does well, and the one mechanism worth taking from it.

**How this was checked.** Licence, activity and description come from the GitHub API on
2026-12-08. "No licence detected" means GitHub found no recognised licence file, which is
not the same as "unlicensed": read the repository before reusing anything. Mechanism notes
are a reading of each project's public documentation; nothing was copied from any of them,
and AlgoFlight shares no code with them. Star counts are omitted on purpose: they date quickly.

## Solving and testing contest problems

| project | licence | what it does | mechanism we take | limitation for our purpose | how we judge it worked |
|---|---|---|---|---|---|
| [online-judge-tools/oj](https://github.com/online-judge-tools/oj) | MIT | Downloads samples, runs them, submits | `test` against input/answer file pairs with a plain exit code | Judge-facing (download, submit); last push 2024-05. We deliberately do **not** submit or scrape | `algoflight test` runs sample pairs with no configuration beyond a glob |
| [jmerle/competitive-companion](https://github.com/jmerle/competitive-companion) | MIT | Browser extension that parses problem pages and posts them to local tools | A documented local JSON hand-off between tools | Parsing contest sites is out of scope here (integrity, maintenance) | Not adopted; our case format stays plain files so such a tool could feed it |
| [agrawal-d/cph](https://github.com/agrawal-d/cph) | GPL-3.0 | VS Code extension: compile, run samples, show verdicts in the editor | Verdict vocabulary (AC / WA / RE / TLE) and one-keystroke feedback | Editor-bound; GPL, so nothing is reused | `test` prints per-verdict counts and the first failures in under a screen |
| [MikeMirzayanov/testlib](https://github.com/MikeMirzayanov/testlib) | MIT | C++ library for generators, validators, checkers | The role split **generator / validator / checker** and the checker argument order `input output answer` | A library, not a runner; needs a harness around it | A testlib checker or validator drops into `[judge]` unchanged |
| [RagnarGrootKoerkamp/BAPCtools](https://github.com/RagnarGrootKoerkamp/BAPCtools) | GPL-3.0 | Problem-setter pipeline for ICPC-style problems, sanitizer runs | Sanitizer builds as a first-class flag | Setter-side: assumes a full problem package | `--sanitize` works on `test` and `stress` with no extra setup |
| [rsalesc/rbx](https://github.com/rsalesc/rbx) | Apache-2.0 | Setter and solver CLI, stress testing | Stress as a named command with a finder loop | Young project; package-format centred | `stress` needs only solution + reference + generator |
| [kth-competitive-programming/kactl](https://github.com/kth-competitive-programming/kactl) | none detected | Reference library with stress tests per algorithm | Every library routine ships with a randomised test against a slow version | A library; its licence must be read per file | Our examples each ship generator, reference and validator |

## Heuristic contests

| project | licence | what it does | mechanism we take | limitation | how we judge it worked |
|---|---|---|---|---|---|
| [terry-u16/pahcer](https://github.com/terry-u16/pahcer) | Apache-2.0 | Runs AtCoder Heuristic Contest solutions over seeds in parallel, tracks scores | Seed-indexed cases, parallel runs, a history of results | Built around one contest series' tester conventions | Any `gen <seed>` + `scorer <in> <out>` pair works; no contest is hardcoded |
| [atcoder8/ahc-evaluation](https://github.com/atcoder8/ahc-evaluation) | none detected | Builds solution and local tester, collects score and time per seed | Build + run + collect as one step | Single-purpose, inactive since 2024-04 | `experiment evaluate` does build, run, judge, record in one command |
| [FakePsyho/psytester](https://github.com/FakePsyho/psytester) | MIT | Batch tester with a local scoreboard comparing solutions | Comparing several solutions on the same seeds | Scoreboard is means of relative scores; no significance | `compare` is paired per case with an interval and a p-value |
| [SakanaAI/ALE-Bench](https://github.com/SakanaAI/ALE-Bench) | Apache-2.0 | Benchmark of AI systems on score-based contests | Long-horizon, score-based evaluation with test feedback | A benchmark, not a workbench | Our loop exposes the same signal (per-case scores) to a human or agent |

## Measuring

| project | licence | what it does | mechanism we take | limitation | how we judge it worked |
|---|---|---|---|---|---|
| [sharkdp/hyperfine](https://github.com/sharkdp/hyperfine) | Apache-2.0 | Command-line timing with warm-up and statistics | Warm-up runs, automatic run count, relative comparison | By default runs all of one command's runs before the next command's, so drift during the session lands on one side | `benchmark` interleaves commands in random order and reports a ratio-of-medians interval |
| [andrewrk/poop](https://github.com/andrewrk/poop) | MIT | Compares commands with hardware counters and peak memory | Peak RSS beside time; first command is the baseline | Linux `perf_event_open` only | Peak RSS from `wait4` on macOS and Linux; counters are on the roadmap |
| [google/benchmark](https://github.com/google/benchmark) | Apache-2.0 | In-process C++ microbenchmarks | Distinguishing CPU time from wall time | Needs code written against its API; micro scale | Both times recorded for every run; whole-program scale only |
| [optuna/optuna-dashboard](https://github.com/optuna/optuna-dashboard) | licence file not machine-classified | Web dashboard over a study's trials | A read-only local dashboard over a store that the CLI writes | Trial-centric; no notion of correctness or champion | Dashboard pages each answer one question (see ARCHITECTURE_INSIGHTS) |

## Agent loops and context

| project | licence | what it does | mechanism we take | limitation | how we judge it worked |
|---|---|---|---|---|---|
| [karpathy/autoresearch](https://github.com/karpathy/autoresearch) | none detected | An agent edits one file, one metric decides keep or discard, git checkpoints | **Keep or discard on a single frozen metric** | Evaluation harness is trusted by convention; one metric, no significance test | Gates decide; a changed evaluator is detected by fingerprint (tested) |
| [algorithmicsuperintelligence/openevolve](https://github.com/algorithmicsuperintelligence/openevolve) | Apache-2.0 | Open implementation of evolutionary program search | Evaluator as a separate, authoritative program | A search framework: brings orchestration we do not want yet | We stay a deterministic evaluator that such a framework could call |
| [SakanaAI/ShinkaEvolve](https://github.com/SakanaAI/ShinkaEvolve) | Apache-2.0 | Sample-efficient program evolution | Rejecting near-duplicate candidates before spending evaluation | Needs an LLM in the loop | `context` lists rejected hypotheses so they are not re-tried |
| [muratcankoylan/Agent-Skills-for-Context-Engineering](https://github.com/muratcankoylan/Agent-Skills-for-Context-Engineering) | MIT | A collection of skills about context engineering | Progressive disclosure: small entry file, detail on demand | Large collection; no measurement of effect | Six skills, each under 120 lines, each naming a checkable outcome |
| [microsoft/LLMLingua](https://github.com/microsoft/LLMLingua) | not verified (API access restricted) | Prompt compression with a small model | Budgeted context | Needs a model; lossy | We summarise structured records instead: no model, nothing lost on disk |
| [Agent Skills specification](https://agentskills.io/specification) | n/a | Format: `SKILL.md` with `name` + `description` frontmatter | The format itself | Says nothing about whether a skill helps | `tests/test_skills.py` validates every skill against it |

## The gap

Each of these covers one slice: run samples, stress, time commands, track seeds, or drive an
agent loop. None combines **correctness testing, paired statistics, immutable experiment
records and a tamper-evident evaluator** in one local tool that works the same for a person
and for an agent. That combination is AlgoFlight.

## Name

On 2026-12-08: no package named `algoflight` on PyPI, npm or crates.io (all three returned
404), and a GitHub repository search for "algoflight" returned no results. A trademark
search has **not** been done and should be before public release.
