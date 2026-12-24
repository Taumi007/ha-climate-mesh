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
  wardrobe: { w: 1.5, d: 0.6, h: 2.1, icon: "wardrobe-outline", c: "wood", rsi: 0.5, cover: 1 },
  built_in: { w: 1.5, d: 0.6, h: 2.4, icon: "wardrobe", c: "white", rsi: 1.0, cover: 1 },
  shelf: { w: 0.9, d: 0.35, h: 1.8, icon: "bookshelf", c: "wood" },
  sideboard: { w: 1.6, d: 0.45, h: 0.8, icon: "dresser-outline", c: "wood", rsi: 0.5, cover: 1 },
  kitchen_base: { w: 0.6, d: 0.6, h: 0.9, icon: "countertop-outline", c: "white", rsi: 0.5, cover: 1 },
  kitchen_wall: { w: 0.6, d: 0.35, h: 0.7, z: 1.45, icon: "cupboard-outline", c: "white" },
  kitchen_tall: { w: 0.6, d: 0.6, h: 2.1, icon: "cupboard", c: "white", rsi: 1.0, cover: 1 },
  fridge: { w: 0.6, d: 0.65, h: 1.8, icon: "fridge-outline", c: "white", rsi: 0.5, cover: 1 },
  stove: { w: 0.6, d: 0.6, h: 0.9, icon: "stove", c: "dark", rsi: 0.5, cover: 1 },
  sink: { w: 1.2, d: 0.6, h: 0.9, icon: "faucet", c: "white", rsi: 0.5, cover: 1 },
  table: { w: 1.6, d: 0.9, h: 0.75, icon: "table-furniture", c: "wood" },
  chair: { w: 0.45, d: 0.45, h: 0.9, icon: "chair-rolling", c: "wood" },
  desk: { w: 1.4, d: 0.7, h: 0.75, icon: "desk", c: "wood" },
  sofa: { w: 2.2, d: 0.9, h: 0.85, icon: "sofa-outline", c: "fabric", cover: 0.3 },
  armchair: { w: 0.85, d: 0.85, h: 0.85, icon: "seat-outline", c: "fabric" },
  bed: { w: 1.8, d: 2.0, h: 0.5, icon: "bed-outline", c: "fabric", cover: 0.5 },
  bath: { w: 0.75, d: 1.7, h: 0.6, icon: "bathtub-outline", c: "sanitary", cover: 1 },
  shower: { w: 0.9, d: 0.9, h: 0.05, icon: "shower", c: "sanitary", cover: 1 },
  wc: { w: 0.4, d: 0.6, h: 0.4, icon: "toilet", c: "sanitary" },
  basin: { w: 0.6, d: 0.45, h: 0.85, icon: "hand-wash-outline", c: "sanitary" },
  washer: { w: 0.6, d: 0.6, h: 0.85, icon: "washing-machine", c: "white", rsi: 0.5, cover: 1 },
  // L-shaped: arms of depth ``arm`` along the back and the left side
  // (``flip``: the right side, seen from the front).
  corner_bench: { w: 1.8, d: 1.4, h: 0.85, arm: 0.5, icon: "sofa-outline", c: "wood", rsi: 0.25, cover: 0.6 },
  kitchen_corner: { w: 1.1, d: 1.1, h: 0.9, arm: 0.6, icon: "countertop", c: "white", rsi: 0.5, cover: 1 },
  kitchen_wall_corner: { w: 0.7, d: 0.7, h: 0.7, z: 1.45, arm: 0.35, icon: "cupboard-outline", c: "white" },
  dishwasher: { w: 0.6, d: 0.6, h: 0.9, icon: "dishwasher", c: "white", rsi: 0.5, cover: 1 },
  oven_tall: { w: 0.6, d: 0.6, h: 2.1, icon: "toaster-oven", c: "white", rsi: 1.0, cover: 1 },
  dresser: { w: 0.9, d: 0.5, h: 1.0, icon: "dresser", c: "wood", rsi: 0.5, cover: 1 },
  nightstand: { w: 0.45, d: 0.4, h: 0.55, icon: "lamp-outline", c: "wood" },
  tv_board: { w: 1.8, d: 0.42, h: 0.5, icon: "television-box", c: "dark", rsi: 0.25, cover: 1 },
  tv: { w: 1.25, d: 0.08, h: 0.72, z: 0.6, icon: "television", c: "black" },
  coffee_table: { w: 1.1, d: 0.6, h: 0.45, icon: "table-furniture", c: "wood" },
  bench: { w: 1.6, d: 0.4, h: 0.45, icon: "bench", c: "wood" },
  piano: { w: 1.5, d: 0.6, h: 1.25, icon: "piano", c: "black", rsi: 0.5, cover: 1 },
  plant: { w: 0.5, d: 0.5, h: 1.2, icon: "sprout-outline", c: "green" },
  rug: { w: 2.0, d: 1.4, h: 0.01, icon: "rug", c: "fabric", cover: 0.2 },
  stove_wood: { w: 0.55, d: 0.5, h: 1.1, icon: "fireplace", c: "black" },
  dryer: { w: 0.6, d: 0.65, h: 0.85, icon: "tumble-dryer", c: "white", rsi: 0.5, cover: 1 },
  boiler: { w: 0.45, d: 0.4, h: 0.8, z: 1.1, icon: "water-boiler", c: "white" },
  workbench: { w: 1.8, d: 0.7, h: 0.9, icon: "toolbox-outline", c: "wood" },
  car: { w: 1.85, d: 4.5, h: 1.5, icon: "car-side", c: "metal" },
};
export const GROUPS = [
  ["stairs", "wardrobe", "built_in", "shelf", "sideboard", "dresser", "tv_board", "tv", "piano", "plant", "rug", "stove_wood"],
  ["kitchen_base", "kitchen_corner", "kitchen_wall", "kitchen_wall_corner", "kitchen_tall", "oven_tall", "fridge", "stove", "sink", "dishwasher"],
  ["table", "chair", "bench", "corner_bench", "desk", "sofa", "armchair", "coffee_table", "bed", "nightstand"],
  ["bath", "shower", "wc", "basin", "washer", "dryer", "boiler"],
  ["workbench", "car"],
];
export const COLORS = {
  wood: [0.74, 0.6, 0.44, 1], white: [0.93, 0.93, 0.91, 1], dark: [0.35, 0.35, 0.37, 1],
  fabric: [0.52, 0.58, 0.66, 1], sanitary: [0.97, 0.98, 0.99, 1], black: [0.16, 0.16, 0.18, 1],
  green: [0.36, 0.6, 0.34, 1], metal: [0.55, 0.62, 0.7, 1],
};
export const TOUCH = 0.15; // m, as core/furniture.py
const BACK = { 0: "N", 90: "E", 180: "S", 270: "W" };
const ROT_OF_BACK = { N: 0, E: 90, S: 180, W: 270 };

