// Data tab: what ClimateMesh calculated, learned and measured, apart from
// the settings. Same layout as the settings (categories on the left, a
// room list where needed, the page on the right; drill-down on phones), so
// it builds on SettingsView and reuses the cards of the heat-load editor.
import { DecisionLog, HEATING_AREAS } from "./log.js";
import { SettingsView } from "./settings.js";
import { h, icon, sortable } from "./util.js";

const DATA_CATS = [
  { key: "overview", icon: "table" },
  { key: "forecast", icon: "weather-snowy-heavy" },
  { key: "report", icon: "cash-multiple" },
  { key: "flow", icon: "chart-sankey" },
  { key: "log", icon: "text-box-search-outline" },
  { key: "hydraulics", icon: "pipe-valve", hydraulics: true },
  { key: "learning", icon: "school-outline" },
];
const KEYS = new Set(DATA_CATS.map((c) => c.key));
const REFRESH_MS = 60000; // live figures of the overview and the forecast

export class DataView extends SettingsView {
  constructor(panel) {
    super(panel);
    this.cat = "overview";
    this.dataMode = true;
    this.log = new DecisionLog(this);
  }

  get cats() {
    const hydraulics = Object.keys(this.panel.desc?.hub ?? {}).some((k) => k.startsWith("required_flow_temperature"));
    return DATA_CATS.filter((c) => !c.hydraulics || hydraulics);
  }

  get title() {
    return this.t.data_tab;
  }

  catLabel(key) {
    return this.t[`dt_cat_${key}`];
  }

  catSub(key) {
    return this.t[`dt_cat_${key}_sub`];
  }

  get roomCat() {
    return this.cat === "learning";
  }

  get planPage() {
    return false;
  }

  // Redrawn by state changes only where something live is shown, and the
  // measurement form is never interrupted while typing.
  get live() {
    if (this.root?.contains(this.root.getRootNode().activeElement)) return false;
    if (this.cat === "learning") return this.hl.liveChanged();
    if (this.cat === "hydraulics") {
      const hub = this.panel.desc?.hub ?? {};
      const keys = Object.keys(hub).filter((k) => k.startsWith("required_flow_temperature"));
      const want = `required_flow_temperature${this.hyCircuit && this.hyCircuit !== "main" ? `_${this.hyCircuit}` : ""}`;
      const st = this.hass.states[hub[keys.includes(want) ? want : keys[0]]];
      const key = st ? st.last_updated : null;
      const changed = this._hyKey !== undefined && key !== this._hyKey;
      this._hyKey = key;
      return changed;
    }
    return false;
  }

  startDraft() {
    this.dirty = false;
    this.error = null;
    this.armed = null;
    this.draft = null;
    this.hl.startDraft();
  }

  // Links to settings pages (a room's heat load, the radiators) leave the tab.
  go(cat, sel = null, level = null) {
    if (!KEYS.has(cat)) {
      if (this.leave()) this.panel.openSettings(cat, sel);
      return;
    }
    super.go(cat, sel, level);
  }

  // Only the learning pages edit something: the air change a measurement
  // found, saved into the room's heat load (automatically, heat-load.js).
  async save() {
    await this.hl.save();
  }

  fill() {
    this.root.classList.toggle("flat", !this.roomCat);
    this.root.classList.toggle("hl", !this.compact);
    this.root.append(this.categories());
    if (this.roomCat) this.root.append(this.roomTree());
    this.root.append(this.detail());
  }

  // Rooms by floor with the state of their learned model.
  roomTree() {
    const t = this.t;
    const areaFloor = new Map(this.areas.map((a) => [a.area_id, a.floor_id]));
    const groups = [...this.floors.map((f) => ({ id: f.floor_id, name: f.name })), { id: null, name: t.no_floor }];
    const out = [this.back(1)];
    for (const g of groups) {
      const rooms = this.cfg.rooms.filter((r) => (areaFloor.get(r.data.area) ?? null) === g.id).sort((a, b) => a.name.localeCompare(b.name));
      if (!rooms.length) continue;
      out.push(h("h4", {}, g.name));
      for (const r of rooms) {
        const l = this.hl.data ? this.hl.learned(r.id) : null;
        const running = this.hl.data && ["heat_up", "settle", "measure", "cool_down"].includes(this.hl.run(r.id)?.phase);
        out.push(h("button", { class: `st-node ${this.sel?.id === r.id ? "active" : ""}`, onclick: () => this.go("learning", { kind: "room", id: r.id }) },
          h("span", { class: "grow name" }, r.name),
          running ? icon("chart-bell-curve-cumulative") : null,
          h("span", { class: `pct ${l?.status === "learned" ? "" : "muted"}` }, l ? t.lr_status[l.status] : "")));
      }
    }
    return h("div", { class: "st-col st-tree" }, out);
  }

