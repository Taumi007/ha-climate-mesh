// 3D view of the floor plan (WebGL, no library): floors stacked, walls with
// their windows and doors, rooms coloured like the 2D plan, an optional
// gable roof and the heat flow as moving dots. Drag turns, wheel or two
// fingers zoom. Everything comes from the heat-load data.
import { box, heatFlows, LOSS_SPAN, openings, spaceOpenings, TEMP_SPAN } from "./plan.js";
import { dots, paths } from "./particles.js";
import { boxes, COLORS, stairHoles, stairSolids } from "./furniture.js";

export const SLAB = 0.25; // m between two floors
const COLD = [0.137, 0.439, 0.804];
const HOT = [0.925, 0.275, 0.278];
const MID = [0.6, 0.6, 0.58];
const M = {
  wall: [0.95, 0.91, 0.82, 1],
  floor: [0.74, 0.64, 0.49, 1],
  space: [0.55, 0.55, 0.53, 1],
  glass: [0.3, 0.66, 0.9, 0.45],
  door: [0.54, 0.38, 0.22, 1],
  roof: [0.72, 0.4, 0.27, 1],
  under: [0.36, 0.23, 0.15, 1],
  slab: [0.82, 0.8, 0.76, 1],
  grass: [0.45, 0.66, 0.33, 1],
  earth: [0.47, 0.36, 0.25, 1],
};
const MEADOW = 4; // m of meadow around the house

// Ground level outside, as a height above the lowest floor's floor: the
// house's terrain if set; else the top of the lowest floor when its walls
// lie against the ground (a cellar), else that floor.
export function terrain(levels, set) {
  if (typeof set === "number") return (levels[0]?.z ?? 0) + set;
  let z = levels[0]?.z ?? 0;
  for (const l of levels) {
    const buried = l.rooms.some((r) => (r.elements ?? []).some((e) => e.adjacent === "ground" && e.kind === "wall"));
    if (!buried) break;
    z = l.z + l.room;
  }
  return z;
}

const lerp = (a, b, s) => a.map((v, i) => v + (b[i] - v) * s);

// Room colour like plan.fillFor, as RGB for WebGL.
function rgbFor(mode, r) {
  if (mode === "temp" && r.temp !== null && r.temp !== undefined && r.design) {
    const dev = (r.temp - r.design) / TEMP_SPAN;
    return lerp(MID, dev < 0 ? COLD : HOT, Math.min(1, Math.abs(dev)));
  }
  if (mode === "pressure" && r.pressure?.pa !== null && r.pressure?.pa !== undefined) {
    const dev = r.pressure.pa / 10;
    return lerp(MID, dev < 0 ? COLD : HOT, Math.min(1, Math.abs(dev)));
  }
  if (mode === "loss" && r.result?.total !== undefined && r.area) {
    return lerp(MID, HOT, Math.min(1, Math.max(0, r.result.total / r.area) / LOSS_SPAN));
  }
  return MID;
}

const inR = (x, y, q) => x > q[0] && x < q[0] + q[2] && y > q[1] && y < q[1] + q[3];
const uniq = (a) => [...new Set(a.map((v) => +v.toFixed(3)))].sort((p, q) => p - q);

// Floors bottom up with their base height, room height and wall height.
export function stack(floors, rooms) {
  let z = 0;
  return floors.map((f) => {
    const on = rooms.filter((r) => r.layout?.floor === f.id && r.layout.rects?.length);
    const hs = [...on.map((r) => r.height || 2.5), ...(f.spaces ?? []).map((s) => s.height ?? 0)].filter((v) => v > 0);
    const room = hs.length ? Math.max(...hs) : f.height ?? 2.5;
    const out = { floor: f, rooms: on, z, room, wall: f.height ?? room };
    z += room + SLAB;
    return out;
  });
}

