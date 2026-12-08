# How AlgoFlight decides, and where that can go wrong

Everything here is implemented in `src/algoflight/stats.py`, `compare.py` and `bench.py`,
in plain Python with no dependencies, and is deterministic: resampling uses a fixed seed,
so the same data always produces the same interval and the same verdict.

## Comparing scores (`compare`, `experiment evaluate`)

**Paired by case.** For each case both experiments ran, we take the relative change
`(b − a) / |a|`. Pairing matters because scores usually vary far more between cases than
between two versions of a solver.

- **Effect:** the mean of the per-case relative changes.
- **Interval:** a 95% percentile bootstrap over cases (2,000 resamples).
- **Test:** two-sided Wilcoxon signed-rank on the per-case changes. For up to 50 non-zero
  pairs the p-value is exact (the full sign-flip distribution of the observed ranks, which
  handles ties correctly); above that, a normal approximation with tie correction.
- **Verdict:** `improved` or `regressed` needs p < alpha **and** an interval that excludes
  zero. Otherwise `inconclusive`. Fewer than 6 pairs is always inconclusive (an exact
  two-sided test cannot reach 0.05 with 5).
- **Correctness first:** if any case that passed before now fails, the verdict is
  `regressed`, whatever the scores say.

Limits you should know:

- Cases are treated as a sample from the problem's input distribution. If your generator
  does not resemble the real inputs, a significant result is significant about the wrong thing.
- With one comparison at alpha = 0.05 you accept a 5% false-positive rate. Run 20
  experiments and one spurious "improvement" is expected. Mitigations: `min_improvement`,
  more cases, and a holdout set. AlgoFlight does not correct for multiple comparisons.
- The mean relative change weights every case equally. If the contest sums absolute scores,
  that is a different objective; check `mean_a` / `mean_b` too.
- Randomised solvers add run-to-run noise that a single run per case does not separate from
  the effect. Seed your solver deterministically from the input.

## Comparing run times (`benchmark`)

- **Design:** warm-up rounds, then measured rounds in which every command runs once on
  every input, in a freshly shuffled order, one process at a time.
- **Effect:** ratio of medians (geometric mean across inputs).
- **Interval:** 95% percentile bootstrap, resampling runs within each input.
- **Test:** Mann-Whitney U (normal approximation with tie and continuity corrections),
  reported for single-input comparisons.
- **Verdict:** `faster` or `slower` needs the interval to exclude 1 and the ratio to differ
  from 1 by at least `--min-effect` (default 1%).

Limits:

- **The interval describes noise within one session.** Between sessions (after a reboot,
  on battery, with a different thermal state) results shift by more than the interval
  suggests. During development the same naive-vs-optimised comparison gave 9.1×, 9.9×,
  10.0× and 10.9× in four sessions on one laptop, each with a tight interval. Treat the interval as
  "is there a difference right now", and re-measure before quoting a number.
- Wall time includes process start-up (a few milliseconds; `doctor` prints it). Do not
  benchmark programs that finish in under about 20 ms.
- The Mann-Whitney normal approximation is rough below about 8 runs per side.
- No hardware counters yet, so no instruction counts or cache misses.

## Times in experiment records

`experiment evaluate` runs several cases at once. Its times are good for "does this fit the
limit" and for spotting a 4× slowdown. They are not a benchmark and the UI says so.
The first execution of a fresh binary is run once and discarded: on macOS it otherwise
costs 100+ ms of one-off verification that would be charged to whichever case ran first.

## What is measured

| quantity | source |
|---|---|
| wall time | `perf_counter` around spawn and `wait4` |
| CPU time | user + system from the kernel's `rusage` for that child |
| peak memory | `ru_maxrss` (resident set high-water mark) |

A 95th percentile is only reported from 20 samples up; below that it would just be the maximum.
