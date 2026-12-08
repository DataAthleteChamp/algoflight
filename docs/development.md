# Development

```sh
uv venv && uv pip install -e . pytest hypothesis ruff
.venv/bin/pytest                 # unit, property and end-to-end tests (needs c++)
.venv/bin/ruff check src tests
```

The end-to-end tests copy `examples/` to a temp directory and drive the real CLI with a
real compiler. They are deterministic because the example solvers are.

## Browser tests and screenshots

Uses `playwright-core` with the system Chrome (no browser download).

```sh
algoflight demo /tmp/af-demo
algoflight dashboard -C /tmp/af-demo/courier --no-open &
cd tests/browser && npm install
node smoke.mjs http://127.0.0.1:8642/                               # pages render, no console errors
node screenshots.mjs http://127.0.0.1:8642/ ../../assets/screenshots  # full-page captures
node record.mjs http://127.0.0.1:8642/ /tmp/af-video               # then convert with ffmpeg

# README images (hero and strip): also serve the window-sum demo for the vault page
algoflight dashboard -C /tmp/af-demo/window-sum --no-open --port 8662 &
node compose.mjs http://127.0.0.1:8642/ http://127.0.0.1:8662/ ../../assets
```

`compose.mjs` only frames real captures in a plain window border; it draws nothing itself.

Screenshots in `assets/` must come from a real run like this one. No mock-ups.

## Conventions

- The core has no runtime dependencies. Adding one needs a reason in
  `research/DESIGN_DECISIONS.md`.
- Functions in `api.py` return plain dicts and never print. Rendering lives in `render.py`.
- A number shown to the user must come from a measurement made by this code.
- New behaviour needs a test that fails without it. Statistics get a hand-derived expected value.
- User-supplied strings reach the browser only through `textContent`.
