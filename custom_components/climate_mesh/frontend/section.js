// Vertical section through every floor, like a slice of an MRI: the plane
// runs along one axis at ``pos`` and a slider moves it through the house.
// Rooms the plane cuts are bands of their height, coloured like the plan;
// walls, ceilings, the windows and doors it cuts and the roof's profile
// are drawn, with the heat flowing sideways and up or down.
import { SLAB, stack } from "./house3d.js";
import { arrow, box, fillFor, heatFlows, openings, spaceOpenings } from "./plan.js";
import { svg } from "./util.js";

const S = 100; // SVG units per metre
const ROOF = 0.16;

// ``cut`` "y": plane y = pos, seen from the south (x to the right);
// "x": plane x = pos, seen from the west (north to the left).
const along = (cut, q) => (cut === "y" ? [q[0], q[0] + q[2]] : [q[1], q[1] + q[3]]);
const across = (cut, q) => (cut === "y" ? [q[1], q[1] + q[3]] : [q[0], q[0] + q[2]]);
const hits = (cut, q, pos) => {
  const [a, b] = across(cut, q);
  return pos > a + 1e-6 && pos < b - 1e-6;
};

// Union of intervals, sorted.
function merge(list) {
  const out = [];
  for (const [a, b] of [...list].sort((p, q) => p[0] - q[0])) {
    const last = out.at(-1);
    if (last && a <= last[1] + 1e-6) last[1] = Math.max(last[1], b);
    else out.push([a, b]);
  }
  return out;
}

// Parts of ``outer`` not covered by ``inner``.
function minus(outer, inner) {
  const out = [];
  for (const [a, b] of outer) {
    let x = a;
    for (const [c, d] of inner) {
      if (d <= x || c >= b) continue;
      if (c > x) out.push([x, c]);
      x = Math.max(x, d);
    }
    if (x < b) out.push([x, b]);
  }
  return out.filter(([a, b]) => b - a > 0.005);
}

// Where the slider can go: the plan's extent across the plane.
export function cutRange(floors, rooms, cut) {
  const all = [...rooms.flatMap((r) => r.layout?.rects ?? []), ...floors.flatMap((f) => (f.spaces ?? []).flatMap((s) => s.rects))];
  if (!all.length) return null;
  const b = box(all);
  return cut === "y" ? [b[1], b[1] + b[3]] : [b[0], b[0] + b[2]];
}

const band = (x0, x1, z0, z1, attrs) => svg("rect", { x: x0 * S, y: -z1 * S, width: (x1 - x0) * S, height: (z1 - z0) * S, ...attrs });
const label = (x, z, size, str, cls) => {
  const el = svg("text", { x: x * S, y: -z * S, "font-size": size, class: cls });
  el.textContent = str;
  return el;
};

/**
 * opts: { floors, rooms (planRooms with height), roof, cut "x"|"y", pos,
 *   mode, flow, highlight, onRoom(id), fmtW, fmtT }. Returns the SVG with
 * ``flows`` (for particles.animatePlan: x along, y = −height) or null.
 */
