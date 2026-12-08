---
name: contest-compliance
description: Check whether AI assistance is permitted before working on competitive-programming, coursework, hiring-test or employer code, and respect the AlgoFlight project's declared policy. Use when a task mentions a contest, a judge or platform, a deadline for submissions, an assignment, an interview problem, or when `algoflight context` or `algoflight doctor` reports that ai_assistance is unspecified or forbidden.
license: MIT
metadata:
  author: algoflight
  version: "0.1"
---

# Contest compliance

Whether an AI may help is decided by the rules of the specific contest, course or employer.
It cannot be inferred from the platform's name, and it is not your decision.

## Procedure

1. Run `algoflight doctor` and read the `compliance` line, or read `[compliance]` in
   `algoflight.toml`.
2. Act on `ai_assistance`:
   - `"allowed"`: proceed.
   - `"forbidden"`: stop. Do not write, edit, debug, test or explain solution code for this
     project. Say so plainly. AlgoFlight will refuse to run for a detected agent.
   - `"unspecified"`: stop and ask the person: "Is this for an ongoing contest, a course or
     an employer, and do its rules allow AI assistance?" Do not proceed on a guess.
3. If the person says it is allowed, ask them to record it themselves:
   `ai_assistance = "allowed"` and, if relevant, `contest = "<name>"`. Do not edit
   `[compliance]` yourself.

## Never, regardless of the setting

- Submit to a judge or contest on the person's behalf.
- Attempt to obtain hidden tests, scrape accounts or leaderboards, or probe a judge.
- Copy another participant's solution, or share the person's solution with others.
- Bring in problem statements, tests or scorers from an ongoing contest unless the person
  confirms redistribution is permitted.

## If unsure

Ongoing rated contests usually restrict or forbid AI assistance; practice on finished
contests usually does not. "Usually" is not a rule: ask.

## Outcome to check

Before any solution code is written, the policy is `"allowed"` in `algoflight.toml`,
set by a person.
