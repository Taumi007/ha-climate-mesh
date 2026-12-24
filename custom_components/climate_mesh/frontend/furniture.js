// Furniture and fittings on the plan (house.floors[].furniture, see
// core/furniture.py): symbols for the 2D plan, boxes for the 3D view and
// the snapping of the editor. A piece is {type, x, y, w, d, rot, h?, name?}:
// x/y its north-west corner, w west–east, d north–south (m), rot the side its
// front faces (0 south, 90 west, 180 north, 270 east).
const NS = "http://www.w3.org/2000/svg";
const S = 100;
const el = (tag, attrs = {}) => {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  return e;
};

// As core/furniture.py KINDS: size, height, z above the floor, its look.
export const KINDS = {
  stairs: { w: 1.0, d: 2.8, h: 0, icon: "stairs", c: "wood" },
  wardrobe: { w: 1.5, d: 0.6, h: 2.1, icon: "wardrobe-outline", c: "wood", rsi: 0.5 },
  built_in: { w: 1.5, d: 0.6, h: 2.4, icon: "wardrobe", c: "white", rsi: 1.0 },
  shelf: { w: 0.9, d: 0.35, h: 1.8, icon: "bookshelf", c: "wood" },
  sideboard: { w: 1.6, d: 0.45, h: 0.8, icon: "dresser-outline", c: "wood", rsi: 0.5 },
  kitchen_base: { w: 0.6, d: 0.6, h: 0.9, icon: "countertop-outline", c: "white", rsi: 0.5 },
  kitchen_wall: { w: 0.6, d: 0.35, h: 0.7, z: 1.45, icon: "cupboard-outline", c: "white" },
  kitchen_tall: { w: 0.6, d: 0.6, h: 2.1, icon: "cupboard", c: "white", rsi: 1.0 },
  fridge: { w: 0.6, d: 0.65, h: 1.8, icon: "fridge-outline", c: "white", rsi: 0.5 },
  stove: { w: 0.6, d: 0.6, h: 0.9, icon: "stove", c: "dark", rsi: 0.5 },
  sink: { w: 1.2, d: 0.6, h: 0.9, icon: "faucet", c: "white", rsi: 0.5 },
  table: { w: 1.6, d: 0.9, h: 0.75, icon: "table-furniture", c: "wood" },
  chair: { w: 0.45, d: 0.45, h: 0.9, icon: "chair-rolling", c: "wood" },
  desk: { w: 1.4, d: 0.7, h: 0.75, icon: "desk", c: "wood" },
  sofa: { w: 2.2, d: 0.9, h: 0.85, icon: "sofa-outline", c: "fabric" },
  armchair: { w: 0.85, d: 0.85, h: 0.85, icon: "seat-outline", c: "fabric" },
  bed: { w: 1.8, d: 2.0, h: 0.5, icon: "bed-outline", c: "fabric" },
  bath: { w: 0.75, d: 1.7, h: 0.6, icon: "bathtub-outline", c: "sanitary" },
  shower: { w: 0.9, d: 0.9, h: 0.05, icon: "shower", c: "sanitary" },
  wc: { w: 0.4, d: 0.6, h: 0.4, icon: "toilet", c: "sanitary" },
  basin: { w: 0.6, d: 0.45, h: 0.85, icon: "hand-wash-outline", c: "sanitary" },
  washer: { w: 0.6, d: 0.6, h: 0.85, icon: "washing-machine", c: "white", rsi: 0.5 },
};
export const GROUPS = [
  ["stairs", "wardrobe", "built_in", "shelf", "sideboard"],
  ["kitchen_base", "kitchen_wall", "kitchen_tall", "fridge", "stove", "sink"],
  ["table", "chair", "desk", "sofa", "armchair", "bed"],
  ["bath", "shower", "wc", "basin", "washer"],
];
export const COLORS = {
  wood: [0.74, 0.6, 0.44, 1], white: [0.93, 0.93, 0.91, 1], dark: [0.35, 0.35, 0.37, 1],
  fabric: [0.52, 0.58, 0.66, 1], sanitary: [0.97, 0.98, 0.99, 1],
};
export const TOUCH = 0.15; // m, as core/furniture.py
const BACK = { 0: "N", 90: "E", 180: "S", 270: "W" };
const ROT_OF_BACK = { N: 0, E: 90, S: 180, W: 270 };

