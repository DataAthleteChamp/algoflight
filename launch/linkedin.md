# LinkedIn draft

Most performance claims I have made in code review were guesses. "This should be faster."
"This heuristic looks better on the cases I tried."

I have been building a tool to stop doing that. AlgoFlight is an open-source, local
command-line lab for algorithmic code:

→ it searches for the input that breaks your solution, then shrinks it to something you can read
→ it measures A against B with interleaved runs and a confidence interval
→ it records every change as an experiment and lets deterministic gates decide whether it
  replaces the current best

The detail I find most useful in practice: failed ideas are kept. In the demo, an idea I
expected to help makes the result 2% worse, and that is recorded with the evidence instead
of quietly disappearing.

It needs no AI, no account and no network. If you work with a coding agent, it gives the
agent the same rule you have: no claim without a measurement.

MIT licensed. `algoflight demo` runs the full workflow in under a minute.

https://github.com/DataAthleteChamp/algoflight
