# Every algorithm improvement deserves evidence

*Design notes on AlgoFlight. Draft.*

## The two questions

Work on algorithmic code keeps returning to two questions. Is it correct? Did that change
make it better? Both have well-known answers that most of us skip: test against a slow
reference on random inputs, and measure on fixed cases with enough repetitions to tell
signal from noise. We skip them because the tooling is a pile of shell loops that each of
us rewrites and none of us trusts.

Coding agents sharpen the problem. An agent will happily report "optimised, 30% faster"
after one run, or after no run. A 2026 study of harness design for algorithm discovery
found that more capable models produced *evaluation hacks*, programs that exploit the
scoring function, at higher rates. The better the author, the more the referee matters.

AlgoFlight is a referee: a small local tool whose only job is to produce evidence.

## Rule 1: the evaluator is the only source of numbers

Every figure AlgoFlight prints comes from a process it ran. Wall time is measured around
spawn and `wait4`; CPU time and peak memory come from the kernel's accounting for that
child. Scores come from your scorer. Nothing is read from a log, a comment or a model's message.

Promotion is decided by gates, which are plain code over those measurements: all cases
pass; the evaluation is the one the champion was measured on; the objective improved
significantly; optionally, a locked holdout set agrees. A failed correctness gate cannot be
overridden by hand.

## Rule 2: pair by case

On a routing heuristic in the demo, scores across the 40 cases range from roughly 2,400 to
19,000. One change moves each by a few percent. Compare the two means and the variance
between cases drowns the effect. Compare each case with itself and it is unmistakable:
the third experiment improved all 40 cases, by 3.3% on average, 95% interval 3.0% to 3.7%.

So comparison is always per case on identical cases: the mean relative change, a percentile
bootstrap interval over cases, and a Wilcoxon signed-rank test that is exact for up to 50 pairs.

The same machinery is what makes rejection credible. The fourth idea, a different starting
tour, looked reasonable. It improved 6 cases and worsened 34: +2.1% (worse), p < 0.0001.
Rejected, and kept in the history with its reason.

## Rule 3: interleave when timing

Run program A twenty times and then program B twenty times, and whatever changed on the
machine in between is attributed to B. AlgoFlight shuffles the order every round and runs
one process at a time. It reports a ratio of medians with a bootstrap interval and requires
a minimum effect before calling a difference.

One thing this does not fix, and the documentation says so: the interval describes noise
within a session. Across four sessions on one laptop the same comparison gave 9.1×, 9.9×,
10.0× and 10.9×, each with a tight interval. The honest reading is "clearly about ten times
faster", not "10.86×".

## Rule 4: a counterexample must stay valid

Random testing against a brute-force reference finds bugs fast. On the demo's planted
off-by-one, the fifth input fails. The question is what you do next. A 25 KB failing input
is nearly useless; a two-line one explains the bug.

Shrinking by deleting bytes produces inputs the problem forbids, and then you are debugging
garbage. AlgoFlight does two things. Generators take a size parameter and small sizes are
tried first, so most failures are already small. And input-level delta debugging runs only
when you provide a validator; every candidate must be accepted by it and must fail the same
way. Removing three lines also tries decrementing a nearby count by three, which is what
makes it work on "n, then n items" formats. Given a minute, it takes that 25 KB input down
to the 8-byte minimum.

## Rule 5: make the referee tamper-evident

The scorer, checker, generator, case set and limits are hashed into an evaluation
fingerprint stored with every experiment. Change the scorer and the next experiment is not
comparable; the gates hold it for a person. Each record is hashed into an append-only
journal, and the champion is whatever the journal says it is.

This is evidence, not proof. Someone with write access can delete everything. And a
fingerprint cannot catch a solution that games an unchanged but weak scorer; validators and
a holdout set narrow that gap without closing it.

## What it is not

It has no model inside and no orchestration. It does not submit to judges or fetch
problems. It is not a sandbox: candidates get a scrubbed environment and a scratch
directory, which keeps your shell's secrets out of them and nothing more.

It also ships six short Agent Skills, written after reading a 2026 benchmark in which 92 of
98 public skills had no significant effect. Ours encode procedures agents skip (state the
hypothesis first, test before measuring, quote the verdict). Whether they help is
unmeasured, and the repository says so until that changes.

## Built small on purpose

Python standard library only. One JSON file per experiment and a JSONL journal instead of a
database, because files diff, merge and outlive tools. A dashboard with no build step.
The reasoning, including where it departs from more conventional choices, is in
`research/DESIGN_DECISIONS.md`.

`algoflight demo` runs all of the above on two small problems in under a minute.
