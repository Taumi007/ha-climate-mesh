// Decision log (core/decision_log.py): what ClimateMesh decided and why,
// filtered by room, area, mode, period and text, with the history curves
// of the room and the entries drawn on them as marks.
import { h, icon } from "./util.js";

const PERIODS = [["1d", 86400], ["3d", 3 * 86400], ["7d", 7 * 86400], ["14d", 14 * 86400]];
const MODES = ["active", "shadow", "user"];
// House-wide areas the heating pages show their part of the log for.
export const HEATING_AREAS = ["heating_curve", "comfort_shift", "split_assist", "base_setpoints", "summer", "sun_coast", "buffer_pv", "heating_controller"];
const AREA_ICON = {
  split: "air-conditioner", radiator: "radiator", heater: "radiator-disabled", air: "air-purifier", ventilation: "fan", air_balance: "scale-balance",
  shading: "blinds", floor_heating: "border-bottom-variant", ceiling_heating: "border-top-variant", heating_curve: "chart-bell-curve", comfort_shift: "thermometer-chevron-down",
  split_assist: "handshake-outline", base_setpoints: "thermostat", summer: "white-balance-sunny", sun_coast: "weather-sunny-alert",
  buffer_pv: "solar-power", measurement: "chart-bell-curve-cumulative", report: "file-chart-outline", heating_controller: "thermostat-box",
};
const MARK = { active: "var(--cm-heat)", shadow: "var(--cm-sub)", user: "var(--cm-warn)" };

export class DecisionLog {
  constructor(view) {
    this.v = view; // DataView (or another SettingsView): hass, t, panel, card(), rerender()
    this.f = { room: null, areas: [], modes: [], period: "1d", text: "" };
    this.data = null;
    this.hist = null;
    this.open = new Set();
  }

  get t() { return this.v.t; }
  get hass() { return this.v.hass; }

  // Filter set from outside (room sheet, a heating page).
  focus(filter) {
    Object.assign(this.f, { areas: [], modes: [], text: "" }, filter);
    this.data = null;
    this.hist = null;
  }

  key(f = this.f) {
    return JSON.stringify([f.room, f.areas, f.modes, f.period, f.text]);
  }

  load(f = this.f, store = "data") {
    const k = this.key(f);
    if (this[`_${store}Busy`] === k) return;
    this[`_${store}Busy`] = k;
    const secs = PERIODS.find(([p]) => p === f.period)?.[1] ?? 86400;
    this.hass.callWS({
      type: "climate_mesh/log", room: f.room, areas: f.areas.length ? f.areas : undefined,
      modes: f.modes.length ? f.modes : undefined, text: f.text || undefined,
      since: Date.now() / 1000 - secs, limit: 500,
    }).then((res) => { this[store] = { key: k, at: Date.now(), ...res }; })
      .catch((e) => { this[store] = { key: k, at: Date.now(), entries: [], facets: {}, error: e.message }; })
      .finally(() => { this[`_${store}Busy`] = null; this.v.rerender(); });
  }

  fresh(store = "data", f = this.f) {
    const d = this[store];
    return d && d.key === this.key(f) && Date.now() - d.at < 60000;
  }

  roomName(id) {
    return this.v.panel.desc?.rooms.find((r) => r.id === id)?.name ?? id;
  }

  areaName(a) {
    return this.t.lg_areas[a] ?? a;
  }

  // Settings as short text: "heat 21 °C", "off", "45 %".
  settings(v) {
    const t = this.t;
    const fmt = this.v.panel.fmt;
    if (v === null || v === undefined) return "–";
    if (typeof v === "number") return fmt(v, v % 1 ? 1 : 0);
    if (typeof v !== "object") return t.lg_states[v] ?? String(v);
    const parts = [];
    for (const [k, x] of Object.entries(v)) {
      if (k === "state") parts.unshift(t.lg_states[x] ?? x);
      else if (k === "temperature") parts.push(fmt(x, 1, " °C"));
      else if (k === "humidity" || k === "percentage") parts.push(fmt(x, 0, " %"));
      else parts.push(`${t.lg_fields[k] ?? k} ${typeof x === "number" ? fmt(x, 1) : t.lg_states[x] ?? x}`);
    }
    return parts.join(", ") || "–";
  }

