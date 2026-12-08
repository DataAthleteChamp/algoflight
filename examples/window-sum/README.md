# window-sum: a correctness-first example

**Problem (original, written for this repository).** You are given `n` integers
`a_1 … a_n` and a limit `k`. Print the largest sum of a non-empty contiguous
segment that contains **at most `k`** elements.

    input                     output
    n k                       the best sum
    a_1 a_2 … a_n

Constraints: `1 ≤ k ≤ n ≤ 200 000`, `|a_i| ≤ 10^9`.

| file | role |
|---|---|
| `main.cpp` | O(n) solution: prefix sums and a monotonic deque |
| `naive.cpp` | O(n·k) solution, obviously correct: the reference |
| `buggy.cpp` | `main.cpp` with one boundary mistake (the window is one too wide) |
| `gen.cpp` | `gen <seed> <size>`: random instances, `size` 1–100 scales `n` |
| `validator.cpp` | accepts exactly the well-formed inputs |

Try it:

    algoflight test                      # samples + generated cases, against naive.cpp
    algoflight stress buggy              # finds the bug and shrinks the input
    algoflight benchmark naive main --seeds 1-5
