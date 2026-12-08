/* AlgoFlight charts: small, dependency-free SVG charts.
   Shared by the dashboard and by exported capsules (where this file is inlined).
   Every label goes in through textContent: experiment names and hypotheses are
   user data and are never parsed as HTML. */
const AF = (() => {
  const NS = "http://www.w3.org/2000/svg";
  const svg = (name, attrs, parent) => {
    const node = document.createElementNS(NS, name);
    for (const key in attrs) node.setAttribute(key, attrs[key]);
    if (parent) parent.appendChild(node);
    return node;
  };
  const html = (tag, cls, text, parent) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    if (parent) parent.appendChild(node);
    return node;
  };
  const token = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

  const fmt = {
    num(v, digits = 1) {
      if (v == null || Number.isNaN(v)) return "–";
      return v.toLocaleString("en-US", { maximumFractionDigits: Number.isInteger(v) ? 0 : digits }).replace(/,/g, " ");
    },
    axis(v, span) {
      const abs = Math.abs(v);
      if (span >= 10000) return (v / 1000).toLocaleString("en-US", { maximumFractionDigits: 1 }) + "K";
      if (span < 1 && abs < 10) return v.toFixed(2);
      return v.toLocaleString("en-US", { maximumFractionDigits: span < 10 ? 1 : 0 }).replace(/,/g, " ");
    },
    pct(v, digits = 2) {
      if (v == null) return "–";
      return (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v * 100).toFixed(digits) + "%";
    },
    secs(v) {
      if (v == null) return "–";
      if (v >= 1) return v.toFixed(2) + " s";
      if (v >= 1e-3) return (v * 1e3).toFixed(1) + " ms";
      return (v * 1e6).toFixed(0) + " µs";
    },
    mem(kb) { return kb ? (kb / 1024).toFixed(1) + " MB" : "–"; },
  };

  function ticks(min, max, count = 4) {
    if (min === max) { min -= 1; max += 1; }
    const raw = (max - min) / count;
    const power = Math.pow(10, Math.floor(Math.log10(raw)));
    const step = [1, 2, 2.5, 5, 10].map((m) => m * power).find((s) => s >= raw);
    const out = [];
    for (let v = Math.ceil(min / step) * step; v <= max + step * 1e-9; v += step) out.push(Math.abs(v) < step * 1e-9 ? 0 : v);
    return out;
  }

  const tip = {
    node: null,
    show(event, title, rows) {
      const node = this.node || (this.node = document.getElementById("tip"));
      if (!node) return;
      node.replaceChildren();
      if (title) html("div", "t", title, node);
      for (const row of rows) {
        const line = html("div", "r", null, node);
        const name = html("span", "n", null, line);
        if (row.color) { const key = html("i", null, null, name); key.style.background = row.color; }
        name.appendChild(document.createTextNode(row.name));
        html("b", null, row.value, line);
      }
      node.hidden = false;
      const box = node.getBoundingClientRect();
      let x = event.clientX + 14, y = event.clientY + 14;
      if (x + box.width > innerWidth - 8) x = event.clientX - box.width - 14;
      if (y + box.height > innerHeight - 8) y = event.clientY - box.height - 14;
      node.style.left = Math.max(8, x) + "px";
      node.style.top = Math.max(8, y) + "px";
    },
    hide() { if (this.node) this.node.hidden = true; },
  };

  function legend(container, entries) {
    if (!entries || entries.length < 2) return;
    const row = html("div", "legend", null, container);
    for (const entry of entries) {
      const item = html("span", null, null, row);
      const key = html("i", entry.kind || "line", null, item);
      if (entry.kind === "ring") key.style.borderColor = entry.color; else key.style.background = entry.color;
      item.appendChild(document.createTextNode(entry.name));
    }
  }

  function frame(container, height, left = 52) {
    const width = Math.max(260, container.clientWidth || 600);
    const root = svg("svg", { viewBox: `0 0 ${width} ${height}`, height, role: "img" }, container);
    return { root, width, height, left, right: width - 14, top: 10, bottom: height - 26 };
  }

  function yAxis(f, lo, hi, format) {
    const marks = ticks(lo, hi);
    const scale = (v) => f.bottom - ((v - lo) / (hi - lo || 1)) * (f.bottom - f.top);
    for (const mark of marks) {
      const y = scale(mark);
      svg("line", { x1: f.left, x2: f.right, y1: y, y2: y, stroke: token("--grid"), "stroke-width": 1 }, f.root);
      svg("text", { x: f.left - 8, y: y + 3.5, "text-anchor": "end" }, f.root).textContent = format(mark, hi - lo);
    }
    return scale;
  }

  /* Line chart over an ordered set of labels.
     cfg: { labels, series: [{name, values, color, step, width}], markers: [{i, value, color, hollow}],
            legend, height, yFormat, yDomain: [lo, hi], endLabel, tooltip(i) -> {title, rows}, label } */
  function line(container, cfg) {
    container.replaceChildren();
    legend(container, cfg.legend);
    const holder = html("div", "chart", null, container);
    holder.tabIndex = 0;
    if (cfg.label) holder.setAttribute("aria-label", cfg.label);
    const f = frame(holder, cfg.height || 230);
    const n = cfg.labels.length;
    const all = [];
    for (const s of cfg.series) for (const v of s.values) if (v != null) all.push(v);
    for (const m of cfg.markers || []) all.push(m.value);
    if (!all.length) return;
    let lo = Math.min(...all), hi = Math.max(...all);
    if (cfg.yDomain) {
      [lo, hi] = cfg.yDomain;  // a fixed scale, e.g. 0..100 for a share
    } else {
      const padding = (hi - lo || Math.abs(hi) || 1) * 0.08;
      lo -= padding; hi += padding;
    }
    const y = yAxis(f, lo, hi, cfg.yFormat || fmt.axis);
    const x = (i) => (n === 1 ? (f.left + f.right) / 2 : f.left + (i / (n - 1)) * (f.right - f.left - 8) + 4);
    svg("line", { x1: f.left, x2: f.right, y1: f.bottom, y2: f.bottom, stroke: token("--axis"), "stroke-width": 1 }, f.root);
    const every = Math.max(1, Math.ceil(n / 9));
    for (let i = 0; i < n; i++) {
      if (i % every && i !== n - 1) continue;
      if (i === n - 1 && (n - 1) % every && (n - 1) % every < every / 2 && n > 2) continue;
      svg("text", { x: x(i), y: f.bottom + 16, "text-anchor": "middle" }, f.root).textContent = cfg.labels[i];
    }
    for (const s of cfg.series) {
      let d = "", prev = null;
      s.values.forEach((v, i) => {
        if (v == null) return;
        if (prev == null) d += `M${x(i)},${y(v)}`;
        else if (s.step) d += `H${x(i)}V${y(v)}`;
        else d += `L${x(i)},${y(v)}`;
        prev = v;
      });
      if (s.step && prev != null) d += `H${x(n - 1)}`;
      svg("path", { d, fill: "none", stroke: s.color, "stroke-width": s.width || 2, "stroke-linejoin": "round", "stroke-linecap": "round" }, f.root);
    }
    const surface = token("--surface");
    for (const m of cfg.markers || []) {
      svg("circle", m.hollow
        ? { cx: x(m.i), cy: y(m.value), r: 3.5, fill: surface, stroke: m.color, "stroke-width": 2 }
        : { cx: x(m.i), cy: y(m.value), r: 5, fill: m.color, stroke: surface, "stroke-width": 2 }, f.root);
    }
    if (cfg.endLabel) {
      const anchorRight = x(cfg.endLabel.i) > f.right - 120;
      svg("text", {
        x: x(cfg.endLabel.i) + (anchorRight ? -9 : 9), y: y(cfg.endLabel.value) - 9,
        "text-anchor": anchorRight ? "end" : "start", class: "direct",
      }, f.root).textContent = cfg.endLabel.text;
    }
    if (!cfg.tooltip) return;
    const cross = svg("line", { y1: f.top, y2: f.bottom, stroke: token("--axis"), "stroke-width": 1, visibility: "hidden" }, f.root);
    const hit = svg("rect", { x: f.left, y: f.top, width: f.right - f.left, height: f.bottom - f.top, fill: "transparent" }, f.root);
    let current = n - 1;
    const point = (i, event) => {
      current = Math.max(0, Math.min(n - 1, i));
      cross.setAttribute("x1", x(current)); cross.setAttribute("x2", x(current)); cross.setAttribute("visibility", "visible");
      const info = cfg.tooltip(current);
      tip.show(event, info.title, info.rows);
    };
    const nearest = (event) => {
      const box = f.root.getBoundingClientRect();
      const px = ((event.clientX - box.left) / box.width) * f.width;
      let best = 0;
      for (let i = 1; i < n; i++) if (Math.abs(x(i) - px) < Math.abs(x(best) - px)) best = i;
      return best;
    };
    hit.addEventListener("pointermove", (event) => point(nearest(event), event));
    hit.addEventListener("pointerleave", () => { cross.setAttribute("visibility", "hidden"); tip.hide(); });
    if (cfg.onSelect) hit.addEventListener("click", (event) => cfg.onSelect(nearest(event)));
    holder.addEventListener("keydown", (event) => {
      if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
      event.preventDefault();
      const box = f.root.getBoundingClientRect();
      const next = current + (event.key === "ArrowRight" ? 1 : -1);
      point(next, { clientX: box.left + (x(Math.max(0, Math.min(n - 1, next))) / f.width) * box.width, clientY: box.top + 30 });
    });
    holder.addEventListener("blur", () => { cross.setAttribute("visibility", "hidden"); tip.hide(); });
  }

  /* Diverging columns around zero, one per item, in the order given.
     cfg: { items: [{label, value, rows}], better: +1|-1, height, names: [better, worse], label } */
  function diverging(container, cfg) {
    container.replaceChildren();
    const good = token("--accent"), bad = token("--warm"), flat = token("--neutral");
    legend(container, [
      { name: cfg.names ? cfg.names[0] : "better", color: good, kind: "box" },
      { name: cfg.names ? cfg.names[1] : "worse", color: bad, kind: "box" },
    ]);
    const holder = html("div", "chart", null, container);
    if (cfg.label) holder.setAttribute("aria-label", cfg.label);
    const f = frame(holder, cfg.height || 220);
    const values = cfg.items.map((item) => item.value);
    let lo = Math.min(0, ...values), hi = Math.max(0, ...values);
    const padding = (hi - lo || 0.01) * 0.08;
    if (lo < 0) lo -= padding;
    if (hi > 0) hi += padding;
    if (lo === hi) { lo = -0.01; hi = 0.01; }
    const y = yAxis(f, lo, hi, (v) => fmt.pct(v, Math.abs(hi - lo) < 0.02 ? 1 : 0));
    const zero = y(0);
    const slot = (f.right - f.left) / cfg.items.length;
    const width = Math.min(16, Math.max(1.5, slot - 2));
    const radius = Math.min(4, width / 2);
    cfg.items.forEach((item, i) => {
      const cx = f.left + slot * (i + 0.5);
      const top = y(item.value);
      const height = Math.abs(top - zero);
      const sign = item.value * cfg.better;
      const color = sign > 0 ? good : sign < 0 ? bad : flat;
      const x0 = cx - width / 2, x1 = cx + width / 2;
      const r = Math.min(radius, height);
      // rounded at the data end, square at the baseline
      const d = item.value >= 0
        ? `M${x0},${zero}V${top + r}Q${x0},${top} ${x0 + r},${top}H${x1 - r}Q${x1},${top} ${x1},${top + r}V${zero}Z`
        : `M${x0},${zero}V${top - r}Q${x0},${top} ${x0 + r},${top}H${x1 - r}Q${x1},${top} ${x1},${top - r}V${zero}Z`;
      const bar = height < 0.5
        ? svg("rect", { x: x0, y: zero - 1, width, height: 2, fill: flat }, f.root)
        : svg("path", { d, fill: color }, f.root);
      const hit = svg("rect", { x: f.left + slot * i, y: f.top, width: slot, height: f.bottom - f.top, fill: "transparent" }, f.root);
      hit.addEventListener("pointermove", (event) => { bar.setAttribute("opacity", "0.72"); tip.show(event, item.label, item.rows); });
      hit.addEventListener("pointerleave", () => { bar.removeAttribute("opacity"); tip.hide(); });
    });
    svg("line", { x1: f.left, x2: f.right, y1: zero, y2: zero, stroke: token("--axis"), "stroke-width": 1 }, f.root);
    if (cfg.caption) svg("text", { x: (f.left + f.right) / 2, y: f.bottom + 17, "text-anchor": "middle" }, f.root).textContent = cfg.caption;
  }

  /* Ranked horizontal bars: one hue, value at the end of each row. */
  function hbars(container, items) {
    container.replaceChildren();
    const list = html("div", "hbars", null, container);
    const max = Math.max(...items.map((item) => item.value), 1e-9);
    for (const item of items) {
      const row = html("div", "hbar", null, list);
      html("div", "name", item.label, row).title = item.label;
      const track = html("div", "track", null, row);
      html("div", "fill", null, track).style.width = (item.value / max) * 100 + "%";
      html("div", "val", item.text, row);
    }
  }

  return { line, diverging, hbars, fmt, tip, html };
})();