  values(vals) {
    const t = this.t;
    const fmt = this.v.panel.fmt;
    const unit = { temperature: " °C", heat_setpoint: " °C", cool_setpoint: " °C", outdoor: " °C", flow: " °C", return: " °C",
      humidity: " %", valve: " %", radiator_power: " W", split_power: " W", heater_power: " W", heat_loss: " W", district_power: " kW" };
    return Object.entries(vals ?? {}).filter(([, x]) => x !== null && x !== undefined).map(([k, x]) =>
      h("span", { class: "lg-val" }, h("span", { class: "muted" }, t.lg_values[k] ?? k), " ",
        typeof x === "boolean" ? (x ? t.yes : t.no) : fmt(x, unit[k] === " W" || unit[k] === " %" ? 0 : 1, unit[k] ?? "")));
  }

  entry(e, showRoom) {
    const t = this.t;
    const open = this.open.has(e.id);
    const time = new Date(e.at * 1000);
    const name = e.device ? (this.hass.states[e.device]?.attributes?.friendly_name ?? e.device) : null;
    const change = e.action === "notify" ? t.lg_notify : `${this.settings(e.old)} → ${this.settings(e.new)}`;
    return h("div", { class: `lg-entry ${open ? "open" : ""}` },
      h("button", { class: "lg-head", onclick: () => { open ? this.open.delete(e.id) : this.open.add(e.id); this.v.rerender(); } },
        h("span", { class: "lg-time" }, time.toLocaleTimeString(this.hass.locale?.language, { hour: "2-digit", minute: "2-digit" })),
        icon(AREA_ICON[e.area] ?? "information-outline"),
        h("span", { class: "grow lg-main" },
          h("span", { class: "lg-title" }, [showRoom ? (e.room_name ?? t.lg_house) : null, this.areaName(e.area)].filter(Boolean).join(" · ")),
          h("span", { class: "lg-change" }, change)),
        h("span", { class: `pill lg-${e.mode}` }, t.lg_modes[e.mode] ?? e.mode)),
      h("div", { class: "lg-reason" }, e.reason || "–"),
      open ? h("div", { class: "lg-detail" },
        name ? h("div", { class: "small" }, h("span", { class: "muted" }, t.lg_device), " ", name) : null,
        e.status ? h("div", { class: "small" }, h("span", { class: "muted" }, t.lg_status), " ", e.status) : null,
        h("div", { class: "lg-vals small" }, this.values(e.values))) : null);
  }

  list(entries, showRoom) {
    const t = this.t;
    if (!entries.length) return [h("p", { class: "empty" }, t.lg_empty)];
    const out = [];
    let day = null;
    const lang = this.hass.locale?.language;
    for (const e of entries) {
      const d = new Date(e.at * 1000).toLocaleDateString(lang, { weekday: "short", day: "numeric", month: "short" });
      if (d !== day) { out.push(h("h4", { class: "lg-day" }, d)); day = d; }
      out.push(this.entry(e, showRoom));
    }
    return out;
  }

