---
name: cpp-performance
description: Speed up a correct but slow C++ program methodically - check complexity, profile with AlgoFlight to find the real hot spot, apply a targeted change, and verify the gain with a benchmark. Use when a C++ solution exceeds a time limit, when asked to optimise C++ code, or when a profile or context summary names a bottleneck.
license: MIT
metadata:
  author: algoflight
  version: "0.1"
---

# C++ performance

Order matters: complexity, then profile, then data layout, then micro-optimisation. Measure each step.

## Procedure

1. **Complexity first.** State the current complexity and the input bounds. If the operation
   count is far beyond ~1e8-1e9 simple steps per second, no micro-optimisation will save it:
   change the algorithm.
2. **Profile; do not guess.**
   `algoflight profile [target] --input <large case>` then read "where the time goes".
   The flame graph path is printed. Use an input that runs for at least a second.
3. **Change one thing** aimed at the top entry.
4. **Verify:** `algoflight test` (still correct), then
   `algoflight benchmark <before> <after> --input <same case>`.
5. Keep it only if the verdict says `faster`. Record it: `algoflight experiment evaluate`.

## What usually helps (roughly in order of payoff)

- **Stop recomputing.** Hoist loop-invariant work; cache distances or prefix sums; update a
  score incrementally instead of recomputing it from scratch after each move.
- **Contiguous memory.** `std::vector` of plain structs over node-based containers
  (`std::map`, `std::set`, `std::list`). Flatten `vector<vector<T>>` to one vector with index
  arithmetic. Iterate in memory order.
- **Preallocate.** `reserve` before a known number of `push_back`s; reuse buffers across
  iterations instead of constructing vectors inside hot loops.
- **Cheaper containers.** Sorted vector + binary search for read-mostly sets; an array indexed
  by id instead of a hash map when ids are dense.
- **Avoid hidden costs.** Pass large objects by `const&`; avoid `std::function` and virtual
  calls in the inner loop; `std::endl` flushes, use `'\n'`.
- **Input/output.** For large input, `scanf`/`printf` or `cin` with
  `ios::sync_with_stdio(false); cin.tie(nullptr);`.
- **Integers over floating point** where exact (squared distances for comparisons, fixed point).

## What to be careful with

- `-Ofast` / `-ffast-math` change floating-point results. Do not enable them to win a benchmark.
- `#pragma GCC optimize` / `target("avx2")` are compiler- and machine-specific and may not exist
  on the judge. Only with a measured gain and a confirmed target environment.
- Unrolling, bit tricks and manual inlining rarely beat the compiler at `-O2`. Benchmark or skip.
- Multithreading only if the environment allows it and the measured single-thread profile says so.

## Outcome to check

A benchmark verdict line (`X is N× faster than Y [lo, hi]`) for each optimisation you kept,
and none for the ones you reverted.
