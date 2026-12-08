# courier: a score-based heuristic example

**Problem (original, written for this repository).** A courier must visit `n`
stops on a 1000 × 1000 grid and return to where it started. Print the order
in which to visit the stops; the score is the length of the closed tour,
rounded to the nearest integer. **Lower is better.** (It is a small Euclidean
travelling-salesman family: no exact answer is expected, only a better tour.)

    input              output
    n                  n lines: a permutation of 0 … n-1
    x_0 y_0
    …

`150 ≤ n ≤ 400`. Half of the instances are uniform, half are clustered.

| file | role |
|---|---|
| `tour.hpp` | shared input/output and distance helpers |
| `v1_nearest.cpp` | nearest-neighbour construction |
| `v2_two_opt.cpp` | v1, then 2-opt to a local optimum |
| `v3_or_opt.cpp` | v2, plus Or-opt segment moves |
| `v4_strip_start.cpp` | v3, but starting from a strip (boustrophedon) tour |
| `gen.cpp` | `gen <seed>`: one instance |
| `scorer.cpp` | `scorer <input> <output>`: validates the tour, prints `Score = …` |

Every solver is deterministic, so a recorded experiment reproduces exactly.

    algoflight experiment evaluate v1 -m "baseline: nearest neighbour"
    algoflight experiment evaluate v2 -m "2-opt removes crossing edges"
    algoflight compare
    algoflight context
