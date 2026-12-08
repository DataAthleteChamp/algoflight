# AlgoFlight Agent Skills

Six small skills in the [Agent Skills](https://agentskills.io/specification) format. Each one
is a procedure an agent tends to skip, written around AlgoFlight commands so the work is done
by deterministic tools and the skill stays short.

| skill | use it when |
|---|---|
| `experiment-design` | about to change an algorithm to improve a score or a runtime |
| `stress-testing` | a solution may be wrong and there is (or could be) a slow reference |
| `cpp-correctness` | C++ crashes, overflows, or gives answers that differ between builds |
| `benchmarking` | a claim of "faster" or "better" needs evidence |
| `cpp-performance` | a correct C++ program is too slow |
| `contest-compliance` | the work may be for a contest, course or employer with rules about AI |

## Install

A skill is a directory with a `SKILL.md`. Copy the ones you want to wherever your agent
looks for skills:

    algoflight skills install .claude/skills      # Claude Code, project scope
    algoflight skills install ~/.claude/skills    # Claude Code, personal scope

For other agents that read the Agent Skills format, copy the same directories to the
location that agent documents.

## Status

The frontmatter of every skill is validated against the specification by the test suite
(`tests/test_skills.py`). Loading them inside Claude Code, Codex or any other agent has
**not** been tested yet, so treat the install paths above as the documented convention, not
as a verified integration. Whether a given skill actually improves an agent's results has
**not** been measured yet: see `research/PAPERS.md` (SWE-Skills-Bench) for why that matters
and `docs/roadmap.md` for the planned with/without evaluation.
