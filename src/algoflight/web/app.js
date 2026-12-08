/* AlgoFlight dashboard. Reads the local read-only API; never writes anything.
   All text from experiment records is inserted with textContent. */
(() => {
  const { fmt, html } = AF;
  const main = document.getElementById("main");
  const PAGES = [
    ["overview", "Overview"], ["experiments", "Experiments"], ["compare", "Compare"],
    ["counterexamples", "Counterexamples"], ["performance", "Performance"],
  ];
  let state = null;
  let stamp = "";
  const view = { selected: null, query: "", a: null, b: null, cx: null };

  const el = (tag, cls, text, parent) => html(tag, cls, text, parent);
  const getJSON = (url) => fetch(url, { cache: "no-store" }).then((r) => (r.ok ? r.json() : Promise.reject(new Error(r.status))));
  const better = () => (state.objective === "maximize" ? 1 : -1);
  const scored = () => state.objective === "minimize" || state.objective === "maximize";
  const toneOf = (change) => (change == null || change === 0 ? "" : change * better() > 0 ? "good" : "bad");

  function pill(status, parent) { return el("span", "pill " + status, status, parent); }
  function card(parent, title) {
    const node = el("section", "card", null, parent);
    if (title) el("h2", null, title, node);
    return node;
  }
  function table(parent, heads) {
    const t = el("table", null, null, parent);
    const row = el("tr", null, null, el("thead", null, null, t));
    for (const head of heads) el("th", head.num ? "num" : null, head.name || head, row);
    return el("tbody", null, null, t);
  }
  function command(parent, text) {
    const box = el("div", "cmd", null, parent);
    el("span", null, text, box).title = text;
    const button = el("button", "ghost", "Copy", box);
    button.type = "button";
    button.addEventListener("click", () => {
      navigator.clipboard.writeText(text).then(() => { button.textContent = "Copied"; setTimeout(() => (button.textContent = "Copy"), 1200); });
    });
  }
  function header(title, subtitle) {
    el("h1", null, title, main);
    el("p", "sub", subtitle, main);
  }
  function empty(parent, before, code, after) {
    const p = el("p", "empty", before, parent);
    if (code) el("code", null, code, p);
    if (after) p.appendChild(document.createTextNode(after));
  }
  const metric = (e) => (e.score_mean != null ? fmt.num(e.score_mean) : e.cases != null ? `${e.cases - e.failed}/${e.cases}` : "–");

  /* ---------- overview ---------- */
  function overview() {
    const xs = state.experiments;
    header("Overview", `${state.project} · ${scored() ? state.objective + " score" : "pass every case"} · judge: ${state.judge}`);
    if (!xs.length) {
      empty(card(main), "No experiments recorded yet. Run ", "algoflight experiment evaluate", " in this project.");
      return;
    }
    const champion = xs.find((e) => e.champion);
    const accepted = xs.filter((e) => e.status === "accepted");
    const first = accepted[0];
    const kpis = el("div", "grid kpis", null, main);
    const kpi = (label, value, note, tone) => {
      const node = el("div", "card kpi", null, kpis);
      el("div", "label", label, node);
      el("div", "value " + (tone || ""), value, node);
      el("div", "note", note, node);
    };
    kpi("Champion", champion ? champion.id : "none", champion ? `${champion.target} · ${metric(champion)}${scored() ? " mean score" : " passed"}` : "no experiment has passed the gates");
    if (scored() && champion && first && first.id !== champion.id && first.score_mean) {
      const total = (champion.score_mean - first.score_mean) / Math.abs(first.score_mean);
      kpi("Since first champion", fmt.pct(total), `${fmt.num(first.score_mean)} → ${fmt.num(champion.score_mean)} over ${accepted.length - 1} promotion(s)`, toneOf(total));
    } else {
      kpi("Promotions", String(accepted.length), "experiments that passed every gate");
    }
    const rejected = xs.filter((e) => e.status === "rejected").length, pending = xs.filter((e) => e.status === "pending").length;
    kpi("Experiments", String(xs.length), `${accepted.length} accepted · ${rejected} rejected · ${pending} undecided`);
    if (champion) kpi("Champion validity", `${champion.cases - champion.failed}/${champion.cases}`, `slowest case ${fmt.secs(champion.wall_max)} of ${state.time_limit} s limit`);
    else kpi("Counterexamples", String(state.vault.length), "kept in the vault");

    const row = el("div", "grid two", null, main);
    const chartCard = card(row, scored() ? "Score trajectory" : "Cases passed per experiment");
    trajectory(el("div", null, null, chartCard));
    const side = card(row, "Next hypothesis");
    el("p", null, state.next || "None recorded.", side).style.margin = "0 0 12px";
    if (!state.next) command(side, 'algoflight experiment new "what you expect to improve, and why"');
    el("h2", null, "Agent context", side).style.marginTop = "14px";
    el("pre", "block", state.context.text, side);
    el("p", "faint", `~${state.context.tokens_estimate} tokens (${state.context.tokens_method}) · algoflight context`, side).style.margin = "6px 0 0";

    const recent = card(main, "Recent experiments");
    experimentRows(recent, xs.slice(-6).reverse(), false);
  }

  function trajectory(container) {
    const xs = state.experiments;
    // Score projects plot the mean score. Pass/fail projects plot the share of
    // cases passed, on a fixed 0..100% scale so a small wobble cannot look big.
    const useScore = scored() && xs.some((e) => e.score_mean != null);
    const value = (e) => (useScore ? e.score_mean : e.cases ? (100 * (e.cases - e.failed)) / e.cases : null);
    const show = (e) => (useScore ? fmt.num(e.score_mean) : `${e.cases - e.failed}/${e.cases}`);
    const shown = xs.filter((e) => value(e) != null);
    if (!shown.length) { empty(container, "Nothing to plot yet."); return; }
    const accent = css("--accent"), neutral = css("--neutral");
    let held = null;
    const champLine = shown.map((e) => { if (e.status === "accepted") held = value(e); return held; });
    const champion = shown.findIndex((e) => e.champion);
    AF.line(container, {
      label: useScore ? "Champion score by experiment" : "Share of cases passed by experiment",
      height: 300,
      labels: shown.map((e) => e.id.replace("exp-", "")),
      series: [{ name: "champion", values: champLine, color: accent, step: true }],
      markers: shown.map((e, i) => ({ i, value: value(e), color: e.status === "accepted" ? accent : neutral, hollow: e.status !== "accepted" })),
      legend: [
        { name: "champion", color: accent, kind: "line" },
        { name: "accepted", color: accent, kind: "dot" },
        { name: "rejected or undecided", color: neutral, kind: "ring" },
      ],
      yFormat: useScore ? fmt.axis : (v) => v.toFixed(0) + "%",
      yDomain: useScore ? null : [-6, 106],
      endLabel: champion >= 0 ? { i: champion, value: value(shown[champion]), text: `${shown[champion].id} · ${show(shown[champion])}` } : null,
      tooltip: (i) => ({
        title: `${shown[i].id} · ${shown[i].status}`,
        rows: [
          { name: useScore ? "mean score" : "cases passed", value: show(shown[i]), color: shown[i].status === "accepted" ? accent : neutral },
          ...(shown[i].change_vs_parent != null ? [{ name: "vs parent", value: fmt.pct(shown[i].change_vs_parent) }] : []),
          { name: "target", value: shown[i].target || "" },
        ],
      }),
      onSelect: (i) => { view.selected = shown[i].id; location.hash = "#/experiments"; },
    });
  }
  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

  /* ---------- experiments ---------- */
  function experimentRows(parent, rows, selectable) {
    const body = table(parent, ["Experiment", "Status", "Hypothesis", "Target", { name: scored() ? "Mean score" : "Passed", num: true }, { name: "vs parent", num: true }, { name: "Slowest", num: true }]);
    for (const e of rows) {
      const tr = el("tr", "rowlink", null, body);
      const id = el("td", "id", e.id, tr);
      if (e.champion) el("span", "champ", "champion", id);
      pill(e.status, el("td", null, null, tr));
      const hyp = el("td", "clip", e.hypothesis || "–", tr);
      hyp.title = e.hypothesis || "";
      el("td", "mono", e.target || "", tr);
      el("td", "num", metric(e), tr);
      el("td", "num " + toneOf(e.change_vs_parent), e.change_vs_parent != null ? fmt.pct(e.change_vs_parent) : "–", tr);
      el("td", "num", fmt.secs(e.wall_max), tr);
      if (selectable && view.selected === e.id) tr.setAttribute("aria-selected", "true");
      tr.addEventListener("click", () => { view.selected = e.id; if (selectable) render(); else location.hash = "#/experiments"; });
    }
  }

  function experiments() {
    header("Experiments", "Every measured candidate: its hypothesis, the evidence, and why it was promoted or rejected.");
    const filters = el("div", "filters", null, main);
    const search = el("input", null, null, filters);
    search.type = "search"; search.placeholder = "Filter by id, hypothesis, target or status"; search.value = view.query;
    search.setAttribute("aria-label", "Filter experiments");
    const listCard = card(main);
    const detail = el("div", null, null, main);
    const draw = () => {
      listCard.replaceChildren();
      const q = view.query.trim().toLowerCase();
      const rows = state.experiments.filter((e) => !q || [e.id, e.hypothesis, e.target, e.status, e.reason].join(" ").toLowerCase().includes(q)).reverse();
      if (!rows.length) empty(listCard, state.experiments.length ? "No experiment matches the filter." : "No experiments recorded yet.");
      else experimentRows(listCard, rows, true);
    };
    search.addEventListener("input", () => { view.query = search.value; draw(); });
    draw();
    if (!view.selected && state.experiments.length) view.selected = state.champion || state.experiments[state.experiments.length - 1].id;
    if (view.selected) experimentDetail(detail, view.selected);
  }

  function experimentDetail(parent, id) {
    getJSON("api/experiment/" + encodeURIComponent(id)).then((r) => {
      parent.replaceChildren();
      const row = el("div", "grid two", null, parent);
      row.style.marginTop = "12px";
      const left = card(row, `${r.id} · decision`);
      const verdict = el("div", "verdict", null, left);
      pill(r.status, verdict);
      el("span", null, (r.decision && r.decision.reason) || "no decision recorded", verdict);
      if (r.decision && r.decision.by) el("span", "faint", `by ${r.decision.by}`, verdict);
      if (r.gates) {
        el("h2", null, "Quality gates", left).style.marginTop = "16px";
        const list = el("ul", "checks", null, left);
        for (const check of r.gates.checks) {
          const li = el("li", null, null, list);
          const mark = { pass: ["✓", "good"], fail: ["✗", "bad"], hold: ["•", "holdc"], skip: ["–", "faint"] }[check.status];
          el("span", mark[1], mark[0], li).setAttribute("aria-label", check.status);
          el("span", "name", check.name, li);
          el("span", null, check.detail, li);
        }
      }
      el("h2", null, "Reproduce", left).style.marginTop = "16px";
      command(left, r.reproduce || `algoflight reproduce ${r.id}`);
      const diff = r.source && r.source.diff;
      if (diff && diff.text) {
        el("h2", null, `Source diff against ${diff.against}  (+${diff.added} −${diff.removed})`, left).style.marginTop = "16px";
        const pre = el("pre", "block diff", null, left);
        for (const lineText of diff.text.split("\n")) {
          const cls = lineText.startsWith("@@") ? "hunk" : lineText.startsWith("+") ? "add" : lineText.startsWith("-") ? "del" : null;
          el("span", cls, lineText + "\n", pre);
        }
      }
      const right = card(row, "Provenance");
      const kv = el("dl", "kv", null, right);
      const pair = (k, v) => { if (v == null || v === "") return; el("dt", null, k, kv); el("dd", "mono", String(v), kv); };
      const s = r.summary, git = r.git || {}, m = r.machine || {}, b = r.build || {};
      pair("hypothesis", r.hypothesis);
      pair("parent", r.parent);
      pair("created", r.created);
      pair("cases", `${s.cases - s.failed}/${s.cases} passed`);
      if (s.score_mean != null) pair("score", `${fmt.num(s.score_mean)} mean · ${fmt.num(s.score_min)} to ${fmt.num(s.score_max)}`);
      pair("wall time", `${fmt.secs(s.wall_median)} median${s.wall_p95 != null ? " · " + fmt.secs(s.wall_p95) + " p95" : ""} · ${fmt.secs(s.wall_max)} max`);
      pair("cpu time", `${fmt.secs(s.cpu_mean)} mean`);
      pair("peak memory", fmt.mem(s.rss_max_kb));
      pair("source", r.source ? r.source.hash.slice(0, 16) : null);
      pair("git", git.commit ? git.commit.slice(0, 10) + (git.dirty ? " (dirty)" : "") : "not a git repository");
      pair("compiler", b.compiler || b.cmd);
      pair("flags", (b.flags || []).join(" "));
      pair("machine", `${m.cpu} · ${m.cores} cores · ${m.os} ${m.arch}`);
      pair("evaluation", r.eval.fingerprint);
      pair("parallel", `${r.jobs} case(s) at a time`);
      pair("tokens", r.usage ? `${r.usage.input_tokens ?? "?"} in · ${r.usage.output_tokens ?? "?"} out (${r.usage.source})` : "not reported");
      if (r.holdout) pair("holdout", `${r.holdout.summary.cases - r.holdout.summary.failed}/${r.holdout.summary.cases} passed` + (r.holdout.summary.score_mean != null ? ` · ${fmt.num(r.holdout.summary.score_mean)} mean` : ""));
    }).catch(() => { parent.replaceChildren(); });
  }

  /* ---------- compare ---------- */
  function compare() {
    header("Compare", "Two experiments on identical cases, paired case by case.");
    const xs = state.experiments;
    if (xs.length < 2) { empty(card(main), "Comparison needs two recorded experiments."); return; }
    const ids = xs.map((e) => e.id);
    if (!ids.includes(view.b)) view.b = state.champion || ids[ids.length - 1];
    if (!ids.includes(view.a) || view.a === view.b) {
      const self = xs.find((e) => e.id === view.b);
      view.a = self && self.parent ? self.parent : ids.find((id) => id !== view.b);
    }
    const filters = el("div", "filters", null, main);
    const pick = (label, key) => {
      const wrap = el("label", "inline", label, filters);
      const select = el("select", null, null, wrap);
      for (const e of xs) { const o = el("option", null, `${e.id} · ${e.target}${e.champion ? " · champion" : ""}`, select); o.value = e.id; }
      select.value = view[key];
      select.addEventListener("change", () => { view[key] = select.value; render(); });
    };
    pick("Baseline", "a"); pick("Candidate", "b");
    const out = el("div", null, null, main);
    getJSON(`api/compare?a=${encodeURIComponent(view.a)}&b=${encodeURIComponent(view.b)}`).then((c) => {
      const top = card(out);
      const verdict = el("div", "verdict", null, top);
      el("span", "word " + ({ improved: "good", regressed: "bad" }[c.verdict] || "holdc"), c.verdict, verdict);
      el("span", null, c.summary, verdict);
      const kpis = el("div", "grid kpis", null, out);
      const kpi = (label, value, note, tone) => { const n = el("div", "card kpi", null, kpis); el("div", "label", label, n); el("div", "value " + (tone || ""), value, n); el("div", "note", note, n); };
      if (c.mean_change != null) {
        kpi("Mean score change", fmt.pct(c.mean_change), `${fmt.num(c.mean_a)} → ${fmt.num(c.mean_b)}`, toneOf(c.mean_change));
        kpi("95% interval", c.ci ? `${fmt.pct(c.ci[0], 1)} … ${fmt.pct(c.ci[1], 1)}` : "–", "paired bootstrap over cases");
        kpi("Significance", c.p_wilcoxon < 0.0001 ? "p < 0.0001" : "p = " + c.p_wilcoxon.toFixed(4), `Wilcoxon signed-rank${c.p_exact ? ", exact" : ""}`);
      } else {
        kpi("Fixed", String(c.fixed), "failing before, passing now", c.fixed ? "good" : "");
        kpi("Broken", String(c.broken), "passing before, failing now", c.broken ? "bad" : "");
        kpi("Runtime", c.time_ratio ? c.time_ratio.toFixed(2) + "×" : "–", "total, candidate / baseline");
      }
      kpi("Cases", `${c.wins} · ${c.losses} · ${c.ties}`, "better · worse · same");
      const pairs = c.pairs.filter((p) => p.change != null).sort((p, q) => (q.change - p.change) * better());
      if (pairs.length) {
        const chart = card(out, "Score change per case, best to worst");
        AF.diverging(el("div", null, null, chart), {
          label: "Relative score change per case",
          better: better(),
          caption: `${pairs.length} cases, sorted`,
          items: pairs.map((p) => ({ label: `case ${p.case}`, value: p.change, rows: [
            { name: c.a, value: fmt.num(p.a) }, { name: c.b, value: fmt.num(p.b) }, { name: "change", value: fmt.pct(p.change) },
          ] })),
        });
      }
      const tcard = card(out, "Per-case results");
      const body = table(tcard, ["Case", { name: c.a, num: true }, { name: c.b, num: true }, { name: "Change", num: true }, { name: `Time ${c.a}`, num: true }, { name: `Time ${c.b}`, num: true }, "Verdicts"]);
      const ordered = c.pairs.slice().sort((p, q) => ((q.change ?? 0) - (p.change ?? 0)) * better()).reverse();
      for (const p of ordered.slice(0, 200)) {
        const tr = el("tr", null, null, body);
        el("td", "id", p.case, tr);
        el("td", "num", fmt.num(p.a), tr); el("td", "num", fmt.num(p.b), tr);
        el("td", "num " + toneOf(p.change), p.change != null ? fmt.pct(p.change) : "–", tr);
        el("td", "num", fmt.secs(p.wall_a), tr); el("td", "num", fmt.secs(p.wall_b), tr);
        el("td", "mono " + (p.verdict_b !== "AC" ? "bad" : ""), p.verdict_a === p.verdict_b ? p.verdict_b : `${p.verdict_a} → ${p.verdict_b}`, tr);
      }
      el("p", "faint", "Worst cases first. Times come from a parallel evaluation run and are indicative; use `algoflight benchmark` for timing claims.", tcard).style.margin = "10px 0 0";
    }).catch(() => empty(card(out), "These two experiments could not be compared."));
  }

  /* ---------- counterexamples ---------- */
  function counterexamples() {
    header("Counterexamples", "Failing inputs kept as evidence. Promote one to make it a permanent regression test.");
    if (!state.vault.length) { empty(card(main), "The vault is empty. ", "algoflight stress", " files what it finds here."); return; }
    const listCard = card(main);
    const body = table(listCard, ["Id", "Status", "Target", "Failure", { name: "Input", num: true }, "Detail"]);
    if (!state.vault.some((e) => e.id === view.cx)) view.cx = state.vault[state.vault.length - 1].id;
    for (const e of state.vault.slice().reverse()) {
      const tr = el("tr", "rowlink", null, body);
      el("td", "id", e.id, tr);
      pill(e.status, el("td", null, null, tr));
      el("td", "mono", e.target, tr);
      el("td", null, `${e.verdict} · ${e.classification}`, tr);
      el("td", "num", `${e.input_bytes} B`, tr);
      el("td", "clip", e.detail || "", tr);
      if (view.cx === e.id) tr.setAttribute("aria-selected", "true");
      tr.addEventListener("click", () => { view.cx = e.id; render(); });
    }
    const detail = el("div", null, null, main);
    getJSON("api/vault/" + encodeURIComponent(view.cx)).then((e) => {
      const row = el("div", "grid two", null, detail);
      row.style.marginTop = "12px";
      const left = card(row, `${e.id} · ${e.verdict} on ${e.target}`);
      for (const [name, text] of [["Input", e.input], ["Expected", e.expected], ["Actual", e.actual]]) {
        if (text == null) continue;
        el("h2", null, name, left).style.marginTop = name === "Input" ? "0" : "14px";
        el("pre", "block", text.length ? text : "(empty)", left);
      }
      if (e.input == null) empty(left, `The input is ${e.input_bytes} bytes: too large to show. It is stored at ${e.input_path}.`);
      const right = card(row, "Record");
      const kv = el("dl", "kv", null, right);
      const pair = (k, v) => { if (v == null || v === "") return; el("dt", null, k, kv); el("dd", "mono", String(v), kv); };
      pair("found", e.created); pair("class", e.classification); pair("detail", e.detail);
      pair("reference", e.against); pair("seed", e.seed); pair("generator", e.generator_command);
      pair("source", (e.source_hash || "").slice(0, 16));
      if (e.shrunk) pair("shrunk", `${e.shrunk.from_bytes} → ${e.shrunk.to_bytes} bytes${e.shrunk.methods.length ? " via " + e.shrunk.methods.join(", ") : ""}`);
      pair("regression test", e.regression_test);
      el("h2", null, "Act on it", right).style.marginTop = "16px";
      command(right, `algoflight vault replay ${e.id}`);
      if (e.status !== "promoted") { el("div", null, null, right).style.height = "6px"; command(right, `algoflight vault promote ${e.id}`); }
    });
  }

  /* ---------- performance ---------- */
  function performance() {
    header("Performance", "Runtime and memory per experiment, and where the latest profile says the time goes.");
    const xs = state.experiments.filter((e) => e.wall_max != null);
    const row = el("div", "grid two", null, main);
    const left = card(row, "Wall time per experiment");
    if (!xs.length) empty(left, "No experiments recorded yet.");
    else {
      const accent = css("--accent"), neutral = css("--neutral");
      AF.line(el("div", null, null, left), {
        label: "Median and slowest case wall time by experiment",
        labels: xs.map((e) => e.id.replace("exp-", "")),
        series: [
          { name: "slowest case", values: xs.map((e) => e.wall_max), color: neutral, width: 1.5 },
          { name: "median case", values: xs.map((e) => e.wall_median), color: accent },
        ],
        legend: [{ name: "median case", color: accent, kind: "line" }, { name: "slowest case", color: neutral, kind: "line" }],
        yFormat: (v) => (v <= 0 ? "0" : fmt.secs(v)),
        tooltip: (i) => ({ title: `${xs[i].id} · ${xs[i].target}`, rows: [
          { name: "median case", value: fmt.secs(xs[i].wall_median), color: accent },
          { name: "slowest case", value: fmt.secs(xs[i].wall_max), color: neutral },
          { name: "peak memory", value: fmt.mem(xs[i].rss_max_kb) },
        ] }),
      });
      el("p", "faint", `Limit ${state.time_limit} s per case. Cases ran in parallel during evaluation, so treat these as indicative.`, left).style.margin = "8px 0 0";
    }
    const right = card(row, "Bottleneck");
    const p = state.profile;
    if (!p) empty(right, "No profile yet. Run ", "algoflight profile", " on a slow input.");
    else {
      el("p", "sub", `${p.target} · ${p.input} · ${fmt.num(p.samples)} samples (${p.tool})`, right).style.margin = "0 0 10px";
      const hot = p.self.filter((f, i) => i < 6 && (f.percent >= 0.5 || i === 0));
      AF.hbars(el("div", null, null, right), hot.map((f) => ({ label: f.function, value: f.percent, text: f.percent.toFixed(1) + "%" })));
      const link = el("a", "ghost", "Open flame graph", el("p", null, null, right));
      link.href = "profiles/" + p.flamegraph.split("/").pop(); link.target = "_blank"; link.rel = "noopener";
      el("p", "faint", "Share of samples in each function itself (not its callees).", right).style.margin = "6px 0 0";
    }
    if (xs.length) {
      const tcard = card(main, "Measurements");
      const body = table(tcard, ["Experiment", "Target", { name: "Median", num: true }, { name: "Slowest", num: true }, { name: "Peak memory", num: true }, { name: "Cases", num: true }]);
      for (const e of xs.slice().reverse()) {
        const tr = el("tr", null, null, body);
        el("td", "id", e.id, tr); el("td", "mono", e.target, tr);
        el("td", "num", fmt.secs(e.wall_median), tr); el("td", "num", fmt.secs(e.wall_max), tr);
        el("td", "num", fmt.mem(e.rss_max_kb), tr); el("td", "num", String(e.cases), tr);
      }
    }
  }

  /* ---------- shell ---------- */
  const RENDER = { overview, experiments, compare, counterexamples, performance };
  function page() { const name = location.hash.replace(/^#\//, ""); return RENDER[name] ? name : "overview"; }
  function render() {
    AF.tip.hide();
    const current = page();
    const nav = document.getElementById("nav");
    nav.replaceChildren();
    const counts = { experiments: state.experiments.length, counterexamples: state.vault.filter((e) => e.status === "open").length };
    for (const [name, title] of PAGES) {
      const link = el("a", null, null, nav);
      link.href = "#/" + name;
      el("span", null, title, link);
      if (counts[name]) el("span", "count", String(counts[name]), link);
      if (name === current) link.setAttribute("aria-current", "page");
    }
    document.getElementById("project-name").textContent = state.project;
    document.title = `${state.project} · AlgoFlight`;
    const integrity = document.getElementById("integrity");
    integrity.textContent = state.integrity.length ? `✗ ${state.integrity.length} record(s) modified` : state.experiments.length ? "✓ records match their hashes" : "";
    integrity.className = "foot-line " + (state.integrity.length ? "bad" : "");
    document.getElementById("policy").textContent = `AI assistance: ${state.ai_assistance}`;
    main.replaceChildren();
    if (state.integrity.length) el("div", "banner", `Integrity warning: ${state.integrity.map((p) => `${p.id} (${p.problem})`).join("; ")}.`, main);
    RENDER[current]();
  }
  function refresh(force) {
    return getJSON("api/state").then((next) => {
      if (!force && next.stamp === stamp) return;
      stamp = next.stamp; state = next; render();
    }).catch(() => {
      if (!state) { main.replaceChildren(); empty(main, "The AlgoFlight server is not reachable. Start it with ", "algoflight dashboard", "."); }
    });
  }
  const themeButton = document.getElementById("theme");
  const paintTheme = () => { themeButton.textContent = document.documentElement.dataset.theme === "light" ? "Dark theme" : "Light theme"; };
  themeButton.addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "light" ? "dark" : "light";
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("algoflight-theme", next); } catch (e) { /* private mode */ }
    paintTheme(); if (state) render();
  });
  paintTheme();
  addEventListener("hashchange", () => { if (state) { render(); main.focus(); } });
  let resizeTimer = null;
  addEventListener("resize", () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(() => state && render(), 150); });
  refresh(true);
  setInterval(() => { if (!document.hidden) refresh(false); }, 4000);
})();
