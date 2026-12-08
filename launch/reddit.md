# Reddit draft

Suggested communities: r/cpp (tooling angle), r/algorithms, and one competitive-programming
community. Read each community's self-promotion rules first; post once, answer questions,
do not cross-post the same text.

**Title:** I wrote a local tool that stress-tests solutions, shrinks the failing input, and tells you with a confidence interval whether a change helped

**Body:**

Open source (MIT), Python standard library only, works with any language that reads stdin
and writes stdout; C, C++ and Python build themselves.

What it does:

- **Stress testing.** `algoflight stress fast.cpp --against brute.cpp --gen gen.cpp` and it
  searches for a mismatch, smallest inputs first, then shrinks what it finds while keeping
  the input valid (it checks candidates with your validator). `--sanitize` adds ASan and UBSan.
- **A vault.** Failing inputs are kept with expected and actual output, and one command
  turns one into a regression test.
- **Benchmarks you can defend.** Interleaved runs, medians, bootstrap interval.
- **Experiment tracking for heuristics.** Each change is compared with the current best per
  test case; it gets promoted, rejected or held, and the reason is recorded.
- **A local dashboard**, read-only, no account.

What it deliberately does not do: talk to any judge, submit, scrape, or decide whether AI
assistance is allowed in your contest. There is a setting to declare that, and the docs are
plain about what it can and cannot enforce.

`algoflight demo` shows all of it on two small made-up problems.

https://github.com/DataAthleteChamp/algoflight

Feedback I am looking for: generators and input formats where the shrinker does badly.
