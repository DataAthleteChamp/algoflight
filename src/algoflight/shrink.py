"""Shrink a failing input while it keeps failing.

This is delta debugging adapted to the shape of contest-style inputs: lines of
whitespace-separated tokens, often led by counts ("n", then n lines). Removing
three lines usually has to come with "n -= 3" somewhere, so every removal is
also tried together with one count-like token decreased by the amount removed.

The caller supplies `interesting(data) -> bool`, which must return True only
for inputs that are *well-formed* and still fail. Well-formedness is why a
validator is required: without one, the smallest "failing" input is garbage.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator

Lines = list[list[bytes]]


def _render(lines: Lines) -> bytes:
    return b"\n".join(b" ".join(line) for line in lines) + b"\n"


def _as_int(token: bytes) -> int | None:
    try:
        return int(token)
    except ValueError:
        return None


def _with_fixups(lines: Lines, removed: int, anchors: list[int]) -> Iterator[Lines]:
    """`lines` itself, preceded by copies in which one count-like token (one of
    the first four on an anchor line) is decreased by `removed`."""
    seen: set[tuple[int, int]] = set()
    for row in anchors:
        if not 0 <= row < len(lines):
            continue
        for col in range(min(4, len(lines[row]))):
            if (row, col) in seen:
                continue
            seen.add((row, col))
            value = _as_int(lines[row][col])
            if value is None or value - removed < 0:
                continue
            fixed = [list(line) for line in lines]
            fixed[row][col] = str(value - removed).encode()
            yield fixed
    yield lines


class _Budget:
    def __init__(self, interesting: Callable[[bytes], bool], deadline: float, max_tests: int):
        self.interesting = interesting
        self.deadline = deadline
        self.max_tests = max_tests
        self.tests = 0
        self.cache: dict[bytes, bool] = {}

    def spent(self) -> bool:
        return self.tests >= self.max_tests or time.monotonic() >= self.deadline

    def check(self, lines: Lines) -> bool:
        data = _render(lines)
        if data in self.cache:
            return self.cache[data]
        if self.spent():
            return False
        self.tests += 1
        verdict = self.interesting(data)
        self.cache[data] = verdict
        return verdict


def _remove_lines(lines: Lines, budget: _Budget) -> tuple[Lines, bool]:
    progressed = False
    chunk = max(1, len(lines) // 2)
    while chunk >= 1 and not budget.spent():
        start = len(lines) - chunk
        shrunk_here = False
        while start >= 0 and not budget.spent():
            if start == 0 and chunk >= len(lines):
                start -= chunk
                continue
            candidate = lines[:start] + lines[start + chunk:]
            accepted = None
            for variant in _with_fixups(candidate, chunk, [0, start - 1]):
                if budget.check(variant):
                    accepted = variant
                    break
            if accepted is not None:
                lines = accepted
                progressed = shrunk_here = True
                start = min(start, len(lines)) - chunk
            else:
                start -= chunk
        if not shrunk_here or chunk > len(lines):
            chunk //= 2
    return lines, progressed


def _remove_tokens(lines: Lines, budget: _Budget) -> tuple[Lines, bool]:
    progressed = False
    row = 0
    while row < len(lines) and not budget.spent():
        chunk = max(1, len(lines[row]) // 2)
        while chunk >= 1 and len(lines[row]) > 1 and not budget.spent():
            start = len(lines[row]) - chunk
            shrunk_here = False
            while start >= 0 and len(lines[row]) > chunk and not budget.spent():
                candidate = [list(line) for line in lines]
                del candidate[row][start:start + chunk]
                accepted = None
                for variant in _with_fixups(candidate, chunk, [0, row - 1, row]):
                    if budget.check(variant):
                        accepted = variant
                        break
                if accepted is not None:
                    lines = accepted
                    progressed = shrunk_here = True
                    start = min(start, len(lines[row])) - chunk
                else:
                    start -= chunk
            if not shrunk_here:
                chunk //= 2
        row += 1
    return lines, progressed


def _reduce_numbers(lines: Lines, budget: _Budget, rows: int | None = None) -> tuple[Lines, bool]:
    progressed = False
    for row in range(len(lines) if rows is None else min(rows, len(lines))):
        for col in range(len(lines[row])):
            if budget.spent():
                return lines, progressed
            value = _as_int(lines[row][col])
            if value is None or value == 0:
                continue
            magnitude = abs(value)
            sign = 1 if value > 0 else -1
            options = (0, sign, sign * (magnitude // 2), sign * (magnitude - 1))
            for smaller in dict.fromkeys(options):
                if abs(smaller) >= magnitude:
                    continue
                candidate = [list(line) for line in lines]
                candidate[row][col] = str(smaller).encode()
                if budget.check(candidate):
                    lines = candidate
                    progressed = True
                    break
    return lines, progressed


def shrink_input(
    data: bytes,
    interesting: Callable[[bytes], bool],
    *,
    time_budget: float = 20.0,
    max_tests: int = 3000,
) -> tuple[bytes, dict]:
    """Return a smaller input for which `interesting` still holds, plus stats."""
    budget = _Budget(interesting, time.monotonic() + time_budget, max_tests)
    lines: Lines = [line.split() for line in data.splitlines() if line.strip()]
    stats = {"from_bytes": len(data), "to_bytes": len(data), "tests": 0, "rounds": 0}
    if not lines or not budget.check(lines):
        # the whitespace-normalised form does not fail the same way: leave it alone
        stats["tests"] = budget.tests
        return data, stats
    # Parameters on the leading lines (a window size, a limit) often constrain
    # how much can be removed; relaxing them first makes the big cuts possible.
    lines, _ = _reduce_numbers(lines, budget, rows=2)
    while not budget.spent():
        stats["rounds"] += 1
        lines, a = _remove_lines(lines, budget)
        lines, b = _remove_tokens(lines, budget)
        lines, c = _reduce_numbers(lines, budget)
        if not (a or b or c):
            break
    result = _render(lines)
    stats["tests"] = budget.tests
    stats["to_bytes"] = len(result)
    if len(result) > len(data):
        return data, {**stats, "to_bytes": len(data)}
    return result, stats