  detail() {
    const t = this.t;
    const body = h("div", { class: "st-inner" });
    body.append(this.back(this.roomCat ? 2 : 1));
    const hl = this.hl;
    let page;
    if (!hl.data) {
      if (!hl._loading) hl._loading = hl.load().finally(() => (hl._loading = null));
      page = [h("p", { class: "empty" }, this.error ?? t.loading)];
    } else {
      this.keepFresh();
      if (this.cat === "learning") page = this.roomPage();
      else if (this.cat === "hydraulics") page = [...hl.head(t.dt_cat_hydraulics, t.dt_cat_hydraulics_sub), this.hydraulicsCard(), this.log.short({ areas: HEATING_AREAS }, t.lg_heating)];
      else if (this.cat === "log") page = [...hl.head(t.dt_cat_log, t.dt_cat_log_sub), this.log.page()];
      else if (this.cat === "flow") page = [...hl.head(t.dt_cat_flow, t.dt_cat_flow_sub), this.flowCard()];
      else if (this.cat === "report") page = [...hl.head(t.dt_cat_report, t.dt_cat_report_sub), this.reportCard()];
      else if (this.cat === "forecast") page = [...hl.head(t.dt_cat_forecast, t.dt_cat_forecast_sub), hl.forecastCard()];
      else page = [...hl.head(t.dt_cat_overview, t.dt_cat_overview_sub), this.panel.balanceCard(true), hl.overview()];
    }
    body.append(...page.filter(Boolean));
    return h("div", { class: "st-col st-detail" }, body);
  }

  // Learned model, split efficiency, defrosts and the heat-loss measurement.
  roomPage() {
    const t = this.t;
    const hl = this.hl;
    const id = this.sel?.kind === "room" ? this.sel.id : null;
    if (!id) return [h("p", { class: "empty" }, t.dt_pick_room)];
    const cards = [hl.learnCard(id), hl.copCard(id), hl.defrostCard(id), hl.measureCard(id, hl.draft ?? {}), hl.tuneCard(id), hl.bivalenceCard(id), this.log.short({ room: id })];
    return [...hl.head(this.roomName(id), t.dt_cat_learning_sub), hl.saveState ? hl.saveNote() : null, ...cards];
  }

