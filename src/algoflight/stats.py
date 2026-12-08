"""The statistics behind every verdict, in plain standard-library Python.

Design rules:

* Nothing here uses the wall clock or global randomness. Resampling is seeded,
  so the same data always yields the same interval and the same verdict.
* Timing samples are compared with rank tests and medians (they are skewed and
  have outliers). Scores are compared *paired by test case*, because the
  variance between cases is usually far larger than the effect being measured.

See docs/statistics.md for the reasoning and the limits.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Sequence

DEFAULT_RESAMPLES = 2000
DEFAULT_SEED = 20240229


def mean(xs: Sequence[float]) -> float:
    return math.fsum(xs) / len(xs)


def median(xs: Sequence[float]) -> float:
    ordered = sorted(xs)
    n = len(ordered)
    mid = n // 2
    return ordered[mid] if n % 2 else (ordered[mid - 1] + ordered[mid]) / 2


def stdev(xs: Sequence[float]) -> float:
    n = len(xs)
    if n < 2:
        return 0.0
    m = mean(xs)
    return math.sqrt(math.fsum((x - m) ** 2 for x in xs) / (n - 1))


def quantile(xs: Sequence[float], q: float) -> float:
    """Linear-interpolation quantile (the common "type 7" definition)."""
    ordered = sorted(xs)
    if not ordered:
        raise ValueError("quantile of empty data")
    position = q * (len(ordered) - 1)
    low = math.floor(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def geomean(xs: Sequence[float]) -> float:
    return math.exp(math.fsum(math.log(x) for x in xs) / len(xs))


def summarize(xs: Sequence[float]) -> dict:
    m = mean(xs)
    sd = stdev(xs)
    return {
        "n": len(xs),
        "mean": m,
        "median": median(xs),
        "stdev": sd,
        "min": min(xs),
        "max": max(xs),
        "cv": (sd / m) if m else 0.0,
    }


def normal_sf(z: float) -> float:
    """P(Z > z) for a standard normal."""
    return 0.5 * math.erfc(z / math.sqrt(2))


def _ranks(values: Sequence[float]) -> tuple[list[float], float]:
    """Mid-ranks, and the tie term sum(t^3 - t) over groups of equal values."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    tie_term = 0.0
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        rank = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[order[k]] = rank
        size = j - i + 1
        tie_term += size**3 - size
        i = j + 1
    return ranks, tie_term


def mann_whitney_u(a: Sequence[float], b: Sequence[float]) -> dict:
    """Two-sided Mann-Whitney U test, normal approximation with tie and
    continuity corrections. Reliable from about 8 samples per side."""
    n1, n2 = len(a), len(b)
    if n1 == 0 or n2 == 0:
        raise ValueError("both samples must be non-empty")
    ranks, tie_term = _ranks(list(a) + list(b))
    u1 = math.fsum(ranks[:n1]) - n1 * (n1 + 1) / 2
    n = n1 + n2
    mu = n1 * n2 / 2
    variance = n1 * n2 / 12 * ((n + 1) - tie_term / (n * (n - 1))) if n > 1 else 0.0
    if variance <= 0:
        return {"u": u1, "p": 1.0, "effect": 0.5}
    z = (abs(u1 - mu) - 0.5) / math.sqrt(variance)
    p = min(1.0, 2 * normal_sf(max(z, 0.0)))
    # effect: probability that a random draw from `a` exceeds one from `b`
    return {"u": u1, "p": p, "effect": u1 / (n1 * n2)}


def wilcoxon_signed_rank(diffs: Sequence[float]) -> dict:
    """Two-sided Wilcoxon signed-rank test on paired differences.

    Zero differences are dropped. For up to 50 non-zero pairs the p-value is
    exact (the full sign-flip distribution of the observed ranks, so ties are
    handled without approximation); beyond that, a normal approximation.
    """
    nonzero = [d for d in diffs if d != 0]
    n = len(nonzero)
    if n == 0:
        return {"n": 0, "w_plus": 0.0, "p": 1.0, "exact": True}
    ranks, tie_term = _ranks([abs(d) for d in nonzero])
    w_plus = math.fsum(r for r, d in zip(ranks, nonzero, strict=True) if d > 0)
    total = n * (n + 1) / 2
    if n <= 50:
        doubled = [round(2 * r) for r in ranks]
        ceiling = sum(doubled)
        counts = [0] * (ceiling + 1)
        counts[0] = 1
        reach = 0
        for value in doubled:
            for s in range(reach, -1, -1):
                if counts[s]:
                    counts[s + value] += counts[s]
            reach += value
        observed = round(2 * w_plus)
        extreme = min(observed, ceiling - observed)
        tail = sum(counts[: extreme + 1])
        p = min(1.0, 2 * tail / (1 << n))
        return {"n": n, "w_plus": w_plus, "p": p, "exact": True}
    mu = total / 2
    variance = n * (n + 1) * (2 * n + 1) / 24 - tie_term / 48
    z = (abs(w_plus - mu) - 0.5) / math.sqrt(variance)
    return {"n": n, "w_plus": w_plus, "p": min(1.0, 2 * normal_sf(max(z, 0.0))), "exact": False}


def sign_test(wins: int, losses: int) -> float:
    """Two-sided exact binomial test that wins and losses are equally likely."""
    n = wins + losses
    if n == 0:
        return 1.0
    k = min(wins, losses)
    tail = sum(math.comb(n, i) for i in range(k + 1))
    return min(1.0, 2 * tail / (1 << n))


def bootstrap_ci(
    samples: Sequence[Sequence[float]],
    statistic: Callable[..., float],
    *,
    confidence: float = 0.95,
    resamples: int = DEFAULT_RESAMPLES,
    seed: int = DEFAULT_SEED,
) -> tuple[float, float]:
    """Percentile bootstrap interval for `statistic(*samples)`, resampling each
    sample independently with replacement."""
    rng = random.Random(seed)
    estimates = []
    for _ in range(resamples):
        drawn = [rng.choices(sample, k=len(sample)) for sample in samples]
        estimates.append(statistic(*drawn))
    alpha = (1 - confidence) / 2
    return quantile(estimates, alpha), quantile(estimates, 1 - alpha)


def paired_bootstrap_ci(
    values: Sequence[float],
    statistic: Callable[[Sequence[float]], float] = mean,
    **kwargs,
) -> tuple[float, float]:
    """Bootstrap interval for a statistic of per-pair values (resamples pairs)."""
    return bootstrap_ci([values], statistic, **kwargs)