/** Floor area a piece stands on (an L-shaped one only its two arms), m². */
export function footprint(p) {
  const a = KINDS[p.type]?.arm;
  if (!a) return p.w * p.d;
  const [L, D] = ld(p);
  const ar = Math.min(a, L, D);
  return L * ar + ar * Math.max(0, D - ar);
}

export const heightOf = (p) => p.h ?? KINDS[p.type]?.h ?? 0.8;
export const backOf = (p) => BACK[p.rot ?? 0];

// Length along its back and depth, whatever way it is turned.
const ld = (p) => ((p.rot ?? 0) % 180 === 0 ? [p.w, p.d] : [p.d, p.w]);

/** A rectangle in the piece's own frame (u, v from its back-left corner as
 * seen from the front, as shares of length and depth) on the plan. */
export function local(p, u, v, du, dv) {
  const [L, D] = ld(p);
  const flip = p.flip ? -1 : 1;
  // Centre in the local frame (x to the right seen from above with the back
  // at the top, y towards the front), mirrored for flipped corner pieces.
  const lx = flip * ((u + du / 2 - 0.5) * L);
  const ly = (v + dv / 2 - 0.5) * D;
  const a = ((p.rot ?? 0) * Math.PI) / 180;
  const c = Math.round(Math.cos(a));
  const s = Math.round(Math.sin(a));
  const cx = p.x + p.w / 2 + lx * c - ly * s;
  const cy = p.y + p.d / 2 + lx * s + ly * c;
  const [w, d] = (p.rot ?? 0) % 180 === 0 ? [du * L, dv * D] : [dv * D, du * L];
  return [cx - w / 2, cy - d / 2, w, d];
}

