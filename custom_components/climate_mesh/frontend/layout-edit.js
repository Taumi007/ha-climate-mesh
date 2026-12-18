// Plan editor logic (pure, no DOM): measured values move wall edges and
// what hangs on them. A floor is a set of "owners" (rooms and spaces) with
// axis-aligned rectangles; every rectangle has four edges. Moving an edge
// along its axis drags along
//   - the same straight wall: edges of the same side on the same line whose
//     spans meet or are only an inner wall apart (a continuous outer wall),
//   - seams inside a room (two rectangles of one room touching),
//   - the far side of the wall: the facing edge of a neighbour up to 0.5 m
//     away (the wall keeps its thickness, the neighbour changes size),
//   - the opposite edge of a rectangle whose size is confirmed (it shifts).
// A confirmed edge, a confirmed size or a confirmed opening that would move
// is a conflict the editor warns about; nothing is refused.
// Openings keep their measured distance to the corner they were measured
// from (``ref``: start = west/north, end = east/south); openings never
// measured stay where they are.
import { sideOf } from "./plan.js";

const EPS = 0.01; // m: same line
const WALL = 0.5; // m: thickest wall between two rooms
export const BIG = 0.1; // m: a move worth pointing out
const OPP = { N: "S", S: "N", E: "W", W: "E" };
const AXIS = { W: "x", E: "x", N: "y", S: "y" };
const SIZE = { x: "w", y: "d" };

export const clone = (v) => JSON.parse(JSON.stringify(v));
const round = (v) => Math.round(v * 1000) / 1000;

export function coord(q, side) {
  return side === "W" ? q[0] : side === "E" ? q[0] + q[2] : side === "N" ? q[1] : q[1] + q[3];
}
// Extent of an edge along its wall.
export function span(q, side) {
  return AXIS[side] === "x" ? [q[1], q[1] + q[3]] : [q[0], q[0] + q[2]];
}
const overlap = (a, b) => Math.min(a[1], b[1]) - Math.max(a[0], b[0]);

/**
 * The owners of one floor: rooms placed on it and its spaces.
 * rooms: planRooms() entries (elements with kind). Openings get the id of
 * their element (rooms) or "o<index>" (spaces).
 */
export function model(floor, rooms) {
  const owners = [];
  for (const r of rooms) {
    if (r.layout?.floor !== floor.id || !r.layout.rects?.length) continue;
    const els = r.elements ?? [];
    owners.push({
      key: `r:${r.id}`, room: r.id, name: r.name, rects: clone(r.layout.rects), fixed: new Set(r.layout.fixed ?? []), area: r.area,
      openings: els.filter((e) => (e.kind === "window" || e.kind === "door") && e.width && sideOf(e, els))
        .map((e) => ({ id: e.id, name: e.name, kind: e.kind, side: sideOf(e, els), width: e.width, at: e.at, ref: e.ref, fixed: !!e.fixed, count: e.count ?? 1 })),
    });
  }
  (floor.spaces ?? []).forEach((s, i) => owners.push({
    key: `s:${i}`, space: i, name: s.name, rects: clone(s.rects), fixed: new Set(s.fixed ?? []),
    openings: (s.openings ?? []).map((o, j) => ({ id: `o${j}`, name: null, kind: o.kind, side: o.side, width: o.width, at: o.at, ref: o.ref, fixed: !!o.fixed, count: 1 })),
  }));
  return { floor: floor.id, owners };
}

export const bbox = (rects) => {
  const x = Math.min(...rects.map((r) => r[0]));
  const y = Math.min(...rects.map((r) => r[1]));
  return [x, y, Math.max(...rects.map((r) => r[0] + r[2])) - x, Math.max(...rects.map((r) => r[1] + r[3])) - y];
};

// Centre of an opening along its wall (absolute), as plan.openings places it.
export function centreOf(o, rects, i = 0, n = 1, free = 1, k = 1) {
  const b = bbox(rects);
  const hor = o.side === "N" || o.side === "S";
  const start = hor ? b[0] : b[1];
  const len = hor ? b[2] : b[3];
  return o.at !== undefined && o.at !== null ? start + o.at + (i - (n - 1) / 2) * (o.width + 0.3) : start + (len * k) / (free + 1);
}

// The rectangle whose edge on ``side`` holds a point along that side.
export function hostRect(rects, side, pos) {
  const hit = rects.map((q, i) => [q, i]).filter(([q]) => { const s = span(q, side); return pos >= s[0] - EPS && pos <= s[1] + EPS; });
  const use = hit.length ? hit : rects.map((q, i) => [q, i]);
  const pick = (a, b) => (side === "N" || side === "W" ? coord(a[0], side) <= coord(b[0], side) : coord(a[0], side) >= coord(b[0], side));
  return use.reduce((a, b) => (pick(a, b) ? a : b))[1];
}

