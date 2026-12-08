---
name: benchmarking
description: Measure whether one program or algorithm variant is faster or scores better than another using AlgoFlight's interleaved timing and paired per-case comparison, and report the result with its uncertainty. Use when someone claims or asks whether a change is faster, when comparing two implementations, before and after an optimisation, or when a timing looks noisy.
license: MIT
metadata:
  author: algoflight
  version: "0.1"
---

# Benchmarking

A performance claim is a number, an interval and a method. Without all three it is a guess.

## Timing: `algoflight benchmark`

    algoflight benchmark baseline candidate --seeds 1-5
    algoflight benchmark './old' './new' --input big.txt --runs 30

- The first command is the baseline. Runs are interleaved in random order, one process at a time.
- Read the verdict line: `faster`, `slower` or `no measurable difference`, with a 95% interval.
- "no measurable difference" is a result. Do not re-run until it says what you hoped.

## Scores: paired comparison

For score-based problems compare **per case on identical cases**, never mean against mean:

    algoflight experiment evaluate candidate -m "<hypothesis>"
    algoflight compare champion last

Per-case variance usually dwarfs the effect; pairing removes it.

## Before measuring

1. Correctness first (`algoflight test`). A fast wrong program has no speed.
2. Use inputs large enough to run well above process start-up (`algoflight doctor` prints the
   floor, typically a few milliseconds). Below about 20 ms you are timing the loader.
3. Same compiler, same flags, same machine, same inputs for both sides.
4. Close heavy background programs; on a laptop, plug in.

## Reporting

Say: what was compared, on which inputs, how many runs, the ratio with its interval, and
whether it is wall-clock or CPU time. Example:

> `main` is 10.0× faster than `naive` [9.9×, 10.1×], wall clock, 3 inputs, 67 interleaved runs.

Never report: a single run, a best-of-N without saying so, a percentage without a baseline,
or timings from `experiment evaluate` (cases run in parallel there; they are indicative only).

## Outcome to check

Every speed or score claim in your report quotes an AlgoFlight verdict line or experiment id.
