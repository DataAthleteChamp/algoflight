"""Terminal primitives: colour, alignment, number formatting, progress.

No dependency on a terminal library. Colour is used for state, never for
decoration, and everything degrades to plain text when piped or when
NO_COLOR is set.
"""

from __future__ import annotations

import os
import re
import sys
import time

_ANSI = re.compile(r"\x1b\[[0-9;]*m")
_CODES = {
    "bold": "1", "dim": "2", "red": "31", "green": "32", "yellow": "33",
    "blue": "34", "magenta": "35", "cyan": "36", "gray": "90",
}


def _wants_color(stream) -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    return hasattr(stream, "isatty") and stream.isatty() and os.environ.get("TERM") != "dumb"


COLOR = _wants_color(sys.stdout)
UNICODE = (getattr(sys.stdout, "encoding", "") or "").lower().replace("-", "") in ("utf8", "utf8sig")


def style(text: str, *names: str) -> str:
    if not COLOR or not names:
        return text
    return f"\x1b[{';'.join(_CODES[name] for name in names)}m{text}\x1b[0m"


def glyph(fancy: str, plain: str) -> str:
    return fancy if UNICODE else plain


def width(text: str) -> int:
    return len(_ANSI.sub("", text))


def pad(text: str, size: int, align: str = "<") -> str:
    gap = max(0, size - width(text))
    return (" " * gap + text) if align == ">" else (text + " " * gap)


def table(rows: list[list[str]], headers: list[str] | None = None, align: str = "", indent: int = 2) -> str:
    """Aligned columns separated by two spaces. `align` is one of `<`/`>` per column."""
    all_rows = ([headers] if headers else []) + rows
    if not all_rows:
        return ""
    columns = max(len(row) for row in all_rows)
    sizes = [max(width(row[i]) for row in all_rows if i < len(row)) for i in range(columns)]
    lines = []
    for index, row in enumerate(all_rows):
        cells = []
        for i, cell in enumerate(row):
            direction = align[i] if i < len(align) else "<"
            text = style(cell, "dim") if headers and index == 0 else cell
            cells.append(pad(text, sizes[i], direction))
        lines.append(" " * indent + "  ".join(cells).rstrip())
    return "\n".join(lines)


def number(value: float | None, digits: int = 1) -> str:
    """Thousands separated by thin spaces; integers shown without decimals."""
    if value is None:
        return glyph("–", "-")
    if float(value).is_integer() and abs(value) < 1e15:
        text = f"{int(value):,}"
    else:
        text = f"{value:,.{digits}f}"
    return text.replace(",", glyph(" ", ","))


def seconds(value: float | None) -> str:
    if value is None:
        return glyph("–", "-")
    if value >= 100:
        return f"{value:.0f} s"
    if value >= 1:
        return f"{value:.2f} s"
    if value >= 1e-3:
        return f"{value * 1e3:.1f} ms"
    return f"{value * 1e6:.0f} {glyph('µs', 'us')}"


def memory(kilobytes: float | None) -> str:
    if not kilobytes:
        return glyph("–", "-")
    if kilobytes >= 1024 * 1024:
        return f"{kilobytes / 1024 / 1024:.2f} GB"
    return f"{kilobytes / 1024:.1f} MB"


def percent(value: float | None, digits: int = 2) -> str:
    if value is None:
        return glyph("–", "-")
    text = f"{value * 100:+.{digits}f}%"
    return text.replace("-", glyph("−", "-"))


def p_value(p: float | None) -> str:
    if p is None:
        return glyph("–", "-")
    if p < 0.0001:
        return "p < 0.0001"
    return f"p = {p:.4f}" if p < 0.01 else f"p = {p:.3f}"


def sparkline(values: list[float]) -> str:
    if not values:
        return ""
    bars = "▁▂▃▄▅▆▇█" if UNICODE else "_.-=^"
    low, high = min(values), max(values)
    span = (high - low) or 1.0
    return "".join(bars[min(len(bars) - 1, int((v - low) / span * len(bars)))] for v in values)


def clip(text: str, limit: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1] + glyph("…", "~")


class Progress:
    """One self-overwriting status line on stderr; silent when not a terminal."""

    def __init__(self, enabled: bool | None = None):
        self.enabled = sys.stderr.isatty() if enabled is None else enabled
        self.last = 0.0
        self.shown = False

    def update(self, text: str, force: bool = False) -> None:
        if not self.enabled:
            return
        now = time.monotonic()
        if not force and now - self.last < 0.05:
            return
        self.last = now
        columns = os.get_terminal_size(sys.stderr.fileno()).columns if sys.stderr.isatty() else 80
        sys.stderr.write("\r\x1b[2K" + text[: columns - 1])
        sys.stderr.flush()
        self.shown = True

    def clear(self) -> None:
        if self.enabled and self.shown:
            sys.stderr.write("\r\x1b[2K")
            sys.stderr.flush()
            self.shown = False

    def __call__(self, event: str, **data) -> None:
        if event == "build" and not data.get("cached"):
            self.update(f"  compiled {data['name']}", force=True)
        elif event == "generate":
            self.update(f"  generating cases  {data['done']}/{data['total']}")
        elif event == "case":
            failed = "" if data["record"]["verdict"] == "AC" else f"  last: {data['record']['verdict']}"
            self.update(f"  running  {bar(data['done'] / data['total'])}  {data['done']}/{data['total']}{failed}")
        elif event == "stress":
            total = f"/{data['total']}" if data.get("total") else ""
            self.update(f"  stress  {data['tested']}{total} inputs  {data['elapsed']:.1f}s")
        elif event == "shrink":
            self.update(f"  shrinking the counterexample ({data['method']})", force=True)
        elif event == "bench":
            self.update(f"  {data['phase']}  {bar(data['done'] / max(1, data['total']))}  {data['done']}/{data['total']}")
        elif event == "holdout":
            self.update("  measuring the holdout set", force=True)
        elif event == "profile":
            self.update(f"  sampling with {data['tool']}", force=True)


def bar(fraction: float, size: int = 24) -> str:
    filled = int(round(max(0.0, min(1.0, fraction)) * size))
    return glyph("█", "#") * filled + glyph("░", ".") * (size - filled)
