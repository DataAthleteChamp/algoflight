import math

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from algoflight import stats

finite = st.floats(min_value=-1e6, max_value=1e6, allow_nan=False, allow_infinity=False)


def test_basic_summaries():
    assert stats.median([3, 1, 2]) == 2
    assert stats.median([4, 1, 3, 2]) == 2.5
    assert stats.quantile([1, 2, 3, 4, 5], 0.5) == 3
    assert stats.quantile([0, 10], 0.95) == pytest.approx(9.5)
    assert stats.geomean([1, 4]) == pytest.approx(2)
    assert stats.stdev([2, 4, 4, 4, 5, 5, 7, 9]) == pytest.approx(2.138089935)


def test_wilcoxon_exact_small_sample():
    # six positive differences: only the all-positive and all-negative sign
    # assignments are as extreme, so p = 2 / 2^6
    result = stats.wilcoxon_signed_rank([1, 2, 3, 4, 5, 6])
    assert result["exact"] and result["p"] == pytest.approx(2 / 64)
    # five pairs can never reach 0.05 two-sided: the reason for MIN_PAIRS
    assert stats.wilcoxon_signed_rank([1, 2, 3, 4, 5])["p"] == pytest.approx(2 / 32)


def test_wilcoxon_known_value_with_mixed_signs():
    # ranks of |d| are 1..8; W+ = 1 + 2 + 3 + 4 + 6 + 7 + 8 = 31, W- = 5.
    # Subsets of {1..8} with sum <= 5: 10 of 256, so p = 2 * 10 / 256.
    diffs = [1, 2, 3, 4, -5, 6, 7, 8]
    result = stats.wilcoxon_signed_rank(diffs)
    assert result["w_plus"] == 31
    assert result["p"] == pytest.approx(20 / 256)


def test_wilcoxon_ignores_zeros_and_handles_all_zero():
    assert stats.wilcoxon_signed_rank([0, 0, 0])["p"] == 1.0
    assert stats.wilcoxon_signed_rank([0, 1, 2, 3, 4, 5, 6])["n"] == 6


def test_wilcoxon_large_sample_uses_normal_approximation():
    result = stats.wilcoxon_signed_rank([float(i) for i in range(1, 80)])
    assert not result["exact"] and result["p"] < 1e-10


def test_mann_whitney_separated_and_identical():
    low, high = list(range(1, 11)), list(range(11, 21))
    assert stats.mann_whitney_u(low, high)["p"] < 0.001
    assert stats.mann_whitney_u(low, high)["u"] == 0
    assert stats.mann_whitney_u([5] * 8, [5] * 8)["p"] == 1.0
    # Worked by hand: mid-ranks of the first sample sum to 19.5, so U = 4.5;
    # mean 12.5; three tied pairs give variance 25/12 * (11 - 18/90) = 22.5;
    # z = (8 - 0.5) / sqrt(22.5) = 1.5811, two-sided p = 0.11385.
    result = stats.mann_whitney_u([1, 2, 3, 4, 5], [3, 4, 5, 6, 7])
    assert result["u"] == 4.5
    assert result["p"] == pytest.approx(0.11385, abs=1e-5)


def test_sign_test():
    assert stats.sign_test(0, 0) == 1.0
    assert stats.sign_test(10, 0) == pytest.approx(2 / 1024)
    assert stats.sign_test(5, 5) == 1.0


def test_bootstrap_is_deterministic_and_brackets_the_estimate():
    a = [10.0, 10.2, 9.9, 10.1, 10.0, 10.3, 9.8, 10.1]
    b = [5.0, 5.1, 4.9, 5.0, 5.2, 5.0, 4.8, 5.1]
    ratio = lambda x, y: stats.median(y) / stats.median(x)  # noqa: E731
    first = stats.bootstrap_ci([a, b], ratio)
    assert first == stats.bootstrap_ci([a, b], ratio)
    assert first[0] <= ratio(a, b) <= first[1]
    assert 0.45 < first[0] and first[1] < 0.55


@given(st.lists(finite, min_size=1, max_size=40), st.floats(min_value=0, max_value=1))
def test_quantile_stays_within_the_data(xs, q):
    assert min(xs) <= stats.quantile(xs, q) <= max(xs)


@given(st.lists(finite, min_size=1, max_size=30))
@settings(max_examples=60)
def test_wilcoxon_is_symmetric_and_a_probability(diffs):
    forward = stats.wilcoxon_signed_rank(diffs)["p"]
    backward = stats.wilcoxon_signed_rank([-d for d in diffs])["p"]
    assert 0 <= forward <= 1
    assert math.isclose(forward, backward, rel_tol=1e-9, abs_tol=1e-12)
