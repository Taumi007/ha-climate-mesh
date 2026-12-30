// Floor plan of the heat-load data: rooms as rectangles on their floor
// (layout), windows and doors on their wall side, coloured by temperature
// or heat loss, with the heat flowing out through the walls and between
// rooms. Everything comes from ClimateMesh's heat-load data, so the
// drawing follows every change of the elements. Pure drawing, no state.
import { svg } from "./util.js";
import { symbol } from "./furniture.js";

const S = 100; // SVG units per metre
const AXIS = { N: [0, -1], S: [0, 1], W: [-1, 0], E: [1, 0] };
const OPPOSITE = { N: "S", S: "N", E: "W", W: "E" };
const INNER_WALL = 0.12; // m, drawn depth of a door in an inner wall
export const TEMP_SPAN = 3; // K from the design temperature to the full colour
export const LOSS_SPAN = 80; // W/m² for the full colour
export const PA_SPAN = 10; // Pa for the full colour (pressure mode)

export const SIDE_KEYS = ["N", "E", "S", "W"];
// Mould levels of a surface (core/mould.py) and their colours.
export const MOULD_LEVELS = ["ok", "watch", "risk", "condensation"];
export const MOULD_COLORS = { ok: "var(--cm-ok)", watch: "var(--cm-warn)", risk: "var(--cm-bad)", condensation: "#8e24aa" };
const MOULD_STRIP = 0.16; // m, depth of the coloured strip along a wall

export const box = (rects) => {
  const x = Math.min(...rects.map((r) => r[0]));
  const y = Math.min(...rects.map((r) => r[1]));
  return [x, y, Math.max(...rects.map((r) => r[0] + r[2])) - x, Math.max(...rects.map((r) => r[1] + r[3])) - y];
};
const rect = (q, attrs) => svg("rect", { x: q[0] * S, y: q[1] * S, width: q[2] * S, height: q[3] * S, ...attrs });
const text = (x, y, size, str, attrs = {}) => {
  const el = svg("text", { x: x * S, y: y * S, "font-size": size, ...attrs });
  el.textContent = str;
  return el;
};
const mix = (color, share) => `color-mix(in oklab, ${color} ${Math.round(Math.min(1, Math.abs(share)) * 100)}%, var(--hm-mid))`;

// Every room of the heat-load payload with what the drawings need;
// ``draft`` ({id, data, result}) replaces the stored data of one room.
export function planRooms(data, nameOf, draft = null) {
  const kinds = new Map(data.house.constructions.map((c) => [c.id, c.kind]));
  const glass = new Set(data.house.constructions.filter(glazed).map((c) => c.id));
  const rooms = { ...data.rooms };
  if (draft) rooms[draft.id] = draft.data;
  return Object.entries(rooms).map(([id, r]) => {
    const res = draft?.id === id ? draft.result : data.results[id];
    return {
      id,
      name: nameOf(id),
      layout: r.layout,
      area: r.area,
      height: r.height,
      elements: (r.elements ?? []).map((e) => ({ ...e, kind: kinds.get(e.construction), ...(glass.has(e.construction) ? { glass: true } : {}) })),
      temp: data.temperatures?.[id] ?? null,
      mould: data.mould?.[id] ?? null,
      // Pressure in Pa (core/airflow.py): measured if a sensor has it.
      pressure: (() => {
        const a = data.air?.rooms?.[id];
        if (!a) return null;
        return { pa: a.measured ?? a.pressure, measured: a.measured !== null && a.measured !== undefined, target: data.air.targets?.[id]?.target ?? null };
      })(),
      design: r.design_temp ?? data.design_inside?.[id] ?? null,
      // Losses at the actual temperatures; at design without an outdoor reading.
      result: res?.now ?? res?.design ?? null,
    };
  });
}

export function roomArea(layout) {
  return (layout?.rects ?? []).reduce((a, r) => a + r[2] * r[3], 0);
}

// Wall side of an element: its own, or that of the wall it sits in.
export function sideOf(el, elements) {
  if (el.side) return el.side;
  const wall = el.within ? elements.find((w) => w.id === el.within) : null;
  return wall?.side ?? null;
}

