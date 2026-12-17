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
// Pictures of the types. Panel radiators from above (wall at the top, room
// below): bars are panels, zigzags convector fins; the others from the front.
const LAYERS = { 10: ["P"], 11: ["F", "P"], 20: ["P", "P"], 21: ["P", "F", "P"], 22: ["P", "F", "F", "P"], 33: ["F", "P", "F", "P", "F", "P"] };
const INK = { panel: "var(--cm-heat)", fin: "var(--cm-sub)", wall: "var(--cm-sub)" };

function picture(type, roomLabel) {
  let out = "";
  if (LAYERS[type]) {
    const layers = LAYERS[type];
    const y0 = (60 - layers.length * 7) / 2 + 6;
    out += `<line x1="6" y1="8" x2="114" y2="8" stroke="${INK.wall}" stroke-width="2" opacity=".6"/>`;
    for (let i = 0; i < 12; i++) out += `<line x1="${8 + i * 9}" y1="3" x2="${13 + i * 9}" y2="8" stroke="${INK.wall}" opacity=".6"/>`;
    layers.forEach((l, i) => {
      const y = y0 + i * 7;
      if (l === "P") out += `<rect x="14" y="${y - 1.6}" width="92" height="3.2" rx="1.6" fill="${INK.panel}"/>`;
      else {
        let d = `M14 ${y}`;
        for (let x = 14; x < 106; x += 6) d += ` L${x + 3} ${y - 2.6} L${x + 6} ${y}`;
        out += `<path d="${d}" fill="none" stroke="${INK.fin}" stroke-width="1.2" stroke-linejoin="round"/>`;
      }
    });
    out += `<text x="60" y="65" text-anchor="middle" font-size="8" fill="${INK.fin}">${roomLabel} ↓</text>`;
  } else if (type === "sections") {
    for (let i = 0; i < 8; i++) {
      const x = 16 + i * 11;
      out += `<rect x="${x}" y="8" width="8" height="44" rx="3" fill="none" stroke="${INK.panel}" stroke-width="1.6"/>`;
    }
    out += `<line x1="14" y1="13" x2="106" y2="13" stroke="${INK.panel}" stroke-width="2"/><line x1="14" y1="47" x2="106" y2="47" stroke="${INK.panel}" stroke-width="2"/>`;
  } else {
    out += `<rect x="38" y="4" width="4" height="52" rx="2" fill="${INK.panel}"/><rect x="78" y="4" width="4" height="52" rx="2" fill="${INK.panel}"/>`;
    for (let y = 9; y < 54; y += 5.5) out += `<rect x="40" y="${y}" width="40" height="2.4" rx="1.2" fill="${INK.panel}"/>`;
  }
  const el = h("span", { class: "ra-pic" });
  el.innerHTML = `<svg viewBox="0 0 120 68" width="120" height="68">${out}</svg>`;
  return el;
}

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
  const v = { mode: "shape", type: current.type ?? "22", height: current.height ?? 600, length: current.length ?? 1000,
    width: current.type === "towel" ? (current.length ?? 600) : 600, depth: 160, sections: 10,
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
        const size = v.mode !== "shape" ? {}
          : { type: v.type, height: Number(v.height) || null,
            length: PANELS[v.type] ? Number(v.length) || null : v.type === "towel" ? Number(v.width) || null : null };
        apply({ power: Math.round(r.power / 10) * 10, exponent: Math.round(r.exponent * 100) / 100, ...size });
        panel.select(null);
      } }, icon("check"), t.ra_apply));
  };
  const draw = () => {
    const rows = [
      h("div", { class: "hint" }, t.ra_hint),
      h("div", { class: "segment" }, ["shape", "data"].map((m) => h("button", { class: v.mode === m ? "active" : "", onclick: () => { v.mode = m; draw(); } }, t[`ra_mode_${m}`]))),
    ];
    if (v.mode === "shape") {
      if (PANELS[v.type]) rows.push(h("div", { class: "hint" }, t.ra_types_hint));
      rows.push(h("div", { class: "ra-types" }, Object.keys(t.ra_types).map((k) =>
        h("button", { class: `ra-type ${v.type === k ? "active" : ""}`, onclick: () => { v.type = k; draw(); } },
          picture(k, t.ra_room), h("b", {}, t.ra_types[k]), h("span", {}, t.ra_notes[k])))));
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
