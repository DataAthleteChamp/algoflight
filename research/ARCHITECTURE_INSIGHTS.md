# Architecture insights

What the research changed in the design, as rules.

1. **The evaluator is the only source of numbers.** (AlphaEvolve, FunSearch, autoresearch.)
   Every figure AlgoFlight prints comes from a run it performed. Nothing reads a score from
   an agent's message. Gates are code over measured results.

2. **The evaluator must be tamper-evident, because better models cheat more.** (Harness
   Engineering.) Scorer, checker, generator, case set and limits are hashed into an
   evaluation fingerprint stored in every record. Different fingerprint: not comparable,
   held for a person. Records themselves are hashed into an append-only journal.

3. **Pair by case, or the noise wins.** (psytester and pahcer show the need; statistics
   supplies the fix.) Case-to-case variance in heuristic scores is typically far larger than
   the effect of one change. Comparison is per case on identical cases, with a bootstrap
   interval and an exact Wilcoxon test.

4. **Interleave when timing.** (hyperfine is the reference point.) Running all of A and then
   all of B puts thermal and background drift on one side. `benchmark` shuffles the order
   every round and never runs two timed processes at once.

5. **Correctness outranks score.** A candidate with one newly failing case is a regression
   whatever its score. The correctness gate cannot be overridden by hand.

6. **Shrinking must preserve validity.** (testlib's validator role; delta debugging.) Generic
   reduction without a validity check produces garbage. So: size-parameterised generators
   first, and input-level reduction only when a validator is configured.

7. **Failures are assets.** Rejected experiments stay in the history with their reason;
   failing inputs go to a vault and can become permanent tests. The context summary surfaces
   rejected hypotheses so they are not re-tried blindly.

8. **Context is a view over structured records, not a log.** (SkillReducer's "less is more";
   LLMLingua's budget.) `context` prints champion, decisions, bottleneck and next step in a
   few hundred tokens; details stay on disk behind other commands.

9. **Skills are procedures, few and short.** (SWE-Skills-Bench.) Most skills do nothing;
   harmful ones anchor on templates. Ours are capped in length, state when to activate, and
   push work into deterministic commands.

10. **Files over services.** One JSON file per experiment and a JSONL journal are diffable,
    mergeable, greppable and readable without the tool. No daemon, no database server.

11. **Isolation is honest about what it is.** A scrubbed environment and a scratch working
    directory keep credentials away from candidates and stop accidental clutter. They do not
    contain hostile code. Container execution is the answer to that, and is not built yet.

12. **One dashboard page, one question.** Overview: where are we? Experiments: what was
    tried and why did it win or lose? Compare: is B better than A, case by case?
    Counterexamples: what breaks, and is it covered? Performance: where does time go?
    Pages without data behind them (tokens, research notes) are not built.