// Fill of a room: deviation from its design temperature, or loss per m².
export function fillFor(mode, { temp, design, loss, area, mould, pressure }) {
  if (mode === "pressure") {
    if (!pressure || pressure.pa === null || pressure.pa === undefined) return "var(--hm-mid)";
    return mix(pressure.pa < 0 ? "var(--hm-cold)" : "var(--hm-hot)", pressure.pa / PA_SPAN);
  }
  if (mode === "mould") return mould ? mix(MOULD_COLORS[mould.level], 0.35) : "var(--hm-mid)";
  if (mode === "temp" && temp !== null && temp !== undefined && design) {
    const dev = (temp - design) / TEMP_SPAN;
    return mix(dev < 0 ? "var(--hm-cold)" : "var(--hm-hot)", dev);
  }
  if (mode === "loss" && loss !== null && loss !== undefined && area) {
    return mix("var(--hm-hot)", Math.max(0, loss / area) / LOSS_SPAN);
  }
  return "var(--hm-mid)";
}

// "−4.2 Pa" (measured) or "≈ −4.2 Pa" (model), with the target if any.
function paLabel(p) {
  if (!p || p.pa === null || p.pa === undefined) return "";
  const v = `${p.pa > 0 ? "+" : p.pa < 0 ? "−" : ""}${Math.abs(p.pa).toFixed(1).replace(".", ",")} Pa`;
  const tg = p.target !== null && p.target !== undefined ? ` → ${p.target > 0 ? "+" : "−"}${String(Math.abs(p.target)).replace(".", ",")}` : "";
  return `${p.measured ? "" : "≈ "}${v}${tg}`;
}

// The edge of a (possibly L-shaped) room at ``pos`` along ``side``: the
// outermost rectangle edge that covers that position.
function edgeAt(rects, side, pos) {
  const hor = side === "N" || side === "S";
  const hit = rects.filter((q) => (hor ? pos >= q[0] - 0.01 && pos <= q[0] + q[2] + 0.01 : pos >= q[1] - 0.01 && pos <= q[1] + q[3] + 0.01));
  const use = hit.length ? hit : rects;
  if (side === "N") return Math.min(...use.map((q) => q[1]));
  if (side === "S") return Math.max(...use.map((q) => q[1] + q[3]));
  if (side === "W") return Math.min(...use.map((q) => q[0]));
  return Math.max(...use.map((q) => q[0] + q[2]));
}

// A door that is mostly glass (balcony, patio): drawn and counted like a
// window. Set on the construction; without it the name tells (core/solar.py).
const GLAZED_NAME = /balkon|terrass|glas|hebe|schiebe|patio|balcony|glass|sliding|french/i;
export function glazed(c) {
  if (c?.kind !== "door") return false;
  if (typeof c.glazed === "boolean") return c.glazed;
  return GLAZED_NAME.test(c.name ?? "");
}

// Windows and doors with their place on the plan, ``count`` spread out.
export function openings(room, wallDepth) {
  const rects = room.layout?.rects;
  if (!rects?.length) return [];
  const els = room.elements ?? [];
  const b = box(rects);
  const out = [];
  const bySide = {};
  for (const el of els) {
    const kind = el.kind;
    if (kind !== "window" && kind !== "door") continue;
    const side = sideOf(el, els);
    if (!side || !el.width) continue;
    (bySide[side] ??= []).push(el);
  }
  for (const [side, list] of Object.entries(bySide)) {
    const hor = side === "N" || side === "S";
    const len = hor ? b[2] : b[3];
    const start = hor ? b[0] : b[1];
    // Without a position the openings share the wall evenly.
    const free = list.flatMap((el) => (el.at === undefined ? Array(el.count ?? 1).fill(el) : []));
    let k = 0;
    for (const el of list) {
      const n = el.count ?? 1;
      for (let i = 0; i < n; i++) {
        const at = el.at !== undefined ? el.at + (i - (n - 1) / 2) * (el.width + 0.3) : (len * ++k) / (free.length + 1);
        const pos = start + at;
        const edge = edgeAt(rects, side, pos);
        const outside = ["outside", "ground", "unheated"].includes(el.adjacent);
        const depth = outside ? wallDepth : INNER_WALL;
        const a = pos - el.width / 2;
        // Through the wall: outward from the room's edge.
        const p = side === "N" ? edge - depth : side === "W" ? edge - depth : edge;
        out.push({ el, side, b: hor ? [a, p, el.width, depth] : [p, a, depth, el.width] });
      }
    }
  }
  return out;
}

