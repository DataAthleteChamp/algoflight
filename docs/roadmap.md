# Roadmap

Ordered by how much they would help, not by ease. Items marked *good first issue* are
self-contained.

## Next

- **Linux `perf` path verified on real hardware**, plus `perf stat` counters (instructions,
  cache misses) in `benchmark`. Instruction counts are far less noisy than time.
- **Hard resource limits and container execution** for untrusted candidates (cgroups or a
  container runtime; memory limit enforced during the run).
- **Skill evaluation (Example D):** the same agent, model, task set and budget, with and
  without each skill, scored by AlgoFlight's gates. Publish the result whatever it is.
- **Interactive problems** (solution and interactor connected by pipes).
- **Case families:** let a generator label its cases so results break down per family.
- **PyPI release** once the name and licence review are done.

## Later

- Git-worktree workflow with a store shared across worktrees.
- Parameter sweeps and ablations as first-class experiments (`experiment sweep`).
- Token accounting views, once real usage data exists to show.
- Windows without WSL (needs a different measurement path than `wait4`).
- An index (SQLite) over the JSON records for very large histories.
- Multiple-comparison awareness in the gates (alpha spending across experiments).

## Good first issues

- Shell completion scripts for bash, zsh and fish.
- `algoflight vault promote --all`.
- `--format md` for `experiment list`, for pasting into notes.
- Show the generator command for a seed: `algoflight case 17`.
- A Rust and a Go example target under `examples/`.
- Detect `g++` vs Apple Clang in `doctor` and explain the `bits/stdc++.h` difference.
- Light/dark toggle in the flame graph page.

## Not planned

- Submitting to judges, downloading problems, or anything that talks to a contest site.
- A built-in LLM, agent framework or prompt library.