// The rectangles less the holes (grid cells, joined along x).
function minus(rects, holes) {
  if (!holes.length) return rects;
  const out = [];
  for (const q of rects) {
    const hs = holes.filter((h) => h[0] < q[0] + q[2] && h[0] + h[2] > q[0] && h[1] < q[1] + q[3] && h[1] + h[3] > q[1]);
    if (!hs.length) { out.push(q); continue; }
    const clip = (v, a, b) => Math.min(b, Math.max(a, v));
    const X = uniq([q[0], q[0] + q[2], ...hs.flatMap((h) => [clip(h[0], q[0], q[0] + q[2]), clip(h[0] + h[2], q[0], q[0] + q[2])])]);
    const Y = uniq([q[1], q[1] + q[3], ...hs.flatMap((h) => [clip(h[1], q[1], q[1] + q[3]), clip(h[1] + h[3], q[1], q[1] + q[3])])]);
    for (let j = 0; j < Y.length - 1; j++) {
      let run = null;
      for (let i = 0; i < X.length - 1; i++) {
        const cx = (X[i] + X[i + 1]) / 2;
        const cy = (Y[j] + Y[j + 1]) / 2;
        const hole = hs.some((h) => inR(cx, cy, h));
        if (!hole) { if (run) run[2] = X[i + 1] - run[0]; else run = [X[i], Y[j], X[i + 1] - X[i], Y[j + 1] - Y[j]]; }
        if (hole || i === X.length - 2) { if (run) out.push(run); run = null; }
      }
    }
  }
  return out;
}

