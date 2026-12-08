---
name: experiment-design
description: Plan and run one algorithm experiment at a time with AlgoFlight - state a falsifiable hypothesis, measure it on fixed cases, and let the quality gates promote or reject it. Use when changing an algorithm or heuristic to improve a score, runtime or pass rate, when deciding what to try next, or when asked whether a change "helped".
license: MIT
metadata:
  author: algoflight
  version: "0.1"
---

# Experiment design

One hypothesis, one change, one measurement, one decision. The evaluator decides; you do not.

## Procedure

1. Read the state: `algoflight context`. Note the champion, rejected hypotheses, bottleneck.
2. Do not repeat a rejected hypothesis unless you can say what is different this time.
3. State the hypothesis **before** editing code:
   `algoflight experiment new "<mechanism> should <effect> because <reason>"`
4. Make the smallest change that tests it. Do not bundle unrelated edits.
5. Check correctness first: `algoflight test` (exit 0 required).
6. Measure and record: `algoflight experiment evaluate [target]`.
7. Read the gate results in the output. Report the verdict exactly as printed.
8. Rejected or held experiments stay recorded. Write down what you learned as the next hypothesis.

## Rules

- Never edit the scorer, checker, generator, seeds or `[gates]` to make a candidate pass.
  The `evaluation` gate detects it and holds the experiment.
- Never claim an improvement the gates did not confirm. "inconclusive" means no evidence.
- A hypothesis names a mechanism. "Try some optimisations" is not a hypothesis.
- Prefer few well-reasoned experiments over many shallow ones.
- If a holdout set is configured, never look at per-case holdout results to choose changes.

## Example

    $ algoflight experiment new "Or-opt relocates stops that 2-opt cannot move"
    $ algoflight experiment evaluate v3
      against exp-002 (champion)
        −3.34% mean score   95% CI [−3.67%, −3.01%]   p < 0.0001
      ▲ promoted: exp-003 is the champion

A good report: "exp-003 promoted: −3.34% mean score over 40 paired cases, p < 0.0001."

## Outcome to check

Every code change that claims a gain has an experiment id, a hypothesis and a gate decision.
`algoflight experiment list` shows no experiment without a hypothesis.