// Shares of length and depth an L-shaped piece's arms take.
const arms = (p) => {
  const [L, D] = ld(p);
  const a = KINDS[p.type]?.arm ?? 0.5;
  return [Math.min(0.9, a / L), Math.min(0.9, a / D)];
};

/** SVG symbol of a piece (pointer events off; the editor hit-tests itself). */
export function symbol(p, attrs = {}) {
  if (p.type === "stairs") return stairSymbol(p, attrs);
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
  const pathL = (au, av, extra = {}) => {
    // Back arm full length, side arm on the left (mirrored when flipped).
    const fx = (u) => x0 + (p.flip ? 1 - u : u) * W;
    const pts = [[0, 0], [1, 0], [1, av], [au, av], [au, 1], [0, 1]];
    g.append(el("path", { d: `M${pts.map(([u, v]) => `${fx(u)} ${y0 + v * H}`).join("L")}Z`, ...extra }));
  };
  if (KINDS[t]?.arm) {
    const [au, av] = arms(p);
    pathL(au, av, t === "kitchen_wall_corner" ? { "stroke-dasharray": "6 4" } : {});
    if (t === "corner_bench") pathL(au * 0.45, av * 0.45);
    if (t === "kitchen_corner") {
      const fx = (u) => (p.flip ? 1 - u : u);
      line(fx(au), av, fx(au), 1);
      line(fx(au), av, fx(1), av);
    }
  } else if (t === "stairs") {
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
  } else if (["sideboard", "desk", "washer", "dryer", "dishwasher", "tv_board", "workbench"].includes(t)) {
    r(0, 0, 1, 1);
    line(0, 0.85, 1, 0.85);
    if (t === "washer" || t === "dryer") circ(0.5, 0.45, Math.min(L, D) * 0.3);
    if (t === "dishwasher") line(0.2, 0.3, 0.8, 0.3);
  } else if (t === "dresser" || t === "nightstand") {
    r(0, 0, 1, 1);
    for (const v of [0.4, 0.7]) line(0, v, 1, v);
  } else if (t === "tv") {
    r(0, 0, 1, 1, { class: "solid" });
    line(0.35, 1, 0.65, 1);
  } else if (t === "coffee_table") {
    r(0, 0, 1, 1, { rx: 10 });
  } else if (t === "bench") {
    r(0, 0, 1, 1, { rx: 4 });
    line(0.06, 0.5, 0.94, 0.5);
  } else if (t === "piano") {
    r(0, 0, 1, 1);
    r(0, 0.6, 1, 0.4);
    for (let i = 1; i < 12; i++) line(i / 12, 0.6, i / 12, 1);
  } else if (t === "plant") {
    circ(0.5, 0.5, Math.min(L, D) * 0.45);
    circ(0.5, 0.5, Math.min(L, D) * 0.18);
  } else if (t === "rug") {
    r(0, 0, 1, 1, { "stroke-dasharray": "3 3" });
    r(0.06, 0.08, 0.88, 0.84, { "stroke-dasharray": "3 3" });
  } else if (t === "stove_wood") {
    r(0, 0, 1, 1, { rx: 6 });
    circ(0.5, 0.15, 0.06);
    r(0.2, 0.4, 0.6, 0.45);
  } else if (t === "boiler") {
    r(0, 0, 1, 1, { "stroke-dasharray": "6 4" });
    circ(0.5, 0.5, Math.min(L, D) * 0.25);
  } else if (t === "car") {
    r(0, 0, 1, 1, { rx: 30 });
    r(0.1, 0.25, 0.8, 0.2, { rx: 8 });
    r(0.1, 0.62, 0.8, 0.14, { rx: 8 });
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
  if (k.arm) {
    const [au, av] = arms(p);
    const z = k.z ?? 0;
    if (p.type === "corner_bench") {
      // Seats along both arms, backrests at the walls.
      const bu = Math.min(au, 0.12 / ld(p)[0]);
      const bv = Math.min(av, 0.12 / ld(p)[1]);
      return [[local(p, 0, 0, 1, av), z, 0.45, col], [local(p, 0, av, au, 1 - av), z, 0.45, col],
        [local(p, 0, 0, 1, bv), 0.45, H - 0.45, col], [local(p, 0, bv, bu, 1 - bv), 0.45, H - 0.45, col]];
    }
    return [[local(p, 0, 0, 1, av), z, H, col], [local(p, 0, av, au, 1 - av), z, H, col]];
  }
  if (p.type === "coffee_table" || p.type === "bench" || p.type === "workbench") {
    const leg = 0.05;
    const top = p.type === "workbench" ? 0.06 : 0.04;
    return [[q, H - top, top, col], ...[[0, 0], [1, 0], [0, 1], [1, 1]].map(([a, b]) =>
      [[p.x + a * (p.w - leg), p.y + b * (p.d - leg), leg, leg], 0, H - top, col])];
  }
  if (p.type === "tv") {
    // Screen on a foot (or on the wall: change its height above the floor).
    const z = k.z ?? 0.6;
    const foot = local(p, 0.4, 0, 0.2, 1);
    return [[q, z, H, col], [foot, 0.5, z - 0.5, col]];
  }
  if (p.type === "plant") {
    const pot = local(p, 0.25, 0.25, 0.5, 0.5);
    return [[pot, 0, 0.35, COLORS.dark], [q, 0.35, H - 0.35, col]];
  }
  if (p.type === "car") {
    return [[q, 0.15, 0.65, col], [local(p, 0.06, 0.25, 0.88, 0.5), 0.8, H - 0.8, col]];
  }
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
  if (p.type === "stairs") {
    const out = stairsTurned(p);
    const cx = p.x + p.w / 2;
    const cy = p.y + p.d / 2;
    return round(q ? clampInto({ ...out, x: cx - out.w / 2, y: cy - out.d / 2 }, q) : { ...out, x: cx - out.w / 2, y: cy - out.d / 2 });
  }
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

// ── Stairs from segments ────────────────────────────────────────────────
// A staircase is a piece of type "stairs" with ``parts``: flights and
// landings one after the other along a centre line, positions relative to
// the piece's x/y (its north-west corner), so moving it moves them all:
//   {kind: "flight"|"landing", dir (°, the way up: 0 north, 90 east),
//    len, width, z? (a landing's height above the floor), side? (shift to
//    the right of the way up), sx?/sy? (own start, else where the one
//    before ends), rail: "none"|"left"|"right"|"both",
//    below: "open"|"closed", above: "open"|"closed"}
// A piece without parts is a straight flight up towards its back.
export const RISER = 0.18; // m, about one step
const UP_OF_BACK = { N: 0, E: 90, S: 180, W: 270 };
const rad = (deg) => (deg * Math.PI) / 180;
const fwd = (deg) => [Math.sin(rad(deg)), -Math.cos(rad(deg))];
const right = (deg) => [Math.cos(rad(deg)), Math.sin(rad(deg))];

/** The parts of a staircase (a plain one gets a single flight). */
export function partsOf(p) {
  if (Array.isArray(p.parts) && p.parts.length) return p.parts;
  const back = backOf(p);
  const dir = UP_OF_BACK[back];
  const [len, width] = back === "N" || back === "S" ? [p.d, p.w] : [p.w, p.d];
  // Start at the middle of the front edge.
  const sx = back === "N" || back === "S" ? p.w / 2 : back === "E" ? 0 : p.w;
  const sy = back === "W" || back === "E" ? p.d / 2 : back === "N" ? p.d : 0;
  return [{ kind: "flight", dir, len, width, sx, sy, rail: "none", below: "closed", above: "open" }];
}

/** Each part laid out: corners (plan, absolute), heights at its start and
 * end, and its own values. ``rise`` the height the stairs climb. */
export function stairLayout(p, rise) {
  const parts = partsOf(p);
  // Heights at the boundaries: landings fix them, flights share the rest by
  // their length.
  const n = parts.length;
  const fixed = Array(n + 1).fill(null);
  fixed[0] = 0;
  fixed[n] = rise;
  parts.forEach((s, i) => {
    if (s.kind === "landing") {
      const z = s.z ?? null;
      if (z !== null) { fixed[i] = z; fixed[i + 1] = z; }
    }
  });
  const runOf = (s) => (s.kind === "flight" ? s.len : 0);
  const cum = [0];
  parts.forEach((s) => cum.push(cum[cum.length - 1] + runOf(s)));
  const zAt = fixed.map((v, i) => {
    if (v !== null) return v;
    let a = i;
    while (fixed[a] === null) a--;
    let b = i;
    while (fixed[b] === null) b++;
    const span = cum[b] - cum[a];
    return span > 0 ? fixed[a] + ((fixed[b] - fixed[a]) * (cum[i] - cum[a])) / span : fixed[a];
  });
  // Landings without a height stay level: at the height they are reached.
  parts.forEach((s, i) => { if (s.kind === "landing" && fixed[i] === null) zAt[i + 1] = zAt[i]; });
  const out = [];
  let at = [p.w / 2, p.d];
  let prev = null;
  parts.forEach((s, i) => {
    const dir = (((s.dir ?? 0) % 360) + 360) % 360;
    const u = fwd(dir);
    const r = right(dir);
    let start;
    if (s.sx !== undefined && s.sy !== undefined) start = [s.sx, s.sy];
    else if (prev?.kind === "landing" && prev.dir !== dir) {
      // Leave the landing on the side the new direction points to.
      const c = prev.centre;
      const t = rad(dir - prev.dir);
      const ext = Math.abs(Math.cos(t)) * prev.len / 2 + Math.abs(Math.sin(t)) * prev.width / 2;
      start = [c[0] + u[0] * ext, c[1] + u[1] * ext];
    } else start = at;
    const side = s.side ?? 0;
    start = [start[0] + r[0] * side, start[1] + r[1] * side];
    const len = s.len ?? 1;
    const w = s.width ?? 1;
    const end = [start[0] + u[0] * len, start[1] + u[1] * len];
    const hw = w / 2;
    // Corners: start left, start right, end right, end left.
    const pts = [
      [start[0] - r[0] * hw, start[1] - r[1] * hw], [start[0] + r[0] * hw, start[1] + r[1] * hw],
      [end[0] + r[0] * hw, end[1] + r[1] * hw], [end[0] - r[0] * hw, end[1] - r[1] * hw],
    ].map(([x, y]) => [p.x + x, p.y + y]);
    const z0 = zAt[i];
    const z1 = s.kind === "landing" ? zAt[i] : zAt[i + 1];
    const item = { ...s, kind: s.kind === "landing" ? "landing" : "flight", dir, len, width: w, start, end, u, r, pts, z0, z1,
      centre: [(start[0] + end[0]) / 2, (start[1] + end[1]) / 2], i };
    out.push(item);
    at = end;
    prev = item;
  });
  return out;
}

/** The piece with its box fitted round its parts (they keep their place). */
export function fitStairs(p) {
  if (!Array.isArray(p.parts) || !p.parts.length) return p;
  const lay = stairLayout({ ...p, x: 0, y: 0 }, 1);
  const xs = lay.flatMap((s) => s.pts.map((q) => q[0]));
  const ys = lay.flatMap((s) => s.pts.map((q) => q[1]));
  const mx = Math.min(...xs);
  const my = Math.min(...ys);
  const parts = lay.map((s, i) => {
    const part = { ...p.parts[i] };
    // Every part keeps its own start, so later edits do not move the others.
    part.sx = r3(s.start[0] - (s.side ?? 0) * s.r[0] - mx);
    part.sy = r3(s.start[1] - (s.side ?? 0) * s.r[1] - my);
    if (i > 0 && p.parts[i].sx === undefined) { delete part.sx; delete part.sy; }
    return part;
  });
  return round({ ...p, x: p.x + mx, y: p.y + my, w: Math.max(0.1, Math.max(...xs) - mx), d: Math.max(0.1, Math.max(...ys) - my), rot: 0, parts });
}

/** A straight, an L or a U staircase to start from. */
export function stairPreset(kind, at, width = 1.0, rise = 2.75) {
  const n = Math.max(2, Math.round(rise / RISER));
  const going = 0.27;
  const full = n * going;
  const base = { rail: "right", below: "closed", above: "open" };
  let parts;
  if (kind === "straight") parts = [{ kind: "flight", dir: 0, len: r3(full), width, ...base, sx: 0, sy: 0 }];
  else if (kind === "l_left" || kind === "l_right") {
    const half = r3(full / 2);
    parts = [
      { kind: "flight", dir: 0, len: half, width, ...base, sx: 0, sy: 0 },
      { kind: "landing", dir: 0, len: width, width, z: r3(rise / 2), ...base },
      { kind: "flight", dir: kind === "l_left" ? 270 : 90, len: half, width, ...base },
    ];
  } else {
    const half = r3(full / 2);
    const gap = 0.1;
    parts = [
      { kind: "flight", dir: 0, len: half, width, ...base, sx: 0, sy: 0 },
      { kind: "landing", dir: 0, len: width, width: r3(2 * width + gap), side: r3((width + gap) / 2), z: r3(rise / 2), ...base },
      { kind: "flight", dir: 180, len: half, width, ...base, side: r3(-(width + gap) / 2) },
    ];
  }
  return fitStairs({ type: "stairs", x: at[0], y: at[1], w: 1, d: 1, rot: 0, parts });
}

/** Turned by 90° clockwise about the middle of its box. */
export function stairsTurned(p) {
  const lay = stairLayout({ ...p, x: 0, y: 0 }, 1);
  const parts = lay.map((s, i) => {
    const part = { ...partsOf(p)[i], dir: (s.dir + 90) % 360 };
    // (x, y) → (d − y, x): a quarter turn clockwise in the box.
    const base = [s.start[0] - (s.side ?? 0) * s.r[0], s.start[1] - (s.side ?? 0) * s.r[1]];
    if (i === 0 || part.sx !== undefined) {
      part.sx = r3(p.d - base[1]);
      part.sy = r3(base[0]);
    }
    return part;
  });
  return fitStairs({ ...p, w: p.d, d: p.w, parts });
}

/** 2D symbol of a staircase (absolute coordinates on the plan). */
function stairSymbol(p, attrs) {
  const g = el("g", { class: "pl-furn stairs", ...attrs });
  const lay = stairLayout(p, 2.75);
  const P = (q) => `${q[0] * S} ${q[1] * S}`;
  const L = (a, b, extra = {}) => g.append(el("line", { x1: a[0] * S, y1: a[1] * S, x2: b[0] * S, y2: b[1] * S, ...extra }));
  for (const s of lay) {
    g.append(el("path", { d: `M${s.pts.map(P).join("L")}Z`, class: `${s.below === "open" ? "open" : ""} ${s.above === "closed" ? "under" : ""}` }));
    const [a, b, c, d] = s.pts;
    if (s.kind === "flight") {
      const n = Math.max(1, Math.round(Math.abs(s.z1 - s.z0) / RISER));
      for (let k = 1; k < n; k++) {
        const t = k / n;
        L([a[0] + (d[0] - a[0]) * t, a[1] + (d[1] - a[1]) * t], [b[0] + (c[0] - b[0]) * t, b[1] + (c[1] - b[1]) * t]);
      }
    }
    // Railings: a thicker line on that side.
    const rail = s.rail ?? "none";
    if (rail === "left" || rail === "both") L(a, d, { class: "rail" });
    if (rail === "right" || rail === "both") L(b, c, { class: "rail" });
  }
  // The walking line with an arrow at the top.
  const line = lay.flatMap((s) => (s.kind === "landing" ? [s.start, s.centre] : [s.start])).map((q) => [p.x + q[0], p.y + q[1]]);
  const last = lay[lay.length - 1];
  if (last) line.push([p.x + last.end[0], p.y + last.end[1]]);
  if (line.length > 1) {
    g.append(el("polyline", { points: line.map(P).join(" "), class: "walk" }));
    const e = line[line.length - 1];
    const u = last.u;
    const r = last.r;
    const k = Math.min(0.15, last.width / 4);
    L(e, [e[0] - u[0] * k * 1.5 + r[0] * k, e[1] - u[1] * k * 1.5 + r[1] * k], { class: "walk" });
    L(e, [e[0] - u[0] * k * 1.5 - r[0] * k, e[1] - u[1] * k * 1.5 - r[1] * k], { class: "walk" });
    g.append(el("circle", { cx: line[0][0] * S, cy: line[0][1] * S, r: 6, class: "walk-start" }));
  }
  return g;
}

/** 3D solids of a staircase: [corners (4 plan points), z bottom, z top at
 * start, z top at end, colour] – prisms with a level or a sloped top. */
export function stairSolids(p, rise) {
  const out = [];
  const wood = COLORS.wood;
  const metal = COLORS.dark;
  const lerp = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
  for (const s of stairLayout(p, rise)) {
    const [a, b, c, d] = s.pts;
    const closed = s.below !== "open";
    if (s.kind === "landing") {
      out.push([s.pts, closed ? 0 : Math.max(0, s.z0 - 0.16), s.z0, s.z0, wood]);
    } else {
      const n = Math.max(1, Math.round(Math.abs(s.z1 - s.z0) / RISER));
      for (let k = 0; k < n; k++) {
        const t0 = k / n;
        const t1 = (k + 1) / n;
        const top = s.z0 + ((s.z1 - s.z0) * (k + 1)) / n;
        const q = [lerp(a, d, t0), lerp(b, c, t0), lerp(b, c, t1), lerp(a, d, t1)];
        out.push([q, closed ? 0 : Math.max(0, top - 0.05), top, top, wood]);
      }
      if (!closed) {
        // Two stringers under the treads.
        const sw = Math.min(0.06, s.width / 8);
        for (const [e0, e1, sgn] of [[a, d, 1], [b, c, -1]]) {
          const i0 = [e0[0] + s.r[0] * sw * sgn, e0[1] + s.r[1] * sw * sgn];
          const i1 = [e1[0] + s.r[0] * sw * sgn, e1[1] + s.r[1] * sw * sgn];
          out.push([[e0, i0, i1, e1], null, s.z0, s.z1, wood, 0.3]);
        }
      }
    }
    // Railing: posts at both ends and a rail 0.9 m above the treads.
    const rail = s.rail ?? "none";
    const sides = rail === "both" ? [[a, d], [b, c]] : rail === "left" ? [[a, d]] : rail === "right" ? [[b, c]] : [];
    for (const [e0, e1] of sides) {
      const inw = (q, k) => [q[0] + (e0 === a ? s.r[0] : -s.r[0]) * k, q[1] + (e0 === a ? s.r[1] : -s.r[1]) * k];
      const r0 = inw(e0, 0.03);
      const r1 = inw(e1, 0.03);
      const bar = (q0, q1, z0, z1, h) => {
        const w0 = inw(q0, 0.04);
        const w1 = inw(q1, 0.04);
        out.push([[q0, w0, w1, q1], null, z0 + h, z1 + h, metal, 0.04]);
      };
      bar(r0, r1, s.z0, s.z1, 0.9);
      const steps = s.kind === "flight" ? Math.max(1, Math.round(Math.abs(s.z1 - s.z0) / RISER)) : Math.max(1, Math.round(s.len / 0.3));
      for (let k = 0; k <= steps; k++) {
        const t = k / steps;
        const q = lerp(r0, r1, Math.min(0.98, Math.max(0.02, t)));
        const z = s.z0 + (s.z1 - s.z0) * t;
        out.push([[q, inw(q, 0.025), [q[0] + s.u[0] * 0.025 + (inw(q, 0.025)[0] - q[0]), q[1] + s.u[1] * 0.025 + (inw(q, 0.025)[1] - q[1])], [q[0] + s.u[0] * 0.025, q[1] + s.u[1] * 0.025]], z, z + 0.9, z + 0.9, metal]);
      }
    }
  }
  return out;
}

/** Plan boxes over which the ceiling above is open (the stairwell). */
export function stairHoles(p, rise) {
  return stairLayout(p, rise).filter((s) => s.above !== "closed").map((s) => {
    const xs = s.pts.map((q) => q[0]);
    const ys = s.pts.map((q) => q[1]);
    return [Math.min(...xs), Math.min(...ys), Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys)];
  });
}