export const heightOf = (p) => p.h ?? KINDS[p.type]?.h ?? 0.8;
export const backOf = (p) => BACK[p.rot ?? 0];

// Length along its back and depth, whatever way it is turned.
const ld = (p) => ((p.rot ?? 0) % 180 === 0 ? [p.w, p.d] : [p.d, p.w]);

/** SVG symbol of a piece (pointer events off; the editor hit-tests itself). */
export function symbol(p, attrs = {}) {
  const [L, D] = ld(p);
  const g = el("g", { class: `pl-furn ${p.type}`, transform: `translate(${(p.x + p.w / 2) * S} ${(p.y + p.d / 2) * S}) rotate(${p.rot ?? 0})`, ...attrs });
  // Local frame: back at the top (y = -D/2), front at the bottom.
  const x0 = (-L / 2) * S;
  const y0 = (-D / 2) * S;
  const W = L * S;
  const H = D * S;
  const r = (x, y, w, h, extra = {}) => g.append(el("rect", { x: x0 + x * W, y: y0 + y * H, width: w * W, height: h * H, ...extra }));
  const line = (ax, ay, bx, by) => g.append(el("line", { x1: x0 + ax * W, y1: y0 + ay * H, x2: x0 + bx * W, y2: y0 + by * H }));
  const circ = (cx, cy, rr) => g.append(el("circle", { cx: x0 + cx * W, cy: y0 + cy * H, r: rr * S }));
  const ell = (cx, cy, rx, ry) => g.append(el("ellipse", { cx: x0 + cx * W, cy: y0 + cy * H, rx: rx * W, ry: ry * H }));
  const t = p.type;
  if (t === "stairs") {
    r(0, 0, 1, 1);
    const n = Math.max(2, Math.round(D / 0.28));
    for (let i = 1; i < n; i++) line(0, i / n, 1, i / n);
    // Arrow up the run (towards the back).
    line(0.5, 0.92, 0.5, 0.1);
    line(0.5, 0.1, 0.4, 0.2);
    line(0.5, 0.1, 0.6, 0.2);
  } else if (t === "wardrobe" || t === "built_in" || t === "kitchen_tall") {
    r(0, 0, 1, 1);
    line(0, 0, 1, 1);
    if (t === "built_in" || t === "kitchen_tall") line(1, 0, 0, 1);
  } else if (t === "shelf") {
    r(0, 0, 1, 1);
    line(0, 0.5, 1, 0.5);
  } else if (t === "sideboard" || t === "desk" || t === "washer") {
    r(0, 0, 1, 1);
    line(0, 0.85, 1, 0.85);
    if (t === "washer") circ(0.5, 0.45, Math.min(L, D) * 0.3);
  } else if (t === "kitchen_base") {
    r(0, 0, 1, 1);
    line(0, 0.9, 1, 0.9);
  } else if (t === "kitchen_wall") {
    r(0, 0, 1, 1, { "stroke-dasharray": "6 4" });
  } else if (t === "fridge") {
    r(0, 0, 1, 1);
    line(0, 0.88, 1, 0.88);
    line(0.2, 0.3, 0.8, 0.3);
  } else if (t === "stove") {
    r(0, 0, 1, 1);
    const rr = Math.min(L, D) * 0.14;
    for (const [cx, cy] of [[0.28, 0.3], [0.72, 0.3], [0.28, 0.7], [0.72, 0.7]]) circ(cx, cy, rr);
  } else if (t === "sink") {
    r(0, 0, 1, 1);
    r(0.12, 0.18, 0.4, 0.64, { rx: 6 });
    circ(0.32, 0.5, 0.025);
  } else if (t === "table") {
    r(0, 0, 1, 1, { rx: 6 });
  } else if (t === "chair") {
    r(0.05, 0.15, 0.9, 0.8, { rx: 4 });
    r(0.05, 0, 0.9, 0.16);
  } else if (t === "sofa" || t === "armchair") {
    r(0, 0, 1, 1, { rx: 8 });
    const arm = Math.min(0.18, 0.2 / L);
    r(arm, 0.3, 1 - 2 * arm, 0.7);
    line(0, 0.3, 1, 0.3);
  } else if (t === "bed") {
    r(0, 0, 1, 1);
    const two = L >= 1.4;
    for (const cx of two ? [0.07, 0.53] : [0.15]) r(cx, 0.05, two ? 0.4 : 0.7, 0.14, { rx: 6 });
    line(0, 0.3, 1, 0.3);
  } else if (t === "bath") {
    r(0, 0, 1, 1);
    r(0.1, 0.06, 0.8, 0.88, { rx: 18 });
    circ(0.5, 0.15, 0.03);
  } else if (t === "shower") {
    r(0, 0, 1, 1);
    line(0, 0, 1, 1);
    line(1, 0, 0, 1);
    circ(0.5, 0.5, 0.04);
  } else if (t === "wc") {
    r(0.05, 0, 0.9, 0.3);
    ell(0.5, 0.62, 0.38, 0.33);
  } else if (t === "basin") {
    r(0, 0, 1, 0.3);
    ell(0.5, 0.52, 0.42, 0.42);
  } else {
    r(0, 0, 1, 1);
  }
  return g;
}

