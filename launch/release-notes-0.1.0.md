# AlgoFlight 0.1.0

First release. AlgoFlight is a local command-line tool that tells you, with evidence,
whether an algorithm is correct and whether a change made it better.

```sh
pip install .        # from a checkout; not on PyPI yet
algoflight demo      # the whole workflow on two small problems, under a minute, no API key
```

**In this release**

- `stress`: differential testing with input shrinking, and a vault of counterexamples that
  can become permanent regression tests
- `benchmark`: interleaved timing with a confidence interval on the speed-up
- `experiment`: immutable experiment records, a champion, and quality gates that promote,
  reject or hold each candidate on paired per-case statistics
- `reproduce`, `profile`, `context`, `capsule`, and a read-only local `dashboard`
- six Agent Skills for coding agents, and a declared policy for contests where AI help is restricted

**Honest limits**

- Developed and tested on macOS (Apple Silicon). Linux is supported by design; please report what breaks.
- Isolation is not a sandbox. Do not evaluate code you do not trust.
- The bundled skills are validated for format only. Whether they improve agent results is unmeasured.

Standard library only, MIT licensed. Details in the README and `docs/`.