// Heat through each side to the outside (W, positive = out of the room).
function outwardBySide(room, losses) {
  const els = room.elements ?? [];
  const sides = {};
  const vertical = { up: 0, down: 0 };
  for (const el of els) {
    const loss = losses.get(el.id);
    if (loss === undefined || el.adjacent === "room") continue;
    if (el.kind === "ceiling" || el.kind === "roof") vertical.up += loss;
    else if (el.kind === "floor") vertical.down += loss;
    else {
      const side = sideOf(el, els);
      if (side) sides[side] = (sides[side] ?? 0) + loss;
    }
  }
  return { sides, vertical };
}

// Longest shared boundary of two rooms on one floor (walls between them
// leave a gap up to ``gap`` m): [x, y] of its middle and the side of ``a``.
function sharedEdge(ra, rb, gap = 0.5) {
  let best = null;
  for (const p of ra) {
    for (const q of rb) {
      const cand = [];
      const ox = Math.min(p[0] + p[2], q[0] + q[2]) - Math.max(p[0], q[0]);
      const oy = Math.min(p[1] + p[3], q[1] + q[3]) - Math.max(p[1], q[1]);
      if (ox > 0.2) {
        const g1 = q[1] - (p[1] + p[3]);
        if (g1 >= -0.01 && g1 <= gap) cand.push({ len: ox, side: "S", at: [Math.max(p[0], q[0]) + ox / 2, p[1] + p[3] + g1 / 2] });
        const g2 = p[1] - (q[1] + q[3]);
        if (g2 >= -0.01 && g2 <= gap) cand.push({ len: ox, side: "N", at: [Math.max(p[0], q[0]) + ox / 2, p[1] - g2 / 2] });
      }
      if (oy > 0.2) {
        const g3 = q[0] - (p[0] + p[2]);
        if (g3 >= -0.01 && g3 <= gap) cand.push({ len: oy, side: "E", at: [p[0] + p[2] + g3 / 2, Math.max(p[1], q[1]) + oy / 2] });
        const g4 = p[0] - (q[0] + q[2]);
        if (g4 >= -0.01 && g4 <= gap) cand.push({ len: oy, side: "W", at: [p[0] - g4 / 2, Math.max(p[1], q[1]) + oy / 2] });
      }
      for (const c of cand) if (!best || c.len > best.len) best = c;
    }
  }
  return best;
}

export function arrow(x, y, side, watts, fmtW, extra = 0) {
  // Points along ``side`` (the direction the heat flows), centred on x/y.
  const [dx, dy] = AXIS[side];
  const len = 0.55 + extra;
  const w = Math.max(3, Math.min(14, Math.sqrt(Math.abs(watts)) * 0.9));
  const x0 = (x - (dx * len) / 2) * S;
  const y0 = (y - (dy * len) / 2) * S;
  const x1 = (x + (dx * len) / 2) * S;
  const y1 = (y + (dy * len) / 2) * S;
  const head = 14 + w;
  const g = svg("g", { class: "pl-flow" },
    svg("line", { x1: x0, y1: y0, x2: x1 - dx * head * 0.6, y2: y1 - dy * head * 0.6, "stroke-width": w }),
    svg("path", { d: `M${x1} ${y1}L${x1 - dx * head - dy * head * 0.6} ${y1 - dy * head - dx * head * 0.6}L${x1 - dx * head + dy * head * 0.6} ${y1 - dy * head + dx * head * 0.6}Z` }));
  const hor = side === "E" || side === "W";
  const label = svg("text", { x: x * S + (hor ? 0 : 34), y: y * S + (hor ? -18 : 7), "font-size": 20, class: "pl-flow-t", "text-anchor": hor ? "middle" : "start" });
  label.textContent = fmtW(Math.abs(watts));
  g.append(label);
  return g;
}

