# Contests, coursework and AI assistance

**You are responsible for following the rules of every contest, course or employer you work
under.** AlgoFlight cannot know those rules. A platform's name tells it nothing: the same
site hosts rated contests where AI help is banned and practice archives where it is not.

## What AlgoFlight does

**It makes you say it.** Every project has a declared policy:

```toml
[compliance]
ai_assistance = "unspecified"   # allowed | forbidden | unspecified
contest = "Example Open 2027, round 2"
```

**It refuses where it can see a violation.** With `ai_assistance = "forbidden"`, every
command that works on the project (all but `doctor`, `init`, `demo` and `skills`) exits with code 3 when a known AI-agent environment variable is
present (for example the one Claude Code sets in its shell). You can also force this from
outside the project: `export ALGOFLIGHT_AI_ASSISTANCE=forbidden`. The environment can only
tighten the policy, never loosen it.

**It leaves a trail.** Each experiment record stores the policy in force, the contest
string, and any agent marker that was detected. Records are hashed into an append-only
journal, so the trail cannot be edited quietly.

**It tells agents to stop.** `algoflight context` ends with a notice unless the policy is
`allowed`, and the bundled `contest-compliance` skill instructs agents to ask before doing
anything when it is unspecified.

## What it does not do

- It does **not** detect AI use in general. Detection relies on environment variables that
  some agents set. An agent that does not set one, or a person pasting code from a chat
  window, is invisible to it. `forbidden` is a tripwire, not a guarantee.
- It does not decide what counts as assistance under your rules (autocomplete? search?
  a library you wrote last year with an assistant?). You do.
- It does not verify that the `contest` string is true.

## What it will never do

- Submit a solution to a judge.
- Download problem statements, tests or leaderboards, or log in anywhere.
- Try to recover hidden tests, or probe a judge for information.
- Send your code, inputs or results anywhere. It makes no network connections at all.

## Using it during a contest where tools are allowed

A local stress tester, benchmark harness and experiment log are ordinary tools, like a
debugger. Most contests allow software you run yourself; some restrict pre-written code or
third-party tools. Check. If AI assistance is banned, set `forbidden` before the contest
starts and use AlgoFlight by hand.

## Materials

Do not put problem statements, tests or scorers from an **ongoing** contest into a
repository you share, and do not ask others (or an agent) for help with them unless the
rules say you may. The examples shipped with AlgoFlight are original problems written for
this project.
