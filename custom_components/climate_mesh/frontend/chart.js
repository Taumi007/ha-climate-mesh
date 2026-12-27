// Line charts from Home Assistant's history (history/history_during_period)
// for the settings pages: flow and return, the meter, every split or
// radiator of a kind. Fetched once per key and period, kept for 5 minutes.
import { h } from "./util.js";

export const PALETTE = ["#4e79a7", "#f28e2b", "#59a14f", "#e15759", "#76b7b2", "#edc948", "#b07aa1", "#ff9da7", "#9c755f", "#86bcb6"];
const PERIODS = { "1d": 86400, "3d": 3 * 86400, "7d": 7 * 86400 };
const KEEP = 300 * 1000;

export class HistoryChart {
  constructor(view) {
    this.v = view; // the settings view: hass, t, root, compact, rerender()
    this.cache = new Map();
    this.period = {};
  }

  // series: [{ id, attr?, label, color? }]; opts: { title, unit, scale, key, digits }
  card(ic, title, series, opts = {}) {
    const ids = series.filter((s) => s.id);
    if (!ids.length) return null;
    const key = opts.key ?? title;
    return this.v.card(ic, title, [this.periods(key), this.chart(key, ids, opts)]);
  }

  periods(key) {
    const t = this.v.t;
    const cur = this.period[key] ?? "1d";
    return h("div", { class: "segment small lg-periods" }, Object.keys(PERIODS).map((p) =>
      h("button", { class: p === cur ? "active" : "", onclick: () => { this.period[key] = p; this.v.rerender(); } }, t.lg_periods[p])));
  }

  chart(key, series, opts) {
    const t = this.v.t;
    const secs = PERIODS[this.period[key] ?? "1d"];
    const ids = [...new Set(series.map((s) => s.id))];
    const hk = `${key}|${secs}|${ids.join(",")}`;
    const hit = this.cache.get(hk);
    if ((!hit || Date.now() - hit.at > KEEP) && !hit?.busy) {
      const end = new Date();
      const start = new Date(end.getTime() - secs * 1000);
      this.cache.set(hk, { ...(hit ?? {}), busy: true, at: hit?.at ?? 0 });
      const attrs = series.some((s) => s.attr);
      this.v.hass.callWS({ type: "history/history_during_period", start_time: start.toISOString(), end_time: end.toISOString(),
        entity_ids: ids, minimal_response: !attrs, no_attributes: !attrs, significant_changes_only: false })
        .then((res) => this.cache.set(hk, { at: Date.now(), start: start.getTime() / 1000, end: end.getTime() / 1000, res }))
        .catch(() => this.cache.set(hk, { at: Date.now(), res: {} }))
        .finally(() => this.v.rerender());
    }
    const hist = this.cache.get(hk);
    if (!hist?.res) return h("div", { class: "lg-chart empty" }, t.loading);
    const W = Math.max(Math.min((this.v.root?.clientWidth || innerWidth) - (this.v.compact ? 40 : 600), 1200), 280);
    const H = this.v.compact ? 160 : 190, L = 40, R = 8, T = 8, B = 22;
    const x0 = hist.start, x1 = hist.end;
    const scale = opts.scale ?? 1;
    const lines = [];
    let lo = Infinity, hi = -Infinity;
    series.forEach((ser, i) => {
      const pts = [];
      for (const s of hist.res[ser.id] ?? []) {
        const at = s.lu ?? s.lc ?? (s.last_updated ? Date.parse(s.last_updated) / 1000 : null);
        const raw = ser.attr ? (s.a ?? s.attributes)?.[ser.attr] : (s.s ?? s.state);
        const v = raw === "on" ? 1 : raw === "off" ? 0 : Number(raw) * scale;
        if (at === null || !Number.isFinite(v)) continue;
        pts.push([Math.max(at, x0), v]);
        lo = Math.min(lo, v); hi = Math.max(hi, v);
      }
      if (pts.length) lines.push({ pts, color: ser.color ?? PALETTE[i % PALETTE.length], label: ser.label });
    });
    if (!lines.length) return h("div", { class: "lg-chart" }, h("p", { class: "empty" }, t.lg_no_history));
    const span = hi - lo || 1;
    const stepY = niceStep(span / 4);
    lo = Math.floor(lo / stepY) * stepY;
    hi = Math.ceil(hi / stepY) * stepY;
    if (hi === lo) hi = lo + stepY;
    const X = (s) => L + ((s - x0) / (x1 - x0)) * (W - L - R);
    const Y = (v) => T + (1 - (v - lo) / (hi - lo)) * (H - T - B);
    const fmt = (v) => this.v.panel.fmt(v, stepY < 1 ? 1 : 0);
    let s = "";
    for (let v = lo; v <= hi + 1e-9; v += stepY) {
      s += `<line x1="${L}" x2="${W - R}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--divider-color)"/>`;
      s += `<text x="${L - 4}" y="${Y(v) + 3}" font-size="10" text-anchor="end" fill="var(--cm-sub)">${fmt(v)}</text>`;
    }
    const lang = this.v.hass.locale?.language;
    const ticks = secs <= 86400 ? 6 : Math.round(secs / 86400);
    for (let i = 0; i <= ticks; i++) {
      if (this.v.compact && ticks > 4 && i % 2) continue;
      const at = x0 + ((x1 - x0) * i) / ticks;
      const d = new Date(at * 1000);
      const lab = secs <= 86400 ? d.toLocaleTimeString(lang, { hour: "2-digit", minute: "2-digit" }) : d.toLocaleDateString(lang, { day: "numeric", month: "numeric" });
      s += `<text x="${X(at)}" y="${H - 6}" font-size="10" text-anchor="${i === 0 ? "start" : i === ticks ? "end" : "middle"}" fill="var(--cm-sub)">${lab}</text>`;
    }
    for (const l of lines) {
      const pts = [...l.pts, [x1, l.pts[l.pts.length - 1][1]]];
      s += `<path d="${pts.map(([at, v], i) => `${i ? "L" : "M"}${X(at).toFixed(1)},${Y(v).toFixed(1)}`).join(" ")}" fill="none" stroke="${l.color}" stroke-width="1.8" stroke-linejoin="round"/>`;
    }
    const el = h("div", { class: "lg-chart" });
    el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" width="100%" height="${H}" role="img">${s}</svg>`;
    const legend = h("div", { class: "lg-legend small" },
      lines.map((l) => h("span", {}, h("span", { class: "lg-key", style: { background: l.color } }), l.label)),
      opts.unit ? h("span", { class: "muted" }, opts.unit) : null);
    return h("div", {}, el, legend);
  }
}

function niceStep(raw) {
  const p = 10 ** Math.floor(Math.log10(raw || 1));
  const m = raw / p;
  return (m <= 1 ? 1 : m <= 2 ? 2 : m <= 5 ? 5 : 10) * p;
}