function build(o) {
  const solid = [];
  const clear = [];
  const quad = (a, b, c, d, n, m) => {
    const t = m[3] < 1 ? clear : solid;
    for (const v of [a, b, c, a, c, d]) t.push(...v, ...n, ...m);
  };
  // q = [x, y, w, d] on the plan; z up. World: [x, z, y].
  const cube = (q, z, h, m) => {
    if (h <= 0.001 || q[2] <= 0 || q[3] <= 0) return;
    const [x, y] = q;
    const X = x + q[2];
    const Y = y + q[3];
    const Z = z + h;
    quad([x, Z, y], [X, Z, y], [X, Z, Y], [x, Z, Y], [0, 1, 0], m);
    quad([x, z, y], [X, z, y], [X, z, Y], [x, z, Y], [0, -1, 0], m);
    quad([x, z, y], [X, z, y], [X, Z, y], [x, Z, y], [0, 0, -1], m);
    quad([x, z, Y], [X, z, Y], [X, Z, Y], [x, Z, Y], [0, 0, 1], m);
    quad([x, z, y], [x, z, Y], [x, Z, Y], [x, Z, y], [-1, 0, 0], m);
    quad([X, z, y], [X, z, Y], [X, Z, Y], [X, Z, y], [1, 0, 0], m);
  };
  // A prism over four plan corners (a, b, c, d in turn) from ``zb`` up to a
  // top that runs from ``t0`` (edge a–b) to ``t1`` (edge d–c); with ``zb``
  // null the bottom follows the top ``thick`` lower (a sloped board).
  const prism = (pts, zb, t0, t1, m, thick = 0.05) => {
    const [a, b, c, d] = pts;
    const top = [[a, t0], [b, t0], [c, t1], [d, t1]].map(([q, z]) => [q[0], z, q[1]]);
    const bot = zb === null ? [[a, t0], [b, t0], [c, t1], [d, t1]].map(([q, z]) => [q[0], z - thick, q[1]])
      : [a, b, c, d].map((q) => [q[0], zb, q[1]]);
    if (zb !== null && Math.max(t0, t1) - zb <= 0.001) return;
    const all8 = [...top, ...bot];
    const mid = [0, 1, 2].map((k) => all8.reduce((t, q) => t + q[k], 0) / 8);
    // Outward normal of a face (away from the middle of the prism).
    const face = (q) => {
      const u = [0, 1, 2].map((k) => q[2][k] - q[0][k]);
      const v = [0, 1, 2].map((k) => q[3][k] - q[1][k]);
      let n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
      const l = Math.hypot(...n);
      if (l < 1e-9) return;
      n = n.map((x) => x / l);
      const fc = [0, 1, 2].map((k) => (q[0][k] + q[1][k] + q[2][k] + q[3][k]) / 4 - mid[k]);
      if (n[0] * fc[0] + n[1] * fc[1] + n[2] * fc[2] < 0) n = n.map((x) => -x);
      quad(q[0], q[1], q[2], q[3], n, m);
    };
    face(top);
    face(bot);
    for (let i = 0; i < 4; i++) {
      const j = (i + 1) % 4;
      face([bot[i], bot[j], top[j], top[i]]);
    }
  };
  const levels = stack(o.floors, o.rooms);
  const shown = levels.filter((l) => (!o.only || l.floor.id === o.only) && (l.rooms.length || l.floor.spaces?.length));
  const flows = [];
  const labels = [];
  const all = [];
  const feet = [];
  shown.forEach((l, li) => {
    const f = l.floor;
    const wall = f.wall ?? 0.3;
    const spaces = f.spaces ?? [];
    const inner = [...l.rooms.flatMap((r) => r.layout.rects), ...spaces.flatMap((s) => s.rects)];
    all.push(...inner);
    const outer = inner.map((q) => [q[0] - wall, q[1] - wall, q[2] + 2 * wall, q[3] + 2 * wall]);
    // With a floor above, the walls reach its slab (no gap under the ceiling).
    const above = !o.only && li < shown.length - 1;
    const H = above ? Math.max(l.wall, l.room) : l.wall;
    // The slab between this floor and the one below: under the whole outline.
    if (o.slabs && !o.only && li > 0) {
      // Open over the stairs coming up from the floor below.
      const lower = shown[li - 1];
      const holes = (lower.floor.furniture ?? []).filter((p) => p.type === "stairs")
        .flatMap((p) => stairHoles(p, p.h ?? lower.room + SLAB));
      for (const q of minus(outer, holes)) cube(q, l.z - SLAB, SLAB - 0.04, M.slab);
    }
    // And over the top floor when no roof covers it.
    if (o.slabs && !o.only && li === shown.length - 1 && !(o.roof && o.showRoof)) for (const q of outer) cube(q, l.z + H, SLAB - 0.04, M.slab);
    feet.push({ z: l.z, top: l.z + H, outer });
    const ops = [...l.rooms.flatMap((r) => openings(r, wall)), ...spaces.flatMap((s) => spaceOpenings(s, wall))].map((p) => {
      const hgt = p.el.height ?? (p.el.kind === "door" ? 2 : 1.2);
      if (p.el.kind === "door") return { b: p.b, kind: p.el.glass ? "window" : "door", s: 0, t: Math.min(H, hgt) };
      const top = Math.min(H - 0.15, 0.9 + hgt);
      return { b: p.b, kind: "window", s: Math.max(0, top - hgt), t: Math.max(top, 0.1) };
    });
    // Walls: every cell of the grid inside the grown outline and outside all rooms.
    const X = uniq([...outer, ...inner, ...ops.map((p) => p.b)].flatMap((q) => [q[0], q[0] + q[2]]));
    const Y = uniq([...outer, ...inner, ...ops.map((p) => p.b)].flatMap((q) => [q[1], q[1] + q[3]]));
    // Runs along x per row, then the same run over the following rows joined
    // (fewer seams on long walls).
    let open = new Map();
    const flush = (keep) => {
      for (const [k, r] of open) if (!keep.has(k)) cube([r.x, r.y, r.e - r.x, r.Y - r.y], l.z, H, M.wall);
      open = new Map([...open].filter(([k]) => keep.has(k)));
    };
    for (let j = 0; j < Y.length - 1; j++) {
      const runs = [];
      let run = null;
      const end = () => {
        if (run) runs.push(run);
        run = null;
      };
      for (let i = 0; i < X.length - 1; i++) {
        const cx = (X[i] + X[i + 1]) / 2;
        const cy = (Y[j] + Y[j + 1]) / 2;
        if (!outer.some((q) => inR(cx, cy, q)) || inner.some((q) => inR(cx, cy, q))) {
          end();
          continue;
        }
        const p = ops.find((p) => inR(cx, cy, p.b));
        if (p) {
          end();
          const q = [X[i], Y[j], X[i + 1] - X[i], Y[j + 1] - Y[j]];
          cube(q, l.z, p.s, M.wall);
          cube(q, l.z + p.t, H - p.t, M.wall);
        } else {
          run ??= { x: X[i] };
          run.e = X[i + 1];
        }
      }
      end();
      const keep = new Set();
      for (const r of runs) {
        const k = `${r.x}|${r.e}`;
        const prev = open.get(k);
        if (prev && Math.abs(prev.Y - Y[j]) < 1e-6) prev.Y = Y[j + 1];
        else {
          if (prev) cube([prev.x, prev.y, prev.e - prev.x, prev.Y - prev.y], l.z, H, M.wall);
          open.set(k, { x: r.x, e: r.e, y: Y[j], Y: Y[j + 1] });
        }
        keep.add(k);
      }
      flush(keep);
    }
    flush(new Set());
    // Glass and door leaves in the middle of the wall.
    for (const p of ops) {
      const b = [...p.b];
      if (b[2] <= b[3]) { b[0] += b[2] / 2 - 0.02; b[2] = 0.04; } else { b[1] += b[3] / 2 - 0.02; b[3] = 0.04; }
      cube(b, l.z + p.s, p.t - p.s, p.kind === "window" ? M.glass : M.door);
    }
    for (const s of spaces) for (const q of s.rects) cube(q, l.z - 0.04, 0.04, M.space);
    // Furniture as boxes; stairs climb to the floor above.
    if (o.furniture !== false) {
      for (const p of f.furniture ?? []) {
        if (p.type === "stairs") {
          const rise = p.h ?? (li < shown.length - 1 || o.only ? l.room + SLAB : l.room);
          for (const [pts, zb, t0, t1, col, th] of stairSolids(p, rise)) prism(pts, zb === null ? null : l.z + zb, l.z + t0, l.z + t1, col, th);
        } else for (const [q, z0, hh, col] of boxes(p)) cube(q, l.z + z0, Math.min(hh, H - z0), col);
      }
    }
    for (const r of l.rooms) {
      const c = rgbFor(o.mode, r);
      for (const q of r.layout.rects) {
        cube(q, l.z - 0.04, 0.04, [...c, 1]);
        if (o.mode !== "none") cube([q[0] + 0.01, q[1] + 0.01, q[2] - 0.02, q[3] - 0.02], l.z, Math.min(H, r.height || l.room) - 0.02, [...c, 0.14]);
      }
      if (o.only) {
        const big = r.layout.rects.reduce((a, q) => (Math.min(q[2], q[3] * 2.5) > Math.min(a[2], a[3] * 2.5) ? q : a));
        labels.push({ id: r.id, name: r.name, temp: r.temp, at: [big[0] + big[2] / 2, l.z + 0.06, big[1] + big[3] / 2] });
      }
    }
    if (o.particles) {
      for (const fl of heatFlows(f, o.rooms)) {
        if (fl.dir === "up" || fl.dir === "down") {
          // Through the ceiling or the floor (``at``), in the flow's direction.
          const z = fl.at === "down" ? l.z - SLAB / 2 : l.z + l.room + SLAB / 2;
          const [a, b] = [z - 0.6, z + 0.6];
          Object.assign(fl, fl.dir === "up" ? { z0: a, z1: b } : { z0: b, z1: a });
        }
        else fl.z = l.z + Math.min(H, l.room) * 0.5;
        flows.push(fl);
      }
    }
  });
  const top = shown.at(-1);
  const roof = o.roof;
  if (roof && o.showRoof && !o.only && top) {
    // Gable roof: u across the ridge, v along it.
    const ns = roof.axis === "NS";
    const P = (u, v, h) => (ns ? [u, h, v] : [v, h, u]);
    const ext = roof.rect ?? (() => {
      const b = box(all);
      const g = (top.floor.wall ?? 0.3) + roof.overhang;
      return [b[0] - g, b[1] - g, b[2] + 2 * g, b[3] + 2 * g];
    })();
    const [u0, u1, v0, v1] = ns ? [ext[0], ext[0] + ext[2], ext[1], ext[1] + ext[3]] : [ext[1], ext[1] + ext[3], ext[0], ext[0] + ext[2]];
    const tan = Math.tan((roof.pitch * Math.PI) / 180);
    const rh = (u) => top.z + roof.top - tan * Math.abs(u - roof.ridge);
    const T = 0.16;
    const k = Math.hypot(1, tan);
    const slope = (a, b) => {
      if (b - a <= 0.01) return;
      const s = a < roof.ridge ? -1 : 1;
      const n = ns ? [(s * tan) / k, 1 / k, 0] : [0, 1 / k, (s * tan) / k];
      quad(P(a, v0, rh(a)), P(b, v0, rh(b)), P(b, v1, rh(b)), P(a, v1, rh(a)), n, M.roof);
      quad(P(a, v0, rh(a) - T), P(b, v0, rh(b) - T), P(b, v1, rh(b) - T), P(a, v1, rh(a) - T), [0, -1, 0], M.under);
      for (const v of [v0, v1]) quad(P(a, v, rh(a) - T), P(b, v, rh(b) - T), P(b, v, rh(b)), P(a, v, rh(a)), [0, 0, 1], M.under);
      for (const u of [a, b]) if (Math.abs(u - roof.ridge) > 0.01) quad(P(u, v0, rh(u) - T), P(u, v1, rh(u) - T), P(u, v1, rh(u)), P(u, v0, rh(u)), ns ? [s, 0, 0] : [0, 0, s], M.under);
    };
    const r = Math.min(u1, Math.max(u0, roof.ridge));
    slope(u0, r);
    slope(r, u1);
    // Gable walls over the top floor's ends.
    const tb = box(top.rooms.flatMap((x) => x.layout.rects).concat((top.floor.spaces ?? []).flatMap((s) => s.rects)));
    const w = top.floor.wall ?? 0.3;
    const [a0, a1, e0, e1] = ns ? [tb[0] - w, tb[0] + tb[2] + w, tb[1] - w, tb[1] + tb[3] + w] : [tb[1] - w, tb[1] + tb[3] + w, tb[0] - w, tb[0] + tb[2] + w];
    const rr = Math.min(a1, Math.max(a0, roof.ridge));
    for (const v of [e0, e1]) {
      for (const [a, b] of [[a0, rr], [rr, a1]]) {
        if (b - a > 0.01) quad(P(a, v, top.z + top.wall), P(b, v, top.z + top.wall), P(b, v, Math.max(top.z + top.wall, rh(b) - T)), P(a, v, Math.max(top.z + top.wall, rh(a) - T)), ns ? [0, 0, v === e0 ? -1 : 1] : [v === e0 ? -1 : 1, 0, 0], M.wall);
      }
    }
  }
  // Meadow at ground level around the house, cut out where the house
  // stands in it; brown earth on its edge down to the lowest floor.
  const gz = terrain(levels, o.terrain);
  const cut = feet.filter((f) => f.z < gz + 0.01 && f.top > gz - 0.3).flatMap((f) => f.outer);
  if (all.length && (cut.length || !o.only)) {
    const hb = box(all);
    const ext = [hb[0] - MEADOW, hb[1] - MEADOW, hb[2] + 2 * MEADOW, hb[3] + 2 * MEADOW];
    const X = uniq([ext, ...cut].flatMap((q) => [q[0], q[0] + q[2]])).filter((v) => v >= ext[0] && v <= ext[0] + ext[2]);
    const Y = uniq([ext, ...cut].flatMap((q) => [q[1], q[1] + q[3]])).filter((v) => v >= ext[1] && v <= ext[1] + ext[3]);
    const z = gz - 0.05; // just under the floor of a room at ground level
    for (let i = 0; i < X.length - 1; i++) {
      for (let j = 0; j < Y.length - 1; j++) {
        if (cut.some((q) => inR((X[i] + X[i + 1]) / 2, (Y[j] + Y[j + 1]) / 2, q))) continue;
        quad([X[i], z, Y[j]], [X[i + 1], z, Y[j]], [X[i + 1], z, Y[j + 1]], [X[i], z, Y[j + 1]], [0, 1, 0], M.grass);
      }
    }
    const d = Math.max(0.3, gz - (shown[0]?.z ?? 0) + 0.3);
    const [x0, y0, x1, y1] = [ext[0], ext[1], ext[0] + ext[2], ext[1] + ext[3]];
    quad([x0, z - d, y0], [x1, z - d, y0], [x1, z, y0], [x0, z, y0], [0, 0, -1], M.earth);
    quad([x0, z - d, y1], [x1, z - d, y1], [x1, z, y1], [x0, z, y1], [0, 0, 1], M.earth);
    quad([x0, z - d, y0], [x0, z - d, y1], [x0, z, y1], [x0, z, y0], [-1, 0, 0], M.earth);
    quad([x1, z - d, y0], [x1, z - d, y1], [x1, z, y1], [x1, z, y0], [1, 0, 0], M.earth);
  }
  const b = all.length ? box(all) : [0, 0, 10, 10];
  const lo = shown[0]?.z ?? 0;
  const hi = top ? top.z + top.room : 3;
  return {
    data: new Float32Array(solid.concat(clear)),
    solid: solid.length / 10,
    clear: clear.length / 10,
    paths: paths(flows),
    labels,
    centre: [b[0] + b[2] / 2, (lo + hi) / 2, b[1] + b[3] / 2],
    radius: Math.max(3, Math.hypot(b[2], b[3], hi - lo) / 2),
  };
}

