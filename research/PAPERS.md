# Papers

One paragraph each: the claim, the mechanism we can implement, its limits, how we will know
it helped. Claims are taken from each paper's abstract (retrieved from arXiv on 2026-12-08);
read the full paper before quoting numbers. No paper text is redistributed here.

## AlphaEvolve: A coding agent for scientific and algorithmic discovery
Novikov et al., 2025. <https://arxiv.org/abs/2506.13131>

- **Claim.** An evolutionary loop in which LLMs propose code changes and automated
  evaluators score them improves algorithms on open problems and production systems.
- **Mechanism for us.** The *evaluator is the authority*: candidates are judged by programs,
  not by the model that wrote them. Implemented as quality gates over measured results.
- **Limits.** The orchestration, model ensemble and compute are not something a local tool
  should reproduce. We implement only the deterministic half.
- **Evaluation.** A candidate that fails a gate can never become champion, including by
  manual override (covered by `test_failed_correctness_cannot_be_overridden`).

## FunSearch: Mathematical discoveries from program search with large language models
Romera-Paredes et al., Nature 2023. <https://doi.org/10.1038/s41586-023-06924-6>

- **Claim.** Pairing an LLM with a systematic evaluator that rejects incorrect programs
  yields verifiable discoveries; the output is a program, so it can be inspected.
- **Mechanism for us.** Keep the *program* and its score together, permanently. Every
  experiment stores a content-addressed snapshot of the source it measured.
- **Limits.** Assumes a cheap, exact scoring function. Many real problems have noisy or
  time-dependent scores, hence paired statistics here.
- **Evaluation.** `algoflight reproduce` rebuilds from the snapshot and gets identical
  per-case scores on deterministic solvers (tested).

## Effective Harness Engineering for Algorithm Discovery with Coding Agents
Ishibashi, Yano, Oyamada, 2026. <https://arxiv.org/abs/2605.15221>

- **Claim.** Under a fixed token budget, fewer candidates with deeper thought beat many
  shallow ones; more capable models produce *evaluation hacks* (programs that exploit the
  scorer) at higher rates; agents with filesystem access need safe parallel execution.
- **Mechanisms for us.** (1) One stated hypothesis per experiment, and a context summary that
  shows rejected ones. (2) An **evaluation fingerprint** over scorer, checker, generator,
  cases and limits: a changed evaluator makes the experiment non-comparable and is held.
  (3) Candidates run with a scrubbed environment in a throwaway directory.
- **Limits.** A fingerprint catches an *edited* evaluator, not a solution that games an
  unchanged but weak scorer. A locked holdout set and validators narrow that gap; they do
  not close it. Our process isolation is not a security sandbox.
- **Evaluation.** `test_changed_scorer_is_noticed` and
  `test_candidates_do_not_inherit_the_shell_environment`.

## ALE-Bench: A Benchmark for Long-Horizon Objective-Driven Algorithm Engineering
Imajuku et al., 2025. <https://arxiv.org/abs/2506.09050>

- **Claim.** Score-based optimisation contests are a better test of iterative algorithm
  engineering than pass/fail tasks; current systems are inconsistent across problems.
- **Mechanism for us.** Treat score-based and correctness-based problems as first-class
  equals: one runner, a `score` judge mode, objective direction in configuration.
- **Limits.** Benchmark tasks come from a specific contest series; we ship only original
  synthetic problems.
- **Evaluation.** The `courier` example runs through the same commands as `window-sum`.

## SWE-Skills-Bench: Do Agent Skills Actually Help in Real-World Software Engineering?
Han et al., 2026. <https://arxiv.org/abs/2603.15401>

- **Claim.** Of 98 public skills, 92 had no statistically significant effect in paired
  with/without runs; the few that helped supplied procedures the agent would otherwise omit,
  and harmful ones anchored the agent on their own templates.
- **Mechanism for us.** Ship few skills; make each a *procedure the agent tends to skip*
  (state a hypothesis, test before measuring, report the verdict line); avoid templates.
  Measure skills the way the paper does: paired, same model, same tasks.
- **Limits.** We have not run that measurement. Until we do, our skills are unproven.
- **Evaluation.** Planned (Example D): paired with/without runs on a fixed task set, scored
  by AlgoFlight's own gates. No effect claimed before then.

## SkillReducer: Optimizing LLM Agent Skills for Token Efficiency
Gao et al., 2026. <https://arxiv.org/abs/2603.29919>

- **Claim.** In a study of 55,315 public skills, over 60% of body content was non-actionable
  and 26.4% lacked routing descriptions; compressing descriptions and bodies *improved*
  functional quality slightly ("less is more").
- **Mechanism for us.** A hard length cap per skill (120 lines, enforced by a test), a
  description that states when to activate, actionable steps only.
- **Limits.** Their compression pipeline uses a model; we only apply the editorial rule.
- **Evaluation.** `tests/test_skills.py` fails if a skill grows past the cap or loses its
  activation condition.

## LLMLingua: Compressing Prompts for Accelerated Inference of Large Language Models
Jiang et al., 2023. <https://arxiv.org/abs/2310.05736>

- **Claim.** A budget controller plus token-level compression keeps task performance at high
  compression ratios.
- **Mechanism for us.** Only the *budget* idea: `algoflight context --budget N` trims lists
  until the estimate fits.
- **Limits.** Learned compression needs a model and can drop the one detail that mattered.
  Our records are structured, so we select fields instead of compressing prose.
- **Evaluation.** Context size is reported and labelled as an estimate (characters / 4). We
  make no token-savings claim: none has been measured against a baseline.

## Standing references (not papers, used for method)

- Delta debugging (Zeller & Hildebrandt, 2002): the basis of `shrink.py`, adapted to
  count-prefixed inputs.
- Bootstrap intervals and rank tests are standard; `docs/statistics.md` states exactly which
  variants are implemented and where they are weak.