// Heat moving on one floor, from the warmer side to the colder one:
// out through the walls (kind "out", at the wall's middle), between two
// rooms of the floor (kind "room", at their shared wall) and up or down
// (kind "up"/"down", at the room's middle: ceiling, roof, floor and rooms
// on other floors). ``x``/``y`` in metres, ``dir`` the way the heat goes.
export function heatFlows(floor, rooms, focus = null) {
  const wall = floor.wall ?? 0.3;
  const on = rooms.filter((r) => r.layout?.floor === floor.id && r.layout.rects?.length);
  const byId = new Map(rooms.map((r) => [r.id, r]));
  const out = [];
  const lossOf = (r) => new Map((r.result?.elements ?? []).map((e) => [e.id, e.loss]));
  // What ``b`` says it loses to ``a`` (the same wall seen from the other side).
  const backOf = (a, b) => (b.result?.elements ?? []).filter((e) => b.elements.find((x) => x.id === e.id)?.room === a.id);
  const done = new Set();
  for (const r of on) {
    if (!r.result || (focus && r.id !== focus)) continue;
    const losses = lossOf(r);
    const { sides, vertical } = outwardBySide(r, losses);
    const b = box(r.layout.rects);
    const room = (q) => Math.min(q[2], q[3] * 2.5);
    const big = r.layout.rects.reduce((a, q) => (room(q) > room(a) ? q : a));
    const cx = big[0] + big[2] / 2;
    const cy = big[1] + big[3] / 2;
    for (const [side, w] of Object.entries(sides)) {
      if (Math.abs(w) < 5) continue;
      const hor = side === "N" || side === "S";
      const pos = hor ? b[0] + b[2] / 2 : b[1] + b[3] / 2;
      const edge = edgeAt(r.layout.rects, side, pos);
      const off = wall / 2;
      out.push({ kind: "out", room: r.id, side, dir: w >= 0 ? side : OPPOSITE[side], watts: w, len: wall,
        x: hor ? pos + 0.35 : edge + AXIS[side][0] * off, y: hor ? edge + AXIS[side][1] * off : pos + 0.35 });
    }
    for (const [dir, w] of [["up", vertical.up], ["down", vertical.down]]) {
      if (Math.abs(w) >= 5) {
        const d = w >= 0 ? dir : dir === "up" ? "down" : "up";
        // ``at``: the room's ceiling ("up") or floor ("down") the heat passes.
        out.push({ kind: d, room: r.id, dir: d, at: dir, watts: w, x: cx, y: cy, outside: true });
      }
    }
    // Rooms: once per pair, net of what both sides list.
    const to = new Map();
    for (const e of r.result.elements ?? []) {
      const el = r.elements.find((x) => x.id === e.id);
      if (el?.adjacent === "room" && el.room) {
        const t = to.get(el.room) ?? { w: 0, vert: null };
        t.w += e.loss;
        if (el.kind === "ceiling" || el.kind === "roof") t.vert = "up";
        else if (el.kind === "floor") t.vert = "down";
        to.set(el.room, t);
      }
    }
    for (const [bid, { w, vert }] of to) {
      const key = [r.id, bid].sort().join("|");
      if (done.has(key)) continue;
      const other = byId.get(bid);
      if (!other) continue;
      done.add(key);
      const back = backOf(r, other);
      const net = back.length ? (w - back.reduce((s, e) => s + e.loss, 0)) / 2 : w;
      if (Math.abs(net) < 5) continue;
      if (other.layout?.floor === floor.id) {
        const edge = sharedEdge(r.layout.rects, other.layout.rects);
        if (!edge) continue;
        out.push({ kind: "room", room: r.id, to: bid, dir: net >= 0 ? edge.side : OPPOSITE[edge.side], watts: net, x: edge.at[0], y: edge.at[1], len: 0.15 });
      } else if (vert && other.layout?.rects?.length) {
        // Once per pair across floors: from the lower room (its ceiling),
        // unless only the upper room lists the slab.
        if (vert === "down" && back.length) continue;
        const dir = net >= 0 ? vert : vert === "up" ? "down" : "up";
        out.push({ kind: dir, room: r.id, to: bid, dir, at: vert, watts: net, x: cx, y: cy });
      }
    }
  }
  return out;
}

// Windows and doors of a space (no room, no losses) like a room's.
export function spaceOpenings(sp, wall) {
  if (!sp.openings?.length) return [];
  const elements = sp.openings.map((o) => ({ ...o, adjacent: o.kind === "window" ? "outside" : "room" }));
  return openings({ layout: { rects: sp.rects }, elements }, wall);
}

