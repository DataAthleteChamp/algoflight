# Design decisions

Each entry: the decision, why, and what would make us revisit it.

## D1. Standard-library-only core, instead of Typer + Rich

**Decision.** The CLI uses `argparse` and a 150-line terminal module. Runtime dependencies: none.

**Why.** The audience includes contest laptops and locked-down machines. `uvx algoflight`
or `pip install` must work without a compiler for wheels, without network for a dependency
tree, and must start fast (the CLI is invoked in tight loops by agents). Our terminal needs
(aligned columns, a progress line, colour for state) are small.

**Revisit when.** We need live multi-panel terminal layouts, or shell completion becomes a
frequent request. Typer and Rich are sound choices; the cost is the dependency, not quality.

## D2. JSON files and a JSONL journal, instead of SQLite

**Decision.** One immutable JSON file per experiment, content-addressed source snapshots,
and an append-only `journal.jsonl` from which champion and decisions are derived.

**Why.** Immutability and tamper evidence are simplest with write-once files and a hash
journal. Files diff, merge across branches and worktrees, and are readable with `jq` and no
AlgoFlight. Listing reads every record; at about 50 KB each that is fine into the low
thousands.

**Revisit when.** A project passes a few thousand experiments, or we need cross-project
queries. SQLite would then be an *index* built from the files, not the source of truth.

## D3. A no-build dashboard on `http.server`, instead of FastAPI + React + Vite + Tailwind

**Decision.** A read-only JSON API on the standard library server, and a frontend in plain
HTML, CSS and JavaScript modules with hand-written SVG charts. No Node toolchain, no bundle.

**Why.** It ships inside the Python wheel with nothing to build, so the dashboard works the
moment the package is installed and contributors do not need Node. The API surface is five
GET routes. The cost: more hand-written DOM code, and no component library.

**Revisit when.** The dashboard needs rich client state (multi-select comparison, saved
views, live editing). The JSON API is the stable boundary, so a React client can replace the
static one without touching the engine. **This is the largest departure from the proposed
stack and is the first decision to reopen if the project owner prefers the React route.**

## D4. Playwright only as a development tool

**Decision.** Browser smoke tests and screenshots use `playwright-core` driving the system
Chrome, from `tests/browser/`. It is not a Python dependency and not needed to run anything.

## D5. pytest + Hypothesis for tests

**Decision.** As proposed. Property tests cover the shrinker (result is always valid, still
failing, never larger) and the statistics (bounds, symmetry). End-to-end tests drive the
real CLI against a real compiler on the bundled examples.

## D6. The evaluation fingerprint, with one relaxation

**Decision.** Two experiments are comparable when judge programs, limits and baseline cases
match. Cases *added* to the candidate (a new regression test, more seeds) do not break
comparability; removed or altered cases do.

**Why.** Promoting a counterexample to a regression test must not orphan the champion.

## D7. Three gate outcomes, not two

**Decision.** `promote`, `reject`, `hold`. Inconclusive or identical results are held, not
rejected: "no evidence" is different from "evidence against".

## D8. Holdout is consulted late and shown thin

**Decision.** The locked holdout set runs only for candidates that already passed every
other gate. Only its summary is displayed; the number of times it was consulted is reported.

**Why.** Every look at a holdout set leaks a little of it. This does not make overfitting
impossible; it makes it slower and visible.

## D9. Compliance is declared, opt-out is impossible, enforcement is best-effort

**Decision.** `[compliance] ai_assistance` is `allowed`, `forbidden` or `unspecified`. With
`forbidden`, the CLI refuses to run when it detects a known agent environment variable.
Every record stamps the policy and any detected agent marker. The environment can tighten
the policy but never loosen it.

**Why.** The tool cannot know a contest's rules, and cannot reliably detect an agent. It can
make the declaration explicit, leave an audit trail, and refuse in the cases it can see.
`docs/compliance.md` says plainly what this does not do.

## D10. No submission, scraping or judge integration

**Decision.** AlgoFlight never talks to a contest site. Not planned.

## D11. Process isolation now, containers later

**Decision.** Candidates get an allow-listed environment, a scratch working directory, a
wall-clock kill and a post-hoc memory verdict. Hard memory limits and container execution
are roadmap items.

**Why.** `RLIMIT_AS` is unreliable on macOS and distorts sanitizer builds; doing it properly
means cgroups or a container, which deserves its own design.

## D12. Git worktrees are not wired in yet

**Decision.** Candidates are isolated as separate targets or files for now. The store lives
at the project root, so worktrees would split the history.

**Revisit when.** We add a store location shared across worktrees (via git's common dir).

## D13. MIT licence

**Decision.** As proposed. No third-party code is vendored, so there are no notices to carry.