const VERT = "attribute vec3 p,n;attribute vec4 c;uniform mat4 m;varying vec4 v;void main(){gl_Position=m*vec4(p,1.);float l=.62+.38*max(0.,dot(n,normalize(vec3(.35,.8,.5))))-(n.x<0.?.08:0.);v=vec4(c.rgb*l*.82,c.a);}";
const FRAG = "precision mediump float;varying vec4 v;void main(){gl_FragColor=v;}";
const PVERT = "attribute vec4 p;uniform mat4 m;uniform float s;varying float a;void main(){gl_Position=m*vec4(p.xyz,1.);gl_PointSize=s;a=p.w;}";
const PFRAG = "precision mediump float;varying float a;void main(){vec2 d=gl_PointCoord-.5;float r=length(d);if(r>.5)discard;gl_FragColor=vec4(1.,.55,.18,a*(1.-r*1.6));}";

/**
 * Draws into ``host`` (a positioned element). opts: { floors, rooms (with
 * height), roof, mode, particles, only (floor id or null: whole house),
 * showRoof, slabs (ceilings between floors), terrain (m, see terrain()), fmtT }. Returns { update(opts), stop() } or null without WebGL.
 */
export function create3D(host, opts, cam = { a: 0.7, e: 0.75, d: 1 }) {
  const canvas = document.createElement("canvas");
  canvas.className = "h3-canvas";
  const tags = document.createElement("div");
  tags.className = "h3-tags";
  const gl = canvas.getContext("webgl", { antialias: true, alpha: true, premultipliedAlpha: false });
  if (!gl) return null;
  host.replaceChildren(canvas, tags);
  const sh = (t, c) => {
    const s = gl.createShader(t);
    gl.shaderSource(s, c);
    gl.compileShader(s);
    return s;
  };
  const prog = (v, f) => {
    const p = gl.createProgram();
    gl.attachShader(p, sh(gl.VERTEX_SHADER, v));
    gl.attachShader(p, sh(gl.FRAGMENT_SHADER, f));
    gl.linkProgram(p);
    return p;
  };
  const pr = prog(VERT, FRAG);
  const pp = prog(PVERT, PFRAG);
  const buf = gl.createBuffer();
  const pbuf = gl.createBuffer();
  gl.enable(gl.DEPTH_TEST);
  gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
  let g = null;
  let o = opts;
  let tagEls = [];
  const setGeometry = () => {
    g = build(o);
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, g.data, gl.STATIC_DRAW);
    tagEls = g.labels.map((l) => {
      const el = document.createElement("div");
      el.className = "h3-tag";
      const n = document.createElement("b");
      n.textContent = l.name;
      el.append(n);
      if (l.temp !== null && l.temp !== undefined) el.append(document.createElement("br"), o.fmtT(l.temp));
      return el;
    });
    tags.replaceChildren(...tagEls);
  };
  setGeometry();
  let matrix = null;
  let lastScale = 0.01; // world metres per screen pixel at the target
  const draw = (now) => {
    const ratio = Math.min(2, window.devicePixelRatio || 1);
    const w = (canvas.width = Math.max(1, host.clientWidth * ratio));
    const h = (canvas.height = Math.max(1, host.clientHeight * ratio));
    const as = w / h;
    const d = g.radius * 3.1 * cam.d * Math.max(1, 1 / as);
    const se = Math.sin(cam.e);
    const ce = Math.cos(cam.e);
    const sa = Math.sin(cam.a);
    const ca = Math.cos(cam.a);
    const B = [-ce * sa, se, ce * ca];
    const Xv = [ca, 0, sa];
    const U = [se * sa, ce, -se * ca];
    // Panned target: along the screen's right (Xv) and up (U) vectors.
    const px = cam.px ?? 0;
    const py = cam.py ?? 0;
    const T = [0, 1, 2].map((i) => g.centre[i] + Xv[i] * px + U[i] * py);
    lastScale = (2 * d) / (2.75 * Math.max(1, host.clientHeight));
    const E = [T[0] + d * B[0], T[1] + d * B[1], T[2] + d * B[2]];
    const dt = (a) => -(a[0] * E[0] + a[1] * E[1] + a[2] * E[2]);
    const f = 2.75;
    const near = 0.5;
    const far = 300;
    const A = (far + near) / (near - far);
    const C = (2 * far * near) / (near - far);
    const V = [Xv, U, B].map((a) => [...a, dt(a)]);
    const m = [];
    for (let c = 0; c < 4; c++) m.push((V[0][c] * f) / as, V[1][c] * f, V[2][c] * A + (c === 3 ? C : 0), -V[2][c]);
    matrix = new Float32Array(m);
    gl.viewport(0, 0, w, h);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.useProgram(pr);
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    for (const [n, size, off] of [["p", 3, 0], ["n", 3, 12], ["c", 4, 24]]) {
      const l = gl.getAttribLocation(pr, n);
      gl.enableVertexAttribArray(l);
      gl.vertexAttribPointer(l, size, gl.FLOAT, false, 40, off);
    }
    gl.uniformMatrix4fv(gl.getUniformLocation(pr, "m"), false, matrix);
    gl.disable(gl.BLEND);
    gl.depthMask(true);
    gl.drawArrays(gl.TRIANGLES, 0, g.solid);
    gl.enable(gl.BLEND);
    gl.depthMask(false);
    gl.drawArrays(gl.TRIANGLES, g.solid, g.clear);
    for (const n of ["n", "c"]) gl.disableVertexAttribArray(gl.getAttribLocation(pr, n));
    if (o.particles && g.paths.length) {
      const ds = dots(g.paths, (now ?? performance.now()) / 1000);
      const arr = new Float32Array(ds.length * 4);
      ds.forEach((p, i) => arr.set([p[0], p[2], p[1], p[3]], i * 4));
      gl.useProgram(pp);
      gl.bindBuffer(gl.ARRAY_BUFFER, pbuf);
      gl.bufferData(gl.ARRAY_BUFFER, arr, gl.DYNAMIC_DRAW);
      const l = gl.getAttribLocation(pp, "p");
      gl.enableVertexAttribArray(l);
      gl.vertexAttribPointer(l, 4, gl.FLOAT, false, 16, 0);
      gl.uniformMatrix4fv(gl.getUniformLocation(pp, "m"), false, matrix);
      gl.uniform1f(gl.getUniformLocation(pp, "s"), 7 * ratio);
      gl.drawArrays(gl.POINTS, 0, ds.length);
    }
    gl.depthMask(true);
    // Room names over their floor.
    g.labels.forEach((l, i) => {
      const P = [l.at[0], l.at[1], l.at[2], 1];
      const clip = [0, 1, 2, 3].map((r) => P.reduce((s, v, c) => s + matrix[c * 4 + r] * v, 0));
      const el = tagEls[i];
      if (clip[3] <= 0) { el.hidden = true; return; }
      el.hidden = false;
      el.style.left = `${((clip[0] / clip[3] + 1) / 2) * host.clientWidth}px`;
      el.style.top = `${((1 - clip[1] / clip[3]) / 2) * host.clientHeight}px`;
    });
  };
  let raf = 0;
  let alive = true;
  const loop = (now) => {
    raf = 0;
    if (!alive) return;
    if (!host.isConnected) return stop();
    draw(now);
    if (o.particles && g.paths.length && !document.hidden) raf = requestAnimationFrame(loop);
  };
  const render = () => { if (!raf) raf = requestAnimationFrame(loop); };
  const wake = () => !document.hidden && render();
  document.addEventListener("visibilitychange", wake);
  // Turn by dragging; move with the right or middle button, Shift+drag or
  // two fingers (which also zoom); wheel zooms; double click centres again.
  const ps = new Map();
  let pd = 0;
  let mid = null;
  let panning = false;
  const pan = (dx, dy) => {
    cam.px = (cam.px ?? 0) - dx * lastScale;
    cam.py = (cam.py ?? 0) + dy * lastScale;
  };
  canvas.oncontextmenu = (e) => e.preventDefault();
  canvas.onpointerdown = (e) => {
    ps.set(e.pointerId, [e.clientX, e.clientY]);
    canvas.setPointerCapture(e.pointerId);
    pd = 0;
    mid = null;
    panning = e.button === 1 || e.button === 2 || e.shiftKey;
  };
  canvas.onpointerup = canvas.onpointercancel = (e) => { ps.delete(e.pointerId); pd = 0; mid = null; };
  canvas.onpointermove = (e) => {
    const p = ps.get(e.pointerId);
    if (!p) return;
    if (ps.size === 1) {
      if (panning) pan(e.clientX - p[0], e.clientY - p[1]);
      else {
        cam.a += (e.clientX - p[0]) * 0.008;
        cam.e = Math.min(1.5, Math.max(0.05, cam.e + (e.clientY - p[1]) * 0.006));
      }
    }
    ps.set(e.pointerId, [e.clientX, e.clientY]);
    if (ps.size === 2) {
      const [a, b] = [...ps.values()];
      const dd = Math.hypot(a[0] - b[0], a[1] - b[1]);
      const c = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
      if (pd) cam.d = Math.min(3, Math.max(0.15, (cam.d * pd) / dd));
      if (mid) pan(c[0] - mid[0], c[1] - mid[1]);
      pd = dd;
      mid = c;
    }
    render();
  };
  canvas.ondblclick = () => { cam.px = 0; cam.py = 0; cam.d = 1; render(); };
  canvas.onwheel = (e) => { e.preventDefault(); cam.d = Math.min(3, Math.max(0.15, cam.d * (1 + e.deltaY * 0.001))); render(); };
  const ro = new ResizeObserver(render);
  ro.observe(host);
  render();
  function stop() {
    if (!alive) return;
    alive = false;
    if (raf) cancelAnimationFrame(raf);
    ro.disconnect();
    document.removeEventListener("visibilitychange", wake);
    gl.getExtension("WEBGL_lose_context")?.loseContext();
  }
  return {
    cam,
    update(next) {
      o = next;
      setGeometry();
      render();
    },
    stop,
  };
}