// Mould view: a strip along every cold wall, coloured by the worst surface
// on that side (the flat wall or its edge under the roof), and a dot in
// every cold corner. Titles say temperature and humidity at the surface.
function mouldMarks(r, fmtT) {
  const rects = r.layout.rects;
  const b = box(rects);
  const order = Object.fromEntries(MOULD_LEVELS.map((l, i) => [l, i]));
  const bySide = {};
  const out = [];
  for (const s of r.mould?.surfaces ?? []) {
    if (s.kind === "corner" || !s.side || s.kind === "window" || s.kind === "door") continue;
    const cur = bySide[s.side];
    if (!cur || order[s.level] > order[cur.level] || (s.level === cur.level && s.humidity > cur.humidity)) bySide[s.side] = s;
  }
  const label = (s) => `${fmtT(s.temperature)} · ${s.humidity} %`;
  for (const [side, s] of Object.entries(bySide)) {
    const d = MOULD_STRIP;
    const q = side === "N" ? [b[0], b[1], b[2], d] : side === "S" ? [b[0], b[1] + b[3] - d, b[2], d]
      : side === "W" ? [b[0], b[1], d, b[3]] : [b[0] + b[2] - d, b[1], d, b[3]];
    const el = rect(q, { class: "pl-mould", style: `fill:${MOULD_COLORS[s.level]}` });
    const title = svg("title");
    title.textContent = `${s.name || side} · ${label(s)}`;
    el.append(title);
    out.push(el);
  }
  for (const s of r.mould?.surfaces ?? []) {
    if (s.kind !== "corner") continue;
    const x = s.side.includes("W") ? b[0] : b[0] + b[2];
    const y = s.side.includes("N") ? b[1] : b[1] + b[3];
    const dot = svg("circle", { cx: x * S, cy: y * S, r: 13, class: "pl-mould-c", style: `fill:${MOULD_COLORS[s.level]}` });
    const title = svg("title");
    title.textContent = `${s.side} · ${label(s)}`;
    dot.append(title);
    out.push(dot);
  }
  return out;
}

/**
 * Draws one floor.
 * opts: { floor, rooms: [{id, name, layout, elements (with kind), area,
 *   temp, design, result (elements with loss, total)}], mode, flow,
 *   highlight, focus (room id: crop to it), onRoom(id), fmtW, fmtT, t }
 */