  // Heat and cost per room and source (core/ledger.py, sensor heating_cost).
  reportCard() {
    const t = this.t;
    const fmt = this.panel.fmt;
    const st = this.hass.states[this.panel.desc?.hub?.heating_cost];
    const periods = ["this_week", "last_week", "this_month", "last_month"];
    this.period ??= "this_month";
    const r = st?.attributes?.[this.period];
    const chips = h("div", { class: "segment" }, periods.map((p) =>
      h("button", { class: this.period === p ? "active" : "", onclick: () => { this.period = p; this.rerender(); } }, t.rp_periods[p])));
    const body = [chips];
    if (!r || !r.days) {
      body.push(h("p", { class: "empty" }, t.rp_empty));
      return this.card("cash-multiple", t.rp_title, body);
    }
    const eur = (v) => fmt(v, 2, " €");
    // Small amounts with a decimal, so 0.4 kWh does not read as nothing.
    const kwh = (v) => fmt(v, Math.abs(v) < 10 ? 1 : 0, " kWh");
    body.push(h("div", { class: "hy-verdict" },
      h("span", { class: "pill" }, `${fmt(r.days, 0)} ${t.rp_days}`),
      h("span", {}, t.rp_total(kwh(r.heat), eur(r.cost)))));
    body.push(h("div", { class: "hint" }, r.saved >= 0 ? t.rp_saved(eur(r.saved), eur(r.reference)) : t.rp_more(eur(-r.saved), eur(r.reference))));
    const srcs = Object.entries(r.sources ?? {}).filter(([, v]) => v.heat >= 0.5).sort((a, b) => b[1].heat - a[1].heat);
    const td = (v, cls = "n") => h("td", { class: cls }, v);
    body.push(h("h4", { class: "hy-sub" }, t.rp_by_source));
    body.push(h("div", { class: "hl-scroll" }, sortable(h("table", { class: "hl-ov" },
      h("thead", {}, h("tr", {}, h("th", {}, t.rp_source), h("th", { class: "n" }, t.rp_heat), h("th", { class: "n" }, t.rp_elec), h("th", { class: "n" }, t.rp_cost), h("th", { class: "n" }, t.rp_per_kwh))),
      h("tbody", {}, srcs.map(([k, v]) => h("tr", {},
        td(t.rp_sources[k] ?? k, ""), td(kwh(v.heat)), td(v.elec ? kwh(v.elec) : "–"),
        td(k === "fuel" ? "–" : eur(v.cost)), td(k === "fuel" || !v.heat ? "–" : fmt((v.cost / v.heat) * 100, 1, " ct")))))), "rp_src")));
    const rooms = Object.entries(r.rooms ?? {});
    body.push(h("h4", { class: "hy-sub" }, t.rp_by_room));
    body.push(h("div", { class: "hl-scroll" }, sortable(h("table", { class: "hl-ov" },
      h("thead", {}, h("tr", {}, h("th", {}, t.rl_room), h("th", { class: "n" }, t.rp_heat), h("th", { class: "n" }, t.rp_cost), h("th", {}, t.rp_mix))),
      h("tbody", {}, rooms.map(([name, v]) => h("tr", {},
        td(name, ""), td(kwh(v.heat)), td(eur(v.cost)),
        td(Object.entries(v.sources).filter(([, x]) => x >= 0.5).sort((a, b) => b[1] - a[1])
          .map(([k, x]) => `${t.rp_sources[k] ?? k} ${v.heat ? fmt((x / v.heat) * 100, 0) : 0} %`).join(", ") || "–", ""))))), "rp_room")));
    body.push(h("div", { class: "muted small" }, t.rp_note));
    return this.card("cash-multiple", t.rp_title, body);
  }

