# Show HN draft

**Title:** Show HN: AlgoFlight – stress-test, benchmark and track algorithm experiments locally

**Text:**

I built AlgoFlight because I kept answering the same two questions badly: "is this solution
actually correct?" and "did my last change actually help?"

It is a local CLI (Python standard library only, no dependencies, no network) for
algorithmic code, mainly C++:

- `algoflight stress` runs your solution against a slow reference on random inputs, small
  ones first, and shrinks the failing input. On the bundled example it finds a planted
  off-by-one in 5 inputs and reduces it to 8 bytes. Counterexamples go to a vault and can be
  promoted to regression tests.

- `algoflight benchmark` interleaves runs of the commands in random order and reports a
  ratio of medians with a bootstrap interval, or says "no measurable difference".

- `algoflight experiment evaluate` records each change as an immutable experiment with a
  hypothesis, compares it to the current champion per test case (paired bootstrap, exact
  Wilcoxon signed-rank), and promotes, rejects or holds it. In the demo, three heuristic
  ideas are promoted and a fourth, which I expected to help, measures 2% worse and is rejected.

- The scorer, generator and case set are hashed into every record, so if the evaluation
  changes the next comparison is flagged rather than trusted. That matters more once a
  coding agent is editing the repository.

- There is a read-only local dashboard and a `capsule` export (HTML or Markdown) for
  attaching evidence to a pull request.

It is useful without any AI. If you do use an agent, the point is that it has to go through
the same gates you do; `algoflight context` gives it the state in a few hundred tokens.

Things it does not do: submit to judges, download problems, sandbox untrusted code (it is
explicit about that), or work natively on Windows. It has been developed on macOS; Linux
should work and I would like to hear where it does not.

`algoflight demo` runs the whole workflow in under a minute.

Repo: https://github.com/DataAthleteChamp/algoflight

I would especially like criticism of the statistics (docs/statistics.md lists what I think
the weak points are).
