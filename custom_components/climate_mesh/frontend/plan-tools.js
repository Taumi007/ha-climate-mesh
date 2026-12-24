// Plan editor tools (pure, no DOM): what lies under the pointer, snapping,
// and the heat-load elements a click on a wall creates. Coordinates are
// metres on the plan; owners come from layout-edit.model().
import { bbox, coord, span } from "./layout-edit.js";

export const GRID = 0.05; // m: drawing snaps to 5 cm, Shift to 1 cm
export const FINE = 0.01;
const SIDES = ["N", "E", "S", "W"];
const WALL = 0.5; // m: thickest wall between two rooms (as layout-edit)
const round = (v) => Math.round(v * 1000) / 1000;
export const snap = (v, step = GRID) => round(Math.round(v / step) * step);
export const DEFAULT_SIZE = { window: [1.2, 1.4], door: [0.9, 2.05] };

const inRect = (p, q, e = 0) => p[0] > q[0] - e && p[0] < q[0] + q[2] + e && p[1] > q[1] - e && p[1] < q[1] + q[3] + e;
const hor = (side) => side === "N" || side === "S";

/** Index of the owner whose rectangles hold ``p`` (or -1). */
export function ownerAt(m, p) {
  return m.owners.findIndex((o) => o.rects.some((q) => inRect(p, q)));
}

/**
 * The wall edge nearest ``p`` within ``tol`` m (inside the room up to tol,
 * outside through the wall up to ``wall`` + tol). Seams between two parts
 * of one room are no walls. ``only``: an owner index to look at.
 * Returns { owner, rect, side, pos (along the wall), a, b (its span), d }.
 */
export function edgeAt(m, p, tol, wall = 0.3, only = null) {
  let best = null;
  m.owners.forEach((o, oi) => {
    if (only !== null && only >= 0 && oi !== only) return;
    o.rects.forEach((q, r) => {
      for (const side of SIDES) {
        const c = coord(q, side);
        const [a, b] = span(q, side);
        const along = hor(side) ? p[0] : p[1];
        const across = hor(side) ? p[1] : p[0];
        if (along < a - tol || along > b + tol) continue;
        const out = side === "N" || side === "W" ? c - across : across - c; // > 0 outward
        const d = out >= 0 ? Math.max(0, out - wall) : -out;
        if (d > tol) continue;
        const pos = Math.min(b, Math.max(a, along));
        // A seam: just outside the edge is the same room.
        const probe = hor(side) ? [pos, c + (side === "N" ? -0.02 : 0.02)] : [c + (side === "W" ? -0.02 : 0.02), pos];
        if (o.rects.some((x, k) => k !== r && inRect(probe, x))) continue;
        if (!best || d < best.d) best = { owner: oi, rect: r, side, pos, a, b, d };
      }
    });
  });
  return best;
}

/** The owner on the far side of a wall edge (within one wall), or -1. */
export function beyond(m, hit) {
  const q = m.owners[hit.owner].rects[hit.rect];
  const c = coord(q, hit.side);
  const opp = { N: "S", S: "N", E: "W", W: "E" }[hit.side];
  return m.owners.findIndex((o, oi) => oi !== hit.owner && o.rects.some((x) => {
    const gap = (hit.side === "E" || hit.side === "S" ? 1 : -1) * (coord(x, opp) - c);
    const [a, b] = span(x, opp);
    return gap > -0.01 && gap <= WALL && hit.pos > a - 0.01 && hit.pos < b + 0.01;
  }));
}

/**
 * Snap a point for drawing a rectangle: to the lines of existing walls
 * (both faces, ``wall`` apart) within ``tol``, else to the grid.
 */
export function snapPoint(m, p, tol, wall = 0.3, step = GRID) {
  const xs = [];
  const ys = [];
  for (const o of m.owners) {
    for (const q of o.rects) {
      xs.push(q[0], q[0] + q[2], q[0] - wall, q[0] + q[2] + wall);
      ys.push(q[1], q[1] + q[3], q[1] - wall, q[1] + q[3] + wall);
    }
  }
  const near = (v, list) => {
    let best = null;
    for (const c of list) if (Math.abs(c - v) <= tol && (best === null || Math.abs(c - v) < Math.abs(best - v))) best = c;
    return best === null ? snap(v, step) : round(best);
  };
  return [near(p[0], xs), near(p[1], ys)];
}

/** Normalised rectangle [x, y, w, d] between two corners. */
export function rectOf(a, b) {
  return [Math.min(a[0], b[0]), Math.min(a[1], b[1]), round(Math.abs(b[0] - a[0])), round(Math.abs(b[1] - a[1]))];
}

/**
 * Where an opening of ``width`` clicked at ``hit`` sits: its centre kept
 * inside the wall, ``at`` (centre from the room's west/north edge) and the
 * gap from the start (west/north) corner of its wall.
 */
export function placeOpening(rects, hit, width) {
  const half = Math.min(width, hit.b - hit.a) / 2;
  const centre = Math.min(hit.b - half, Math.max(hit.a + half, hit.pos));
  const bb = bbox(rects);
  return { centre: round(centre), at: round(centre - (hor(hit.side) ? bb[0] : bb[1])), gap: round(centre - width / 2 - hit.a) };
}

/** ``at`` for a gap from a corner of the wall span [a, b]. */
export function atFromGap(rects, side, a, b, gap, ref, width) {
  const centre = ref === "end" ? b - gap - width / 2 : a + gap + width / 2;
  const bb = bbox(rects);
  return round(centre - (hor(side) ? bb[0] : bb[1]));
}

/** The construction of a kind the house uses most (or its first one). */
export function usualConstruction(data, kind) {
  const of = (data.house.constructions ?? []).filter((c) => c.kind === kind);
  if (!of.length) return null;
  const count = new Map();
  for (const r of Object.values(data.rooms ?? {})) for (const e of r.elements ?? []) count.set(e.construction, (count.get(e.construction) ?? 0) + 1);
  return of.reduce((a, c) => ((count.get(c.id) ?? 0) > (count.get(a.id) ?? 0) ? c : a)).id;
}

const kindOf = (data, id) => (data.house.constructions ?? []).find((c) => c.id === id)?.kind;

/** The room's wall element on ``side`` facing ``adjacent`` (outside or a room). */
export function wallOn(data, roomData, side, adjacent, room = null) {
  const outside = (a) => ["outside", "ground", "unheated"].includes(a);
  return (roomData?.elements ?? []).find((e) => kindOf(data, e.construction) === "wall" && e.side === side
    && (adjacent === "room" ? e.adjacent === "room" && e.room === room : outside(e.adjacent ?? "outside")));
}

/** Whether the room has walls to outside that are on no side (a new one would count twice). */
export function hasLooseWalls(data, roomData) {
  return (roomData?.elements ?? []).some((e) => kindOf(data, e.construction) === "wall" && !e.side
    && ["outside", "ground", "unheated"].includes(e.adjacent ?? "outside"));
}

export const newId = (p) => `${p}${Date.now().toString(36)}${Math.random().toString(36).slice(2, 5)}`;