export function drawSection(o) {
  const { cut, pos, mode, fmtW, fmtT } = o;
  const levels = stack(o.floors, o.rooms).filter((l) => l.rooms.length || l.floor.spaces?.length);
  if (!levels.length) return null;
  const root = svg("svg", { class: "pl-svg sc-svg", role: "img" });
  const walls = svg("g");
  const fills = svg("g");
  const top = svg("g");
  const flows = [];
  const labels = [];
  let lo = Infinity;
  let hi = -Infinity;
  let zTop = 0;
  for (const l of levels) {
    const f = l.floor;
    const wall = f.wall ?? 0.3;
    const spaces = f.spaces ?? [];
    const cutRooms = l.rooms.map((r) => ({ r, parts: merge(r.layout.rects.filter((q) => hits(cut, q, pos)).map((q) => along(cut, q))) })).filter((c) => c.parts.length);
    const cutSpaces = spaces.map((s) => ({ s, parts: merge(s.rects.filter((q) => hits(cut, q, pos)).map((q) => along(cut, q))) })).filter((c) => c.parts.length);
    const inner = merge([...cutRooms.flatMap((c) => c.parts), ...cutSpaces.flatMap((c) => c.parts)]);
    const grown = [...l.rooms.flatMap((r) => r.layout.rects), ...spaces.flatMap((s) => s.rects)]
      .map((q) => [q[0] - wall, q[1] - wall, q[2] + 2 * wall, q[3] + 2 * wall]);
    const outer = merge(grown.filter((q) => hits(cut, q, pos)).map((q) => along(cut, q)));
    zTop = Math.max(zTop, l.z + l.room);
    if (!outer.length) continue;
    lo = Math.min(lo, outer[0][0]);
    hi = Math.max(hi, outer.at(-1)[1]);
    // Floor slab under this storey.
    for (const [a, b] of outer) walls.append(band(a, b, l.z - SLAB, l.z, { class: "sc-slab" }));
    // Walls: the outline's parts between and beside the rooms; between two
    // rooms as high as the higher one, at the ends the storey's wall height.
    const heightAt = (x) => {
      const c = cutRooms.find((c) => c.parts.some(([a, b]) => x >= a - 0.6 && x <= b + 0.6));
      return c ? c.r.height || l.room : l.room;
    };
    for (const [a, b] of minus(outer, inner)) {
      const left = inner.some(([, d]) => Math.abs(d - a) < 0.01);
      const right = inner.some(([c]) => Math.abs(c - b) < 0.01);
      const hgt = left && right ? Math.max(heightAt(a - 0.05), heightAt(b + 0.05)) : l.wall;
      walls.append(band(a, b, l.z, l.z + hgt, { class: "pl-wall" }));
    }
    // The ceiling over the storey where nothing (roof, next floor) closes it.
    for (const c of cutSpaces) for (const [a, b] of c.parts) fills.append(band(a, b, l.z, l.z + (c.s.height ?? l.room), { class: "pl-space" }));
    for (const c of cutRooms) {
      const r = c.r;
      const hgt = r.height || l.room;
      const fill = fillFor(mode, { temp: r.temp, design: r.design, loss: r.result?.total, area: r.area, pressure: r.pressure });
      const g = svg("g", { class: `pl-room ${r.id === o.highlight ? "on" : ""}`, tabindex: o.onRoom ? 0 : undefined, role: o.onRoom ? "button" : undefined });
      const title = svg("title");
      title.textContent = [r.name, r.temp !== null && r.temp !== undefined ? fmtT(r.temp) : null, r.result ? fmtW(r.result.total) : null].filter(Boolean).join(" · ");
      g.append(title);
      for (const [a, b] of c.parts) g.append(band(a, b, l.z, l.z + hgt, { style: `fill:${fill};stroke:${fill}` }));
      if (o.onRoom) {
        g.addEventListener("click", () => o.onRoom(r.id));
        g.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); o.onRoom(r.id); } });
      }
      fills.append(g);
      const [a, b] = c.parts.reduce((p, q) => (q[1] - q[0] > p[1] - p[0] ? q : p));
      const size = Math.min(22, ((b - a) * S) / (r.name.length * 0.58));
      if (size >= 9) {
        labels.push(label((a + b) / 2, l.z + hgt / 2 + 0.06, size, r.name, "pl-t b"));
        if (r.temp !== null && r.temp !== undefined) labels.push(label((a + b) / 2, l.z + hgt / 2 - 0.2, Math.min(18, size), fmtT(r.temp), "pl-t"));
      }
    }
    // Windows and doors the plane cuts (in the walls running across it).
    const ops = [...l.rooms.flatMap((r) => openings(r, wall)), ...spaces.flatMap((s) => spaceOpenings(s, wall))];
    for (const p of ops) {
      if (!hits(cut, p.b, pos)) continue;
      const [a, b] = along(cut, p.b);
      const hgt = p.el.height ?? (p.el.kind === "door" ? 2 : 1.2);
      const H = l.wall;
      const s0 = p.el.kind === "door" ? 0 : Math.max(0, Math.min(H - 0.15, 0.9 + hgt) - hgt);
      top.append(band(a, b, l.z + s0, l.z + Math.min(H, s0 + hgt), { class: `pl-op ${p.el.glass ? "window" : p.el.kind}` }));
    }
    // Heat: sideways through the walls in the plane, up and down.
    if (o.flow) {
      const cutIds = new Set(cutRooms.map((c) => c.r.id));
      const sideways = cut === "y" ? { E: "E", W: "W" } : { N: "W", S: "E" };
      // Several flows through the same slab of a room become one arrow.
      const merged = new Map();
      for (const fl of heatFlows(f, o.rooms)) {
        if (fl.dir !== "up" && fl.dir !== "down") {
          merged.set(Symbol(), fl);
          continue;
        }
        const k = `${fl.room}|${fl.at}`;
        const sign = fl.dir === "up" ? 1 : -1;
        const prev = merged.get(k);
        const w = (prev ? (prev.dir === "up" ? 1 : -1) * Math.abs(prev.watts) : 0) + sign * Math.abs(fl.watts);
        merged.set(k, { ...fl, dir: w >= 0 ? "up" : "down", watts: Math.abs(w) });
      }
      for (const fl of merged.values()) {
        if ((fl.dir === "up" || fl.dir === "down") && fl.watts < 5) continue;
        if (!cutIds.has(fl.room)) continue;
        const c = cutRooms.find((x) => x.r.id === fl.room);
        const hgt = c.r.height || l.room;
        const mid = c.parts.reduce((p, q) => (q[1] - q[0] > p[1] - p[0] ? q : p));
        if (fl.dir === "up" || fl.dir === "down") {
          // Through the slab the heat passes: the room's ceiling or its floor.
          const z = fl.at === "down" ? l.z - SLAB / 2 : l.z + hgt + SLAB / 2;
          const x = (mid[0] + mid[1]) / 2 + (fl.at === "down" ? -0.35 : 0.35);
          flows.push({ kind: "out", x, y: -z, dir: fl.dir === "up" ? "N" : "S", watts: fl.watts, len: SLAB, room: fl.room });
          continue;
        }
        const dir = sideways[fl.dir];
        if (!dir) continue;
        if (fl.kind === "room" && !cutIds.has(fl.to)) continue;
        const x = cut === "y" ? fl.x : fl.y;
        flows.push({ kind: fl.kind, x, y: -(l.z + hgt * 0.5), dir, watts: fl.watts, len: fl.len ?? wall, room: fl.room });
      }
    }
  }
  if (!Number.isFinite(lo)) return null;
  // Roof profile: a gable where the plane crosses the ridge, a line along it.
  const roof = o.roof;
  const topLevel = levels.at(-1);
  if (roof && o.showRoof !== false) {
    const ext = roof.rect ?? (() => {
      const b = box([...o.rooms.flatMap((r) => r.layout?.rects ?? []), ...o.floors.flatMap((f) => (f.spaces ?? []).flatMap((s) => s.rects))]);
      const g = (topLevel.floor.wall ?? 0.3) + roof.overhang;
      return [b[0] - g, b[1] - g, b[2] + 2 * g, b[3] + 2 * g];
    })();
    const tan = Math.tan((roof.pitch * Math.PI) / 180);
    const rh = (u) => topLevel.z + roof.top - tan * Math.abs(u - roof.ridge);
    const uAlong = (roof.axis === "NS") === (cut === "y"); // ridge runs across the plane
    const [a0, a1] = along(cut, ext);
    const [c0, c1] = across(cut, ext);
    if (pos > c0 && pos < c1) {
      let pts;
      if (uAlong) {
        const r = Math.min(a1, Math.max(a0, roof.ridge));
        pts = [[a0, rh(a0)], [r, rh(r)], [a1, rh(a1)]];
      } else pts = [[a0, rh(pos)], [a1, rh(pos)]];
      const d = [...pts, ...pts.slice().reverse().map(([x, z]) => [x, z - ROOF])].map(([x, z], i) => `${i ? "L" : "M"}${x * S} ${-z * S}`).join("") + "Z";
      top.append(svg("path", { d, class: "sc-roof" }));
      lo = Math.min(lo, a0);
      hi = Math.max(hi, a1);
      zTop = Math.max(zTop, ...pts.map((p) => p[1]));
    }
  }
  root.append(walls, fills, top);
  for (const fl of flows) if (o.arrows !== false) labels.push(arrow(fl.x, fl.y, fl.dir, fl.watts, fmtW, fl.kind === "out" && (fl.dir === "E" || fl.dir === "W") ? 0.3 : 0));
  for (const el of labels) root.append(el);
  const z0 = (levels[0].z - SLAB) - 0.5;
  const pad = 0.7;
  const vb = [lo - pad, -(zTop + 0.6), hi - lo + 2 * pad, zTop + 0.6 - z0];
  root.setAttribute("viewBox", vb.map((v) => v * S).join(" "));
  // Ground line at the bottom floor's base.
  root.insertBefore(svg("line", { x1: vb[0] * S, x2: (vb[0] + vb[2]) * S, y1: -levels[0].z * S + SLAB * S, y2: -levels[0].z * S + SLAB * S, class: "sc-ground" }), walls);
  root.flows = flows;
  return root;
}

