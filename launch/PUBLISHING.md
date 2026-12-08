# Publishing status

## Where things stand

The source is **public**: https://github.com/DataAthleteChamp/algoflight (made public on
2026-12-08 on the owner's instruction). There is no tagged release, no PyPI package, and
none of the launch drafts in this directory have been posted.

Checked before the switch: the whole history was scanned for local paths, names, e-mail
addresses and tokens (none found); commits carry only the owner's GitHub no-reply identity;
tests and the demo pass on macOS and on Linux in CI. Private vulnerability reporting is
enabled, as SECURITY.md promises.

## Still open (owner)

- [ ] Trademark search for "AlgoFlight" (package registries and GitHub were clear on
      2026-12-08; trademarks were not checked). Do this before a tagged release or PyPI upload.
- [ ] macOS in CI: hosted macOS jobs never left the queue (see the note in
      `.github/workflows/ci.yml`). Check the account's Actions settings and usage limits.
- [ ] Decide the dashboard stack question (D3 in `research/DESIGN_DECISIONS.md`).
- [ ] Re-run `algoflight demo` and refresh numbers and images before posting anything
      (`docs/development.md` has the commands).
- [ ] Read the repository once as a stranger would: README top to bottom, then `algoflight demo`.

## Commands for later

First release:

```sh
git tag -a v0.1.0 -m "AlgoFlight 0.1.0" && git push origin v0.1.0
gh release create v0.1.0 --title "AlgoFlight 0.1.0" --notes-file launch/release-notes-0.1.0.md
```

PyPI (separate decision): `uv build && uv publish`.
