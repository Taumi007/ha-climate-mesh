// Radiator assistant: the rated output (EN 442, 75/65/20 °C) from type and
// size, or converted from a data sheet value at other temperatures.
import { h, icon } from "./util.js";

// Panel radiators: W per metre at 75/65/20 °C by height 300/400/500/600/900 mm
// (typical catalogue values of steel panel radiators) and the exponent n.
const HEIGHTS = [300, 400, 500, 600, 900];
const PANELS = {
  10: { w: [280, 360, 440, 520, 730], n: 1.27 },
  11: { w: [460, 590, 710, 830, 1170], n: 1.3 },
  20: { w: [520, 670, 810, 940, 1310], n: 1.3 },
  21: { w: [620, 800, 970, 1130, 1580], n: 1.32 },
  22: { w: [770, 1000, 1210, 1410, 1970], n: 1.33 },
  33: { w: [1100, 1420, 1730, 2010, 2780], n: 1.34 },
};
const RATED_EXCESS = (75 - 65) / Math.log((75 - 20) / (65 - 20)); // 49.8 K

function perMetre(table, height) {
  let i = HEIGHTS.findIndex((x) => x >= height);
  if (i <= 0) i = 1; // below 300 mm: extend the first step
  if (i === -1 || height > HEIGHTS.at(-1)) i = HEIGHTS.length - 1;
  const [x0, x1, y0, y1] = [HEIGHTS[i - 1], HEIGHTS[i], table[i - 1], table[i]];
  return Math.max(0, y0 + ((y1 - y0) * (height - x0)) / (x1 - x0));
}

// {power, exponent} or null when a dimension is missing.
export function ratedFromShape(v) {
  const H = Number(v.height);
  if (!(H > 0)) return null;
  if (PANELS[v.type]) {
    const L = Number(v.length);
    if (!(L > 0)) return null;
    return { power: (perMetre(PANELS[v.type].w, H) * L) / 1000, exponent: PANELS[v.type].n };
  }
  if (v.type === "sections") {
    const n = Number(v.sections);
    const d = Number(v.depth);
    if (!(n > 0 && d > 0)) return null;
    // about 1 W per section and cm² of height × depth (cast iron and steel)
    return { power: (n * 1000 * H * d) / 1e6, exponent: 1.3 };
  }
  if (v.type === "towel") {
    const W = Number(v.width);
    if (!(W > 0)) return null;
    return { power: (850 * H * W) / 1e6, exponent: 1.25 };
  }
  return null;
}

export function ratedFromDataSheet(v) {
  const [p, tf, tr, ti, n] = [v.power, v.flow, v.ret, v.room, v.exponent].map(Number);
  if (!(p > 0) || !(tf > tr) || !(tr > ti)) return null;
  const excess = (tf - tr) / Math.log((tf - ti) / (tr - ti));
  return { power: p * (RATED_EXCESS / excess) ** n, exponent: n };
}

// Opens the assistant in the sheet; `apply({power, exponent})` takes the result.
export function openRadiatorAssistant(panel, current, apply) {
  const t = panel.t;
  const fmt = panel.fmt;
  const v = { mode: "shape", type: "22", height: 600, length: 1000, width: 600, depth: 160, sections: 10,
    power: current.nominal_power ?? "", flow: 55, ret: 45, room: 20, exponent: current.exponent ?? 1.3 };
  const body = h("div", { class: "section" });
  const result = () => (v.mode === "shape" ? ratedFromShape(v) : ratedFromDataSheet(v));
  const num = (key, label, unit, step = 1) => h("div", { class: "ra-row" },
    h("label", {}, label),
    h("input", { class: "text", type: "number", inputmode: "decimal", step, value: v[key],
      oninput: (e) => { v[key] = e.target.value; showResult(); } }),
    h("span", { class: "muted" }, unit));
  const out = h("div", { class: "ra-result" });
  const showResult = () => {
    const r = result();
    out.replaceChildren(
      h("div", {}, h("span", { class: "muted" }, t.ra_result), h("b", {}, r ? fmt(Math.round(r.power / 10) * 10, 0, " W") : "–"),
        r ? h("span", { class: "muted small" }, ` · n ${fmt(r.exponent, 2)}`) : null),
      h("button", { class: "chip act primary", disabled: !r, onclick: () => {
        apply({ power: Math.round(r.power / 10) * 10, exponent: Math.round(r.exponent * 100) / 100 });
        panel.select(null);
      } }, icon("check"), t.ra_apply));
  };
  const draw = () => {
    const rows = [
      h("div", { class: "hint" }, t.ra_hint),
      h("div", { class: "segment" }, ["shape", "data"].map((m) => h("button", { class: v.mode === m ? "active" : "", onclick: () => { v.mode = m; draw(); } }, t[`ra_mode_${m}`]))),
    ];
    if (v.mode === "shape") {
      rows.push(h("div", { class: "chips" }, Object.keys(t.ra_types).map((k) =>
        h("button", { class: `chip ${v.type === k ? "active" : ""}`, onclick: () => { v.type = k; draw(); } }, t.ra_types[k]))));
      if (PANELS[v.type]) rows.push(h("div", { class: "hint" }, t.ra_types_hint));
      rows.push(num("height", t.ra_height, "mm", 50));
      if (PANELS[v.type]) rows.push(num("length", t.ra_length, "mm", 100));
      if (v.type === "towel") rows.push(num("width", t.ra_width, "mm", 50));
      if (v.type === "sections") rows.push(num("sections", t.ra_sections, ""), num("depth", t.ra_depth, "mm", 10));
    } else {
      rows.push(num("power", t.ra_power_at, "W", 10), num("flow", t.ra_flow, "°C"), num("ret", t.ra_return, "°C"),
        num("room", t.ra_room, "°C"), num("exponent", t.ra_exponent, "", 0.01));
    }
    rows.push(out);
    body.replaceChildren(...rows);
    showResult();
  };
  draw();
  panel.openOverlay({
    static: true,
    header: () => [h("div", { class: "stitle" }, h("b", {}, t.ra_title)),
      h("button", { class: "icon-btn", title: t.close, onclick: () => panel.select(null) }, icon("close"))],
    body: () => [body],
  });
}