  // Sankey of the heat over the last hour (core/heat_flow.py): sources,
  // carriers, rooms, losses. Bands are as thick as the power they carry.
  flowCard() {
    const t = this.t;
    const fmt = this.panel.fmt;
    const f = this.hl.data?.flow;
    if (!f || !f.links?.length) return this.card("chart-sankey", t.hf_title, [h("p", { class: "empty" }, t.hf_empty)]);
    const kw = (w) => (Math.abs(w) >= 1000 ? fmt(w / 1000, 1, " kW") : fmt(w, 0, " W"));
    const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
    const name = (n) => n.label ?? t.hf_nodes[n.id] ?? t.hf_nodes[n.id.split(":")[1]] ?? n.id;
    const narrow = this.compact;
    // Phones scroll the chart sideways rather than squeeze the labels.
    const W = Math.max(Math.min((this.root?.clientWidth || innerWidth) - (narrow ? 32 : 360), 1100), 640);
    const cols = [0, 1, 2, 3].map((c) => f.nodes.filter((n) => n.col === c));
    const SRC_ORDER = ["src:district", "src:electric", "src:air", "src:heater", "src:fuel", "src:ventilation", "src:unmeasured"];
    const VIA_ORDER = ["via:radiator", "via:pipe", "via:unexplained", "via:split", "via:heater", "via:fuel", "via:ventilation"];
    const SINK_ORDER = ["sink:unexplained", "sink:storage", "sink:pipes_lost", "sink:outside"];
    const rank = (order) => (a, b) => (order.indexOf(a.id) + 1 || 99) - (order.indexOf(b.id) + 1 || 99);
    cols[0].sort(rank(SRC_ORDER));
    cols[1].sort(rank(VIA_ORDER));
    cols[2].sort((a, b) => (a.id === "room:other") - (b.id === "room:other") || b.value - a.value);
    cols[3].sort(rank(SINK_ORDER));
    const GAP = narrow ? 6 : 10;
    const NODE_W = narrow ? 8 : 12;
    const maxN = Math.max(...cols.map((c) => c.length));
    const H = Math.max(260, Math.min(narrow ? 520 : 640, 40 + maxN * (narrow ? 34 : 40)));
    const total = Math.max(...cols.map((c) => c.reduce((a, n) => a + n.value, 0)), 1);
    const scale = (H - 20 - GAP * (maxN - 1)) / total;
    const labelR = narrow ? 175 : 210; // the sinks are labelled to their right
    const xs = [0, 1, 2, 3].map((c) => (c * (W - labelR - NODE_W)) / 3);
    const pos = {};
    cols.forEach((list, c) => {
      const used = list.reduce((a, n) => a + n.value * scale, 0) + GAP * (list.length - 1);
      let y = 10 + (H - 20 - used) / 2;
      for (const n of list) {
        const hgt = Math.max(n.value * scale, 2);
        pos[n.id] = { x: xs[c], y, h: hgt, out: y, in: y, n };
        y += hgt + GAP;
      }
    });
    const COLORS = { district: "var(--cm-heat)", radiator: "var(--cm-heat)", pipe: "color-mix(in srgb, var(--cm-heat) 55%, var(--cm-bad))",
      electric: "var(--cm-warn)", air: "var(--cm-cool)", split: "var(--cm-cool)", heater: "var(--cm-warn)", fuel: "var(--cm-bad)", ventilation: "color-mix(in srgb, var(--cm-cool) 60%, var(--cm-ok))",
      unmeasured: "color-mix(in srgb, var(--cm-warn) 60%, var(--cm-ok))", loss: "var(--cm-sub)", storage: "var(--cm-ok)" };
    const links = [...f.links].sort((a, b) => (pos[a.source]?.y ?? 0) - (pos[b.source]?.y ?? 0) || (pos[a.target]?.y ?? 0) - (pos[b.target]?.y ?? 0));
    let svg = "";
    for (const l of links) {
      const s = pos[l.source], d = pos[l.target];
      if (!s || !d) continue;
      const w = Math.max(l.value * scale, 1);
      const x0 = s.x + NODE_W, x1 = d.x, y0 = s.out + w / 2, y1 = d.in + w / 2;
      s.out += w; d.in += w;
      const mx = (x0 + x1) / 2;
      svg += `<path d="M${x0},${y0} C${mx},${y0} ${mx},${y1} ${x1},${y1}" fill="none" stroke="${COLORS[l.kind] ?? "var(--cm-sub)"}" stroke-opacity=".42" stroke-width="${w}"><title>${esc(name(s.n))} → ${esc(name(d.n))}: ${kw(l.value)}</title></path>`;
    }
    for (const p of Object.values(pos)) {
      const kind = p.n.id.split(":")[1];
      const color = p.n.kind === "room" ? "var(--cm-accent)" : (COLORS[kind] ?? "var(--cm-sub)");
      svg += `<rect x="${p.x}" y="${p.y}" width="${NODE_W}" height="${p.h}" rx="2" fill="${color}"><title>${esc(name(p.n))}: ${kw(p.n.value)}</title></rect>`;
      const fs = narrow ? 11 : 12;
      {
        svg += `<text x="${p.x + NODE_W + 4}" y="${p.y + p.h / 2 + 4}" font-size="${fs}" fill="var(--cm-text)" paint-order="stroke" stroke="var(--cm-card)" stroke-width="3">${esc(name(p.n))} <tspan fill="var(--cm-sub)">${kw(p.n.value)}</tspan></text>`;
      }
    }
    const chart = h("div", { class: "hf-chart" });
    chart.innerHTML = `<svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}">${svg}</svg>`;
    const body = [h("div", { class: "hy-verdict" }, h("span", { class: "pill" }, kw(f.supply)),
      h("span", {}, t.hf_summary(kw(f.supply), kw(f.loss), f.averaged_min ?? 0))), chart];
    if (f.other_rooms?.length) body.push(h("div", { class: "muted small" }, t.hf_other(f.other_rooms.join(", "))));
    body.push(h("div", { class: "muted small" }, t.hf_note));
    return this.card("chart-sankey", t.hf_title, body);
  }

  // Overview and forecast follow the house once a minute.
  keepFresh() {
    clearInterval(this._timer);
    if (this.cat === "learning") return;
    this._timer = setInterval(() => {
      if (!this.root?.isConnected) clearInterval(this._timer);
      else if (!document.hidden && !this.dirty) this.hl.refreshData();
    }, REFRESH_MS);
  }
}
