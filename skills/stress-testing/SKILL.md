---
name: stress-testing
description: Find a wrong answer or crash by differential testing a solution against a slow reference on random inputs with AlgoFlight, then shrink the failing input and turn it into a regression test. Use when a solution passes samples but may be wrong, when a judge reports wrong answer without showing the input, or before trusting an optimised rewrite.
license: MIT
metadata:
  author: algoflight
  version: "0.1"
---

# Stress testing

A solution that passes the samples is untested. Compare it with something obviously correct.

## You need

- **solution**: the code under test.
- **reference**: slow but obviously correct (brute force). Keep it simple enough to verify by reading.
- **generator**: prints one random valid input; takes `{seed}` and, ideally, `{size}` (1-100).
  Size 1 must produce inputs a person can check by hand.
- **validator** (optional, recommended): exits 0 for well-formed input. Enables input shrinking.

Declare them in `algoflight.toml` (`[targets]`, `[cases] generator`, `[judge] reference`,
`[judge] validator`), or pass files directly:

    algoflight stress fast.cpp --against brute.cpp --gen gen.cpp --gen-args "{seed} {size}"

## Procedure

1. `algoflight stress --seeds 1000` (exit 1 means a counterexample was found).
2. Read the printed input, expected and actual output. Explain the failure before editing.
3. Also run with sanitizers: `algoflight stress --sanitize --seeds 300`.
4. Fix the bug. Confirm: `algoflight vault replay cx-NNN` (exit 0 = passes now).
5. Make it permanent: `algoflight vault promote cx-NNN`.
6. Re-run step 1. No failure in N inputs is evidence, not proof: say how many were tried.

## Writing a good generator

- Small sizes first: most bugs show on n <= 5.
- Hit the boundaries on purpose: n = 1, k = n, all equal, all negative, maximum values.
- Deterministic in `(seed, size)`. No time-based seeding.

## Common mistakes

- Reference and solution share the same wrong idea. Write the reference from the statement.
- Generator never produces the extreme values, so overflow is never exercised.
- Skipping the validator, then "shrinking" by hand into an input the problem forbids.

## Outcome to check

`algoflight vault` lists the counterexample as `promoted`, and `algoflight test` runs it.
