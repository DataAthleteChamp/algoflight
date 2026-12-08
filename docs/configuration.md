# Configuration: `algoflight.toml`

AlgoFlight looks for `algoflight.toml` in the current directory and its parents. Without
one, commands that take explicit files still work.

## The contracts

These five small agreements are all AlgoFlight asks of your programs.

| role | how it is run | what it must do |
|---|---|---|
| solution | stdin = the input | write the answer to stdout, exit 0 |
| generator | `gen <generator_args>` with `{seed}` and `{size}` filled in | print one valid input; be deterministic in its arguments |
| scorer | `scorer <input> <output>` | print the score (`Score = N`, or a number on the last line); exit non-zero if the output is invalid |
| checker | `checker <input> <output> [<answer>]` | exit 0 to accept. The argument order is testlib's, so testlib checkers work |
| validator | stdin = an input | exit 0 if it is well-formed |

`{size}` runs from 1 to 100. `test` and `experiment evaluate` always use 100; `stress`
sweeps 1..100 so that small inputs are tried first. A generator that ignores size is fine.

## Reference

```toml
[project]
name = "courier"            # default: directory name
objective = "minimize"      # minimize | maximize | none
solution = "main"           # target used when a command names none
jobs = 4                    # cases in parallel (default: half the cores)

[build]
cxx = "g++"                 # default: $CXX, else c++
flags = ["-O2", "-std=c++20"]
sanitize_flags = ["-g", "-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-fno-omit-frame-pointer"]

[targets]
main = "main.cpp"                                   # short form: a source file
tuned = { source = "main.cpp", flags = ["-O3"] }    # per-target flags or compiler (cxx = ...)
script = "solve.py"                                 # run as: python3 solve.py
other = { cmd = "java -cp build Main", build = "javac -d build Main.java", watch = ["*.java"] }

[cases]
files = "tests/**/*.in"     # inputs; sibling .ans / .out / .a is the expected answer
generator = "gen"
generator_args = ["{seed}", "{size}"]
seeds = "1-50"              # "1-50", "1,2,9-12", or "50" (= 1..50)
holdout_seeds = "1001-1050" # locked set, see below

[judge]
mode = "score"              # score | diff | checker | none (default: inferred)
time_limit = 2.0            # seconds, wall clock
memory_limit_mb = 1024      # checked after the run
float_tol = 1e-6            # diff mode: relative/absolute tolerance for numbers
reference = "brute"         # supplies answers when no answer file exists
scorer = "scorer"
checker = "checker"
validator = "validator"     # enables input shrinking

[gates]
min_improvement = 0.002     # relative gain required to promote (score projects)
alpha = 0.05                # significance level
max_time_ratio = 1.5        # optional: reject if total runtime grows beyond this
auto = true                 # false: gates only advise, a person decides

[sandbox]
env = ["MY_LICENSE_FILE"]   # extra environment variables candidates may see

[compliance]
ai_assistance = "unspecified"   # allowed | forbidden | unspecified
contest = ""                    # free text, recorded with every experiment
```

Unknown sections and unknown `[gates]` keys are errors: a typo should not silently relax a rule.

## Targets and builds

C and C++ targets are compiled into `.algoflight/build/`, keyed by the compiler's version,
the flags and the contents of the source **and every user header it includes** (from the
compiler's own dependency output). Editing a header rebuilds; touching a file does not.

A custom target (`cmd`) is run from the project root. List its sources under `watch` so
that experiments can tell when it changed.

## The holdout set

`holdout_seeds` are cases you promise not to tune against. AlgoFlight runs them only for a
candidate that has already passed every other gate, shows only a summary, and counts how
often they were consulted (`algoflight context`). A candidate that wins on the development
cases but loses on the holdout is rejected as probably overfitted.

## Judge modes

- **diff**: token-by-token comparison with the answer (whitespace-insensitive).
- **checker**: your program decides.
- **score**: your scorer returns a number; `objective` says which direction is better.
- **none**: only crashes, timeouts and memory are checked.

Verdicts: `AC` accepted, `WA` wrong or invalid output, `RE` crash or non-zero exit,
`TLE`, `MLE`, `JE` (the judge itself failed: the harness needs fixing, not the solution).