/** Small plan of the house from above with the plane as a line; a tap moves it. */
export function cutMap(floors, rooms, cut, pos, onPick) {
  const all = [...rooms.flatMap((r) => r.layout?.rects ?? []), ...floors.flatMap((f) => (f.spaces ?? []).flatMap((s) => s.rects))];
  const b = box(all);
  const pad = 0.4;
  const vb = [b[0] - pad, b[1] - pad, b[2] + 2 * pad, b[3] + 2 * pad];
  const root = svg("svg", { class: "sc-map", viewBox: vb.map((v) => v * S).join(" "), role: "img" });
  for (const q of all) root.append(svg("rect", { x: q[0] * S, y: q[1] * S, width: q[2] * S, height: q[3] * S, class: "sc-map-r" }));
  const line = cut === "y"
    ? svg("line", { x1: vb[0] * S, x2: (vb[0] + vb[2]) * S, y1: pos * S, y2: pos * S, class: "sc-map-l" })
    : svg("line", { y1: vb[1] * S, y2: (vb[1] + vb[3]) * S, x1: pos * S, x2: pos * S, class: "sc-map-l" });
  root.append(line);
  root.addEventListener("click", (ev) => {
    const m = root.getScreenCTM();
    if (!m) return;
    const p = new DOMPoint(ev.clientX, ev.clientY).matrixTransform(m.inverse());
    onPick((cut === "y" ? p.y : p.x) / S);
  });
  return root;
}
