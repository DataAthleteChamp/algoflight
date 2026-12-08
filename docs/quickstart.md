# Quick start

## 1. Install and check

```sh
uv tool install .          # from a checkout; or pipx install . / pip install .
algoflight doctor
```

`doctor` compiles and runs a tiny program, tries a sanitizer build, looks for a profiler,
and measures how noisy process timing is on your machine right now.

## 2. See it work

```sh
algoflight demo
algoflight dashboard -C algoflight-demo/courier
```

## 3. A correctness problem of your own

You have `main.cpp`. Write a slow, obviously correct `brute.cpp` and a generator
`gen.cpp` that prints one random input (`argv[1]` = seed, `argv[2]` = size 1..100).

```sh
algoflight stress main.cpp --against brute.cpp --gen gen.cpp --gen-args "{seed} {size}"
```

Exit code 1 means a counterexample was found; it is printed and stored in the vault.

To keep going, make it a project:

```sh
algoflight init
```

```toml
[targets]
main = "main.cpp"
brute = "brute.cpp"
gen = "gen.cpp"

[cases]
files = "tests/**/*.in"
generator = "gen"
generator_args = ["{seed}", "{size}"]
seeds = "1-50"

[judge]
reference = "brute"
```

```sh
algoflight test                  # samples in tests/ plus 50 generated cases
algoflight stress --seeds 2000   # hunt
algoflight vault promote cx-001  # keep what it found, forever
```

## 4. A score-based problem

Add a scorer (`scorer <input> <output>`, prints `Score = N`, non-zero exit for invalid
output) and say which way is better:

```toml
[project]
objective = "minimize"

[judge]
scorer = "scorer"
```

Then work in experiments:

```sh
algoflight experiment evaluate -m "baseline"
algoflight experiment new "what you expect to improve, and why"
# edit
algoflight experiment evaluate
algoflight experiment list
algoflight compare
```

## 5. Timing

```sh
algoflight benchmark old.cpp new.cpp --input big.txt
algoflight profile --input big.txt
```

## Where things are kept

Everything lives in `.algoflight/` next to `algoflight.toml`. `runs/`, `journal.jsonl`,
`objects/` and `vault/` are your evidence: commit them if you want the history in git.
`build/`, `cases/`, `tmp/` are caches and are git-ignored by a file AlgoFlight writes there.
