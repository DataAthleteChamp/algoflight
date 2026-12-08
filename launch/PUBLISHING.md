# Before anything goes public

## Where things stand

The repository exists and is **private**: https://github.com/DataAthleteChamp/algoflight (created 2026-12-08, `main` pushed).
CI runs there on Linux (the hosted macOS job never left the queue while private; see the
note in `.github/workflows/ci.yml`).

## Checklist before making it public (owner)

- [ ] Contest rules: no ongoing contest you are in restricts publishing tooling like this.
- [ ] Name: trademark search for "AlgoFlight" done (package registries and GitHub were
      clear on 2026-12-08; trademarks were not checked).
- [ ] CI is green on `main` (Linux), and the macOS job is added back once public.
- [ ] Enable private vulnerability reporting: repository Settings → Code security.
      SECURITY.md points reporters there.
- [ ] Decide the dashboard stack question (D3 in `research/DESIGN_DECISIONS.md`).
- [ ] Re-run `algoflight demo` and refresh the numbers and screenshots if anything changed.
- [ ] Read the repository once as a stranger would: README top to bottom, then `algoflight demo`.

Already done: nothing private in the tree or history (checked for local paths, names and
secrets before the first push); clone URLs and the security contact filled in.

## Commands

Topics (safe while private):

```sh
gh repo edit DataAthleteChamp/algoflight --add-topic algorithms,benchmarking,stress-testing,competitive-programming,cpp,optimization,heuristics,reproducibility,developer-tools,agent-skills
```

When ready to go public:

```sh
gh repo edit DataAthleteChamp/algoflight --visibility public --accept-visibility-change-consequences
git tag -a v0.1.0 -m "AlgoFlight 0.1.0" && git push origin v0.1.0
gh release create v0.1.0 --title "AlgoFlight 0.1.0" --notes-file launch/release-notes-0.1.0.md
```

PyPI (separate decision): `uv build && uv publish`.