  // The full page under Data: filters, curves, the list.
  page() {
    const t = this.t;
    const f = this.f;
    if (!this.fresh()) this.load();
    const d = this.data;
    const set = (patch) => { Object.assign(f, patch); this.v.rerender(); };
    const toggle = (list, x) => (list.includes(x) ? list.filter((y) => y !== x) : [...list, x]);
    const rooms = [...(this.v.panel.desc?.rooms ?? [])].sort((a, b) => a.name.localeCompare(b.name));
    const areas = [...new Set([...(d?.facets?.areas ?? []), ...f.areas])];
    const filters = [
      h("div", { class: "lg-filters" },
        h("select", { class: "lg-room", onchange: (e) => set({ room: e.target.value || null }) },
          h("option", { value: "", selected: !f.room }, t.lg_all_rooms),
          h("option", { value: "house", selected: f.room === "house" }, t.lg_house),
          rooms.map((r) => h("option", { value: r.id, selected: f.room === r.id }, r.name))),
        h("div", { class: "segment" }, PERIODS.map(([p]) =>
          h("button", { class: f.period === p ? "active" : "", onclick: () => set({ period: p }) }, t.lg_periods[p]))),
        h("input", { class: "text lg-text", type: "search", placeholder: t.lg_search, value: f.text,
          onchange: (e) => set({ text: e.target.value.trim() }) })),
      h("div", { class: "chips" },
        MODES.map((m) => h("button", { class: `chip ${f.modes.includes(m) ? "active" : ""}`, onclick: () => set({ modes: toggle(f.modes, m) }) }, t.lg_modes[m])),
        h("span", { class: "lg-sep" }),
        areas.map((a) => h("button", { class: `chip ${f.areas.includes(a) ? "active" : ""}`, onclick: () => set({ areas: toggle(f.areas, a) }) },
          icon(AREA_ICON[a] ?? "information-outline"), this.areaName(a)))),
    ];
    const body = [...filters];
    if (!d || d.key !== this.key()) body.push(h("p", { class: "empty" }, t.loading));
    else {
      body.push(this.chart(d.entries));
      body.push(h("div", { class: "muted small" }, t.lg_count(d.entries.length)));
      body.push(...this.list(d.entries, f.room === null));
    }
    return this.v.card("text-box-search-outline", t.lg_title, body);
  }

  // A short card on another page: the last entries for a room or areas,
  // with a link to the full log.
  short(filter, title) {
    const t = this.t;
    const f = { room: null, areas: [], modes: [], period: "7d", text: "", ...filter };
    if (!this.fresh("recent", f)) this.load(f, "recent");
    const d = this.recent;
    const entries = d && d.key === this.key(f) ? d.entries.slice(0, 6) : null;
    return this.v.card("text-box-search-outline", title ?? t.lg_title, [
      entries ? this.list(entries, f.room === null) : h("p", { class: "empty" }, t.loading),
      h("button", { class: "chip lg-more", onclick: () => { this.focus({ ...f, period: "1d" }); this.v.go("log"); } },
        icon("arrow-right"), t.lg_all)]);
  }