// Measured distance of an opening from its corner (near edge of the opening).
export function gapOf(o, rects) {
  const c = centreOf(o, rects);
  const q = rects[hostRect(rects, o.side, c)];
  const [a, b] = span(q, o.side);
  return (o.ref ?? "start") === "end" ? b - (c + o.width / 2) : c - o.width / 2 - a;
}

// ``at`` for an opening ``gap`` m from its corner of rectangle ``r``.
export function atFor(o, rects, r, gap, ref, width = o.width) {
  const [a, b] = span(rects[r], o.side);
  const centre = ref === "end" ? b - gap - width / 2 : a + gap + width / 2;
  const bb = bbox(rects);
  return round(centre - (o.side === "N" || o.side === "S" ? bb[0] : bb[1]));
}

const edgeKey = (oi, r, side) => `${oi}|${r}|${side}`;

/**
 * Works out a change without applying it.
 * op: { type: "size", owner, rect, axis "x"|"y", value, ref "start"|"end" }
 *   – the rectangle's inner size measured from its start (west/north) or
 *     end wall, which stays;
 *   { type: "opening", owner, id, gap, ref, width? } – an opening's distance
 *     from a corner of its wall.
 * Returns { model (new), edges [{owner, rect, side, delta}], resized,
 * openings [{owner, id, from, to, delta}], conflicts [{kind, owner, …}] }.
 */
export function plan(m, op) {
  const next = { ...m, owners: m.owners.map((o) => ({ ...o, rects: clone(o.rects), openings: o.openings.map((x) => ({ ...x })), fixed: new Set(o.fixed) })) };
  const conflicts = [];
  const moves = new Map();
  if (op.type === "opening") {
    const o = next.owners[op.owner];
    const op2 = o.openings.find((x) => x.id === op.id);
    const before = centreOf(op2, o.rects);
    const r = hostRect(o.rects, op2.side, before);
    const width = op.width ?? op2.width;
    op2.at = atFor(op2, o.rects, r, op.gap, op.ref, width);
    op2.ref = op.ref;
    op2.width = width;
    const delta = centreOf(op2, o.rects) - before;
    if (op2.fixed && Math.abs(delta) > EPS) conflicts.push({ kind: "opening", owner: op.owner, id: op.id, delta, own: true });
    if (op2.at < 0 || op2.at > 50) conflicts.push({ kind: "outside", owner: op.owner, id: op.id });
    return { model: next, edges: [], resized: [], openings: [{ owner: op.owner, id: op.id, delta, gap: op.gap }], conflicts };
  }
  // Size: move the wall opposite the reference.
  const src = m.owners[op.owner];
  const q = src.rects[op.rect];
  const size = op.axis === "x" ? q[2] : q[3];
  const delta = op.value - size;
  const side = op.axis === "x" ? (op.ref === "end" ? "W" : "E") : op.ref === "end" ? "N" : "S";
  const pinned = edgeKey(op.owner, op.rect, OPP[side]);
  const d = side === "W" || side === "N" ? -delta : delta;
  const queue = [[op.owner, op.rect, side, d]];
  while (queue.length) {
    const [oi, ri, s, dd] = queue.shift();
    const key = edgeKey(oi, ri, s);
    if (moves.has(key)) {
      if (Math.abs(moves.get(key) - dd) > 1e-6) conflicts.push({ kind: "clash", owner: oi, rect: ri, side: s });
      continue;
    }
    moves.set(key, dd);
    const own = m.owners[oi];
    const qq = own.rects[ri];
    if (key === pinned) conflicts.push({ kind: "reference", owner: oi, rect: ri, side: s, delta: dd });
    else if (own.fixed.has(`${ri}${s}`)) conflicts.push({ kind: "edge", owner: oi, rect: ri, side: s, delta: dd });
    const c = coord(qq, s);
    const sp = span(qq, s);
    m.owners.forEach((other, oj) => other.rects.forEach((p, rj) => {
      if (oj === oi && rj === ri) return;
      // Same straight wall: same side on the same line, spans meeting or an
      // inner wall apart.
      if (Math.abs(coord(p, s) - c) < EPS && overlap(span(p, s), sp) > -WALL) queue.push([oj, rj, s, dd]);
      const o2 = OPP[s];
      const gap = (s === "E" || s === "S" ? 1 : -1) * (coord(p, o2) - c);
      // Seam inside a room or the far side of a wall.
      if (overlap(span(p, o2), sp) > 0.05 && ((oj === oi && Math.abs(gap) < EPS) || (oj !== oi && gap > -EPS && gap <= WALL))) queue.push([oj, rj, o2, dd]);
    }));
    // A confirmed size shifts the whole rectangle.
    const axis = AXIS[s];
    if (own.fixed.has(`${ri}${SIZE[axis]}`) && !(oi === op.owner && ri === op.rect)) queue.push([oi, ri, OPP[s], dd]);
  }
  if (src.fixed.has(`${op.rect}${SIZE[op.axis]}`) && Math.abs(delta) > EPS) conflicts.push({ kind: "size", owner: op.owner, rect: op.rect, axis: op.axis, own: true, delta });
  // Apply the moves.
  const edges = [];
  for (const [key, dd] of moves) {
    if (Math.abs(dd) < 1e-9) continue;
    const [oi, ri, s] = key.split("|");
    const o = next.owners[+oi];
    const p = o.rects[+ri];
    if (s === "W") { p[0] += dd; p[2] -= dd; } else if (s === "E") p[2] += dd;
    else if (s === "N") { p[1] += dd; p[3] -= dd; } else p[3] += dd;
    edges.push({ owner: +oi, rect: +ri, side: s, delta: dd });
  }
  const resized = [];
  next.owners.forEach((o, oi) => o.rects.forEach((p, ri) => {
    for (let j = 0; j < 4; j++) p[j] = round(p[j]);
    const before = m.owners[oi].rects[ri];
    if (p[2] < 0.05 || p[3] < 0.05) conflicts.push({ kind: "small", owner: oi, rect: ri });
    for (const axis of ["x", "y"]) {
      const i = axis === "x" ? 2 : 3;
      if (Math.abs(p[i] - before[i]) > 1e-6) resized.push({ owner: oi, rect: ri, axis, from: before[i], to: p[i] });
    }
  }));
  // Openings keep the distance to their corner.
  const openings = [];
  next.owners.forEach((o, oi) => {
    const old = m.owners[oi];
    if (old.rects.every((p, ri) => p.every((v, j) => Math.abs(v - o.rects[ri][j]) < 1e-9))) return;
    o.openings.forEach((x, k) => {
      const prev = old.openings[k];
      if (prev.at === undefined || prev.at === null) return; // spread out by the plan, stays so
      const before = centreOf(prev, old.rects);
      if (prev.ref) {
        const r = hostRect(old.rects, prev.side, before);
        x.at = atFor(prev, o.rects, r, gapOf(prev, old.rects), prev.ref);
      } else {
        // Never measured: stays where it is.
        const bb = bbox(o.rects);
        x.at = round(before - (prev.side === "N" || prev.side === "S" ? bb[0] : bb[1]));
      }
      const delta = centreOf(x, o.rects) - before;
      if (Math.abs(delta) > 1e-6) openings.push({ owner: oi, id: x.id, delta });
      if (x.fixed && Math.abs(delta) > EPS) conflicts.push({ kind: "opening", owner: oi, id: x.id, delta });
      if (x.at < 0 || x.at > 50) conflicts.push({ kind: "outside", owner: oi, id: x.id });
    });
  });
  return { model: next, edges, resized, openings, conflicts };
}