/** Boxes for the 3D view: [[x, y, w, d], z, h, colour] (z from the floor). */
export function boxes(p) {
  const k = KINDS[p.type] ?? {};
  const col = COLORS[k.c] ?? COLORS.wood;
  const H = heightOf(p);
  const q = [p.x, p.y, p.w, p.d];
  if (p.type === "stairs") return [];
  if (p.type === "table" || p.type === "desk") {
    const leg = 0.05;
    return [[q, H - 0.04, 0.04, col], ...[[0, 0], [1, 0], [0, 1], [1, 1]].map(([a, b]) =>
      [[p.x + a * (p.w - leg), p.y + b * (p.d - leg), leg, leg], 0, H - 0.04, col])];
  }
  if (p.type === "sofa" || p.type === "armchair" || p.type === "chair" || p.type === "bed") {
    // A seat (or mattress) and a back along the wall side.
    const seat = p.type === "bed" ? H : Math.min(0.45, H);
    const back = backOf(p);
    const t = p.type === "chair" ? 0.06 : p.type === "bed" ? 0.08 : 0.2;
    const bq = back === "N" ? [p.x, p.y, p.w, t] : back === "S" ? [p.x, p.y + p.d - t, p.w, t]
      : back === "W" ? [p.x, p.y, t, p.d] : [p.x + p.w - t, p.y, t, p.d];
    const top = p.type === "bed" ? H + 0.45 : H;
    return [[q, 0, seat, col], [bq, seat, top - seat, col]];
  }
  return [[q, k.z ?? 0, H, col]];
}

/** Steps of a staircase, rising from its front to its back over ``rise``. */
export function steps(p, rise) {
  const back = backOf(p);
  const along = back === "N" || back === "S" ? p.d : p.w;
  const n = Math.max(2, Math.round(rise / 0.18));
  const run = along / n;
  const out = [];
  for (let i = 0; i < n; i++) {
    // i = 0 at the front.
    const off = (n - 1 - i) * run;
    const q = back === "N" ? [p.x, p.y + off, p.w, run] : back === "S" ? [p.x, p.y + along - off - run, p.w, run]
      : back === "W" ? [p.x + off, p.y, run, p.d] : [p.x + along - off - run, p.y, run, p.d];
    out.push([q, (i * rise) / n, rise / n]);
  }
  return out;
}