  // History of the selected room (temperature, setpoint, heat supply) or of
  // the house (outdoor), with the entries as marks.
  chart(entries) {
    const t = this.t;
    const desc = this.v.panel.desc;
    const room = desc?.rooms.find((r) => r.id === this.f.room);
    const series = room
      ? [["temp", room.entities?.temperature, null, "var(--cm-heat)", t.lg_curve_temp],
         ["sp", room.entities?.thermostat, "temperature", "var(--primary-color)", t.lg_curve_setpoint]]
      : [["out", desc?.outdoor?.temperature, null, "var(--cm-cool)", t.lg_curve_outdoor]];
    const ids = series.map((s) => s[1]).filter(Boolean);
    if (!ids.length) return null;
    const secs = PERIODS.find(([p]) => p === this.f.period)?.[1] ?? 86400;
    const hk = JSON.stringify([ids, this.f.period]);
    if ((!this.hist || this.hist.key !== hk || Date.now() - this.hist.at > 300000) && this._histBusy !== hk) {
      this._histBusy = hk;
      const end = new Date();
      const start = new Date(end.getTime() - secs * 1000);
      this.hass.callWS({ type: "history/history_during_period", start_time: start.toISOString(), end_time: end.toISOString(),
        entity_ids: ids, minimal_response: false, no_attributes: false, significant_changes_only: false })
        .then((res) => { this.hist = { key: hk, at: Date.now(), start: start.getTime() / 1000, end: end.getTime() / 1000, res }; })
        .catch(() => { this.hist = { key: hk, at: Date.now(), res: {} }; })
        .finally(() => { this._histBusy = null; this.v.rerender(); });
    }
    const hist = this.hist?.key === hk ? this.hist : null;
    if (!hist?.res) return h("div", { class: "lg-chart empty" }, t.loading);
    const W = Math.max(Math.min((this.v.root?.clientWidth || innerWidth) - (this.v.compact ? 40 : 330), 1200), 280);
    const H = this.v.compact ? 170 : 200, L = 34, R = 8, T = 8, B = 22;
    const x0 = hist.start ?? Date.now() / 1000 - secs, x1 = hist.end ?? Date.now() / 1000;
    const lines = [];
    let lo = Infinity, hi = -Infinity;
    for (const [, id, attr, color, label] of series) {
      const raw = hist.res[id] ?? [];
      const pts = [];
      for (const s of raw) {
        const at = s.lu ?? s.lc ?? (s.last_updated ? Date.parse(s.last_updated) / 1000 : null);
        const v = Number(attr ? (s.a ?? s.attributes)?.[attr] : (s.s ?? s.state));
        if (at === null || !Number.isFinite(v)) continue;
        pts.push([Math.max(at, x0), v]);
        lo = Math.min(lo, v); hi = Math.max(hi, v);
      }
      if (pts.length) lines.push({ pts, color, label, step: !!attr });
    }
    if (!lines.length) return h("div", { class: "lg-chart" }, h("p", { class: "empty" }, t.lg_no_history));
    lo = Math.floor(lo - 0.5); hi = Math.ceil(hi + 0.5);
    const X = (s) => L + ((s - x0) / (x1 - x0)) * (W - L - R);
    const Y = (v) => T + (1 - (v - lo) / (hi - lo || 1)) * (H - T - B);
    let s = "";
    const stepY = Math.max(1, Math.ceil((hi - lo) / 5));
    for (let v = lo; v <= hi; v += stepY) {
      s += `<line x1="${L}" x2="${W - R}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--divider-color)"/>`;
      s += `<text x="${L - 4}" y="${Y(v) + 3}" font-size="10" text-anchor="end" fill="var(--cm-sub)">${v}</text>`;
    }
    const lang = this.hass.locale?.language;
    const ticks = secs <= 86400 ? 6 : Math.round(secs / 86400);
    for (let i = 0; i <= ticks; i++) {
      const at = x0 + ((x1 - x0) * i) / ticks;
      const d = new Date(at * 1000);
      const lab = secs <= 86400 ? d.toLocaleTimeString(lang, { hour: "2-digit", minute: "2-digit" }) : d.toLocaleDateString(lang, { day: "numeric", month: "numeric" });
      const anchor = i === 0 ? "start" : i === ticks ? "end" : "middle";
      if (this.v.compact && ticks > 4 && i % 2) continue;
      s += `<text x="${X(at)}" y="${H - 6}" font-size="10" text-anchor="${anchor}" fill="var(--cm-sub)">${lab}</text>`;
    }
    for (const e of entries) {
      if (e.at < x0) continue;
      const esc = String(e.reason ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
      s += `<line x1="${X(e.at)}" x2="${X(e.at)}" y1="${T}" y2="${H - B}" stroke="${MARK[e.mode] ?? "var(--cm-sub)"}" stroke-opacity=".55" stroke-width="1.5" stroke-dasharray="${e.mode === "shadow" ? "3 3" : ""}"><title>${this.areaName(e.area)}: ${esc}</title></line>`;
    }
    for (const l of lines) {
      const pts = [...l.pts, [x1, l.pts[l.pts.length - 1][1]]];
      const d = pts.map(([at, v], i) => (l.step && i ? `H${X(at)}V${Y(v)}` : `${i ? "L" : "M"}${X(at)},${Y(v)}`)).join(" ");
      s += `<path d="${d}" fill="none" stroke="${l.color}" stroke-width="2"/>`;
    }
    const el = h("div", { class: "lg-chart" });
    el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" width="100%" height="${H}">${s}</svg>`;
    const legend = h("div", { class: "lg-legend small" },
      lines.map((l) => h("span", {}, h("span", { class: "lg-key", style: { background: l.color } }), l.label)),
      h("span", {}, h("span", { class: "lg-key mark" }), t.lg_marks));
    return h("div", {}, el, legend);
  }
}
