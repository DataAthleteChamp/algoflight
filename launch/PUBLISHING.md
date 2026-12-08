# Before anything goes public

## Checklist (owner)

- [ ] Contest rules: no ongoing contest you are in restricts publishing tooling like this.
- [ ] Employer policy: open-source contribution and IP assignment checked.
- [ ] Name: trademark search for "AlgoFlight" done (package registries and GitHub were
      clear on 2026-12-08; trademarks were not checked).
- [ ] `git log` and the working tree contain nothing private: `git grep -n -i -E "token|secret|password|api[_-]?key"`.
- [ ] Tests pass on Linux (CI has never run; run it on a private repository first).
- [ ] Decide the dashboard stack question (D3 in `research/DESIGN_DECISIONS.md`).
- [ ] Replace `<this repository>` in README.md and CONTRIBUTING.md with the real URL.
- [ ] Add a real private contact to SECURITY.md.
- [ ] Re-run `algoflight demo` and refresh the numbers and screenshots.

## Commands (not run; for when the checklist is done)

Private first, so CI can be seen working before anyone else looks:

```sh
gh repo create algoflight --private --source . --remote origin \
  --description "The open-source algorithm engineering lab for humans and AI agents. Stress-test, benchmark, profile and reproduce every improvement."
git push -u origin main
gh repo edit --add-topic algorithms,benchmarking,stress-testing,competitive-programming,cpp,optimization,heuristics,reproducibility,developer-tools,agent-skills
```

When ready to go public:

```sh
gh repo edit --visibility public --accept-visibility-change-consequences
git tag -a v0.1.0 -m "AlgoFlight 0.1.0" && git push origin v0.1.0
gh release create v0.1.0 --title "AlgoFlight 0.1.0" --notes-file launch/release-notes-0.1.0.md
```

PyPI (separate decision): `uv build && uv publish`.