export function drawFloor(opts) {
  const { floor, rooms, mode, flow, highlight, focus, onRoom, fmtW, fmtT } = opts;
  const on = rooms.filter((r) => r.layout?.floor === floor.id && r.layout.rects?.length);
  const spaces = floor.spaces ?? [];
  const all = [...on.flatMap((r) => r.layout.rects), ...spaces.flatMap((sp) => sp.rects)];
  if (!all.length) return null;
  const wall = floor.wall ?? 0.3;
  const focusRoom = focus ? on.find((r) => r.id === focus) : null;
  const frame = box(focusRoom ? focusRoom.layout.rects : all);
  const pad = focusRoom ? 1.4 : wall + 0.9;
  const vb = [frame[0] - pad, frame[1] - pad, frame[2] + 2 * pad, frame[3] + 2 * pad];
  const root = svg("svg", { class: "pl-svg", viewBox: vb.map((v) => v * S).join(" "), role: "img" });
  if (focusRoom) root.append(svg("clipPath", { id: "pl-clip" }, rect(vb, {})));
  const layer = svg("g", focusRoom ? { "clip-path": "url(#pl-clip)" } : {});
  root.append(layer);
  // Outer walls: every room and space grown by the wall thickness.
  for (const q of all) layer.append(rect([q[0] - wall, q[1] - wall, q[2] + 2 * wall, q[3] + 2 * wall], { class: "pl-wall" }));
  for (const sp of spaces) {
    for (const q of sp.rects) layer.append(rect(q, { class: "pl-space" }));
    const big = sp.rects.reduce((a, q) => (q[2] * q[3] > a[2] * a[3] ? q : a));
    if (sp.name) layer.append(text(big[0] + big[2] / 2, big[1] + big[3] / 2 + 0.07, Math.min(20, (big[2] * S) / (sp.name.length * 0.6)), sp.name, { class: "pl-space-t" }));
    for (const o of spaceOpenings(sp, wall)) layer.append(rect(o.b, { class: `pl-op ${o.el.glass ? "window" : o.el.kind}` }));
  }
  const labels = [];
  for (const r of on) {
    const losses = new Map((r.result?.elements ?? []).map((e) => [e.id, e.loss]));
    const dim = focusRoom && r.id !== focus;
    const fill = dim ? "var(--hm-mid)" : fillFor(mode, { temp: r.temp, design: r.design, loss: r.result?.total, area: r.area, mould: r.mould, pressure: r.pressure });
    const cls = `pl-room ${r.id === highlight ? "on" : ""} ${dim ? "dim" : ""}`;
    const g = svg("g", { class: cls, tabindex: onRoom ? 0 : undefined, role: onRoom ? "button" : undefined });
    const title = svg("title");
    const lossM2 = r.result?.total !== undefined && r.area ? r.result.total / r.area : null;
    title.textContent = [r.name, r.temp !== null && r.temp !== undefined ? fmtT(r.temp) : null, r.result ? fmtW(r.result.total) : null,
      lossM2 !== null ? `${Math.round(lossM2)} W/m²` : null].filter(Boolean).join(" · ");
    g.append(title);
    for (const q of r.layout.rects) g.append(rect(q, { style: `fill:${fill};stroke:${fill}` }));
    if (onRoom) {
      g.addEventListener("click", () => onRoom(r.id));
      g.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); onRoom(r.id); } });
    }
    layer.append(g);
    if (mode === "mould" && !dim) for (const m of mouldMarks(r, fmtT)) layer.append(m);
    for (const o of openings(r, wall)) layer.append(rect(o.b, { class: `pl-op ${o.el.glass ? "window" : o.el.kind}` }));
    if (dim) continue;
    // Label in the rectangle with the most room for a line of text.
    const room = (q) => Math.min(q[2], q[3] * 2.5);
    const big = r.layout.rects.reduce((a, q) => (room(q) > room(a) ? q : a));
    const cx = big[0] + big[2] / 2;
    const cy = big[1] + big[3] / 2;
    const size = Math.min(24, (big[2] * S) / (r.name.length * 0.58));
    labels.push(text(cx, cy - 0.06, size, r.name, { class: "pl-t b" }));
    const value = mode === "loss" ? (lossM2 !== null ? `${Math.round(lossM2)} W/m²` : "")
      : mode === "mould" ? (r.mould ? `${r.mould.worst.humidity} %` : "")
      : mode === "pressure" ? paLabel(r.pressure)
      : r.temp !== null && r.temp !== undefined ? fmtT(r.temp) : "";
    if (value) labels.push(text(cx, cy + 0.2, Math.min(20, size), value, { class: "pl-t" }));
    if (flow && r.result) {
      const { vertical } = outwardBySide(r, losses);
      const vert = [vertical.up ? `↑ ${fmtW(vertical.up)}` : "", vertical.down ? `↓ ${fmtW(vertical.down)}` : ""].filter(Boolean).join("  ");
      if (vert && big[3] > 1.1) labels.push(text(cx, cy + 0.44, Math.min(17, size), vert, { class: "pl-t sub" }));
    }
  }
  // Furniture over the rooms, under the labels.
  for (const p of floor.furniture ?? []) {
    if (focusRoom && !focusRoom.layout.rects.some((q) => p.x + p.w / 2 >= q[0] && p.x + p.w / 2 <= q[0] + q[2] && p.y + p.d / 2 >= q[1] && p.y + p.d / 2 <= q[1] + q[3])) continue;
    layer.append(symbol(p));
  }
  // Arrows: out through the walls and between the rooms of this floor.
  const flows = flow ? heatFlows(floor, rooms, focusRoom ? focus : null) : [];
  for (const f of flows) {
    if (f.kind === "out") labels.push(arrow(f.x, f.y, f.dir, f.watts, fmtW, wall));
    else if (f.kind === "room") labels.push(arrow(f.x, f.y, f.dir, f.watts, fmtW));
  }
  root.flows = flows;
  for (const l of labels) layer.append(l);
  if (!focusRoom) {
    const nx = vb[0] + vb[2] - 0.35;
    const ny = vb[1] + 0.25;
    root.append(text(nx, ny + 0.2, 24, "N", { class: "pl-t b" }),
      svg("path", { d: `M${nx * S} ${(ny + 0.3) * S}l-11 34 11-8 11 8z`, class: "pl-north" }));
  }
  return root;
}