export const inPiece = (p, pt) => pt[0] >= p.x && pt[0] <= p.x + p.w && pt[1] >= p.y && pt[1] <= p.y + p.d;

/** The rectangle (of all owners) a point is in. */
export function rectAt(m, pt) {
  for (const o of m.owners) for (const q of o.rects) if (pt[0] >= q[0] && pt[0] <= q[0] + q[2] && pt[1] >= q[1] && pt[1] <= q[1] + q[3]) return q;
  return null;
}

/** A new piece of ``type`` centred on ``pt``: with its back against the
 * nearest wall of the rectangle it is in, when that is within ``reach``. */
export function placeAt(type, pt, q, reach = 0.6) {
  const k = KINDS[type];
  let piece = { type, x: pt[0] - k.w / 2, y: pt[1] - k.d / 2, w: k.w, d: k.d, rot: 0 };
  if (!q) return round(piece);
  const gaps = { N: pt[1] - q[1], S: q[1] + q[3] - pt[1], W: pt[0] - q[0], E: q[0] + q[2] - pt[0] };
  const [side, gap] = Object.entries(gaps).sort((a, b) => a[1] - b[1])[0];
  if (gap > reach + Math.max(k.d, 0.3)) return round(clampInto(piece, q));
  piece = turn({ ...piece, rot: ROT_OF_BACK[side] }, ROT_OF_BACK[side]);
  return round(clampInto(toWall(piece, q, side), q));
}

// Sizes for a rotation: w/d follow the back's direction.
function turn(p, rot) {
  const k = KINDS[p.type];
  const L = k?.w ?? p.w;
  const D = k?.d ?? p.d;
  const cx = p.x + p.w / 2;
  const cy = p.y + p.d / 2;
  const [w, d] = rot % 180 === 0 ? [L, D] : [D, L];
  return { ...p, rot, w, d, x: cx - w / 2, y: cy - d / 2 };
}

function toWall(p, q, side) {
  if (side === "N") return { ...p, y: q[1] };
  if (side === "S") return { ...p, y: q[1] + q[3] - p.d };
  if (side === "W") return { ...p, x: q[0] };
  return { ...p, x: q[0] + q[2] - p.w };
}

function clampInto(p, q) {
  const x = Math.min(Math.max(p.x, q[0]), q[0] + q[2] - p.w);
  const y = Math.min(Math.max(p.y, q[1]), q[1] + q[3] - p.d);
  return { ...p, x: p.w <= q[2] ? x : p.x, y: p.d <= q[3] ? y : p.y };
}

const r3 = (v) => Math.round(v * 1000) / 1000;
function round(p) {
  return { ...p, x: r3(p.x), y: r3(p.y), w: r3(p.w), d: r3(p.d) };
}

/** Turned by 90° about its centre (w and d swap), kept inside ``q``. */
export function rotated(p, q = null) {
  const rot = ((p.rot ?? 0) + 90) % 360;
  const cx = p.x + p.w / 2;
  const cy = p.y + p.d / 2;
  const out = { ...p, rot, w: p.d, d: p.w, x: cx - p.d / 2, y: cy - p.w / 2 };
  return round(q ? clampInto(out, q) : out);
}

/** Moved by (dx, dy), then snapped to a wall of its rectangle within TOUCH. */
export function moved(p, dx, dy, q, step) {
  const sn = (v) => Math.round(v / step) * step;
  let out = { ...p, x: sn(p.x + dx), y: sn(p.y + dy) };
  if (q) {
    if (Math.abs(out.y - q[1]) < TOUCH) out.y = q[1];
    if (Math.abs(q[1] + q[3] - (out.y + out.d)) < TOUCH) out.y = q[1] + q[3] - out.d;
    if (Math.abs(out.x - q[0]) < TOUCH) out.x = q[0];
    if (Math.abs(q[0] + q[2] - (out.x + out.w)) < TOUCH) out.x = q[0] + q[2] - out.w;
  }
  return round(out);
}