/** Plan area of each owner, m². */
export const areaOf = (o) => round(o.rects.reduce((a, q) => a + q[2] * q[3], 0));

/**
 * What to send to `climate_mesh/heat_load/layout` for the owners that
 * differ from ``before``: rooms (layout, opening pins, optional area) and,
 * if a space changed, the floors (``floors`` = the house's floors).
 */
export function patch(before, after, floors, { areas = new Set() } = {}) {
  const rooms = {};
  let spaces = false;
  after.owners.forEach((o, i) => {
    const b = before.owners[i];
    const sameRects = JSON.stringify(o.rects) === JSON.stringify(b.rects);
    const sameFixed = [...o.fixed].sort().join() === [...b.fixed].sort().join();
    const pins = {};
    o.openings.forEach((x, k) => {
      const y = b.openings[k];
      if (x.at !== y.at || x.ref !== y.ref || x.fixed !== y.fixed || x.width !== y.width) pins[x.id] = { at: x.at ?? null, ref: x.ref ?? null, fixed: x.fixed || null };
    });
    if (sameRects && sameFixed && !Object.keys(pins).length) return;
    if (o.room) {
      const p = { layout: { floor: after.floor, rects: o.rects, fixed: [...o.fixed].sort() } };
      if (Object.keys(pins).length) p.elements = pins;
      if (areas.has(o.room)) p.area = Math.round(areaOf(o) * 100) / 100;
      rooms[o.room] = p;
    } else spaces = true;
  });
  const out = { rooms };
  if (spaces) {
    out.floors = floors.map((f) => {
      if (f.id !== after.floor) return f;
      return {
        ...f,
        spaces: f.spaces.map((s, i) => {
          const o = after.owners.find((x) => x.space === i);
          if (!o) return s;
          const sp = { ...s, rects: o.rects, fixed: [...o.fixed].sort() };
          if (s.openings) sp.openings = s.openings.map((x, j) => ({ ...x, at: o.openings[j].at, ref: o.openings[j].ref ?? undefined, fixed: o.openings[j].fixed || undefined }));
          return sp;
        }),
      };
    });
  }
  return out;
}
