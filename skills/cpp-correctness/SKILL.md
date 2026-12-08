---
name: cpp-correctness
description: Diagnose and prevent C++ correctness bugs in algorithmic code - integer overflow, signed/unsigned mixing, out-of-bounds access, uninitialised memory, undefined behaviour and floating-point comparison - using sanitizer builds and AlgoFlight tests. Use when C++ code crashes, gives different answers at different optimisation levels or on another compiler, or returns wrong answers only on large inputs.
license: MIT
metadata:
  author: algoflight
  version: "0.1"
---

# C++ correctness

Different answers under `-O0` and `-O2` almost always mean undefined behaviour, not a compiler bug.

## First move

    algoflight test --sanitize              # AddressSanitizer + UBSan on every case
    algoflight stress --sanitize --seeds 300

The failure detail names the sanitizer report line. Fix what it reports before theorising.

## Checklist (in the order bugs actually occur)

1. **Overflow.** A product or sum of `int` values near 1e9 needs 64 bits *before* the operation:
   `1LL * a * b`, not `long long x = a * b`. Count pairs, sums of n values, prefix sums.
2. **Index range.** Off-by-one at 0 and n; `i - 1` when `i == 0`; `v.size() - 1` on an empty
   vector (unsigned wrap to a huge value).
3. **Signed vs unsigned.** `for (size_t i = n - 1; i >= 0; i--)` never ends. Comparing `int`
   with `size_t` converts the `int`. Prefer signed loop counters; cast `size()` once.
4. **Uninitialised state.** Local arrays and struct members are not zeroed. Reset globals
   between test cases in multi-test input.
5. **Invalidated references.** `push_back` may reallocate; a reference or iterator taken
   before it is dangling after it.
6. **Comparators.** A `sort` comparator must be a strict weak ordering: `a < a` is false.
   Using `<=` is undefined behaviour.
7. **Floating point.** Never `==`. Compare with a tolerance suited to the magnitudes; prefer
   integer or fixed-point arithmetic when the input is integral.
8. **Shifts and division.** `1 << 40` overflows `int`: write `1LL << 40`. Division and `%`
   of negative values truncate toward zero.
9. **Recursion depth.** Depth 1e5-1e6 can exhaust the stack. AlgoFlight raises the limit for
   children; a real judge may not.

## Portability

- Build with both GCC and Clang when available: `[build] cxx = "g++"` / `"clang++"`.
- `#include <bits/stdc++.h>` is GCC-only. Include what you use if the code must build elsewhere.
- Do not rely on `long` being 64-bit, on `char` signedness, or on evaluation order of arguments.

## Outcome to check

`algoflight test --sanitize` exits 0, and the answer is identical with `-O0` and `-O2`.
