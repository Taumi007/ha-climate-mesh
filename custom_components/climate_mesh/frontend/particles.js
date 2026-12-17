// Moving dots along the heat flows of the plan (2D) and the house (3D).
// More watts, more dots; they run from the warmer side to the colder one.
// Switchable (weaker phones), off by default with "reduce motion".
import { svg } from "./util.js";

const KEY = "climate_mesh_pl_particles";
const SPEED = 0.5; // m/s
const MAX = 700; // dots in all

export function particlesOn() {
  const v = localStorage.getItem(KEY);
  if (v !== null) return v === "1";
  return !window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
}

export function setParticles(on) {
  localStorage.setItem(KEY, on ? "1" : "0");
}

const DIRS = { N: [0, -1, 0], S: [0, 1, 0], W: [-1, 0, 0], E: [1, 0, 0], up: [0, 0, 1], down: [0, 0, -1] };

/**
 * Paths of the dots: [{from:[x,y,z], to:[x,y,z], n}] in metres (z up).
 * ``flows`` from plan.heatFlows, with ``z`` (height of the flow) and for
 * vertical flows ``z0``/``z1`` set by the caller.
 */
export function paths(flows) {
  const out = [];
  for (const f of flows) {
    const d = DIRS[f.dir];
    if (!d) continue;
    const n = Math.max(1, Math.min(12, Math.round(Math.sqrt(Math.abs(f.watts)) / 2)));
    if (f.dir === "up" || f.dir === "down") {
      if (f.z0 === undefined) continue;
      out.push({ from: [f.x, f.y, f.z0], to: [f.x, f.y, f.z1], n });
      continue;
    }
    const half = f.kind === "out" ? (f.len ?? 0.3) / 2 + 0.45 : 0.45;
    const z = f.z ?? 0;
    out.push({ from: [f.x - d[0] * half, f.y - d[1] * half, z], to: [f.x + d[0] * half, f.y + d[1] * half, z], n });
  }
  // Keep the total in bounds on big houses.
  const total = out.reduce((a, p) => a + p.n, 0);
  if (total > MAX) for (const p of out) p.n = Math.max(1, Math.floor((p.n * MAX) / total));
  return out;
}

// Positions and opacity of every dot at time ``t`` (seconds).
export function dots(list, t) {
  const out = [];
  for (const p of list) {
    const len = Math.hypot(p.to[0] - p.from[0], p.to[1] - p.from[1], p.to[2] - p.from[2]) || 1;
    for (let i = 0; i < p.n; i++) {
      const s = (((t * SPEED) / len + i / p.n) % 1 + 1) % 1;
      out.push([
        p.from[0] + (p.to[0] - p.from[0]) * s,
        p.from[1] + (p.to[1] - p.from[1]) * s,
        p.from[2] + (p.to[2] - p.from[2]) * s,
        Math.sin(Math.PI * s),
      ]);
    }
  }
  return out;
}

// 2D: dots over the floor plan's SVG (100 units per metre), until it leaves the page.
export function animatePlan(root) {
  const list = paths((root.flows ?? []).filter((f) => f.kind === "out" || f.kind === "room"));
  if (!list.length) return;
  const layer = svg("g", { class: "pl-dots" });
  root.append(layer);
  const els = [];
  for (const p of list) for (let i = 0; i < p.n; i++) {
    const c = svg("circle", { r: 6 });
    layer.append(c);
    els.push(c);
  }
  let first = null;
  let seen = false;
  const frame = (now) => {
    first ??= now;
    if (root.isConnected) seen = true;
    else if (seen || now - first > 3000) return;
    const ds = dots(list, now / 1000);
    for (let i = 0; i < els.length; i++) {
      els[i].setAttribute("cx", (ds[i][0] * 100).toFixed(1));
      els[i].setAttribute("cy", (ds[i][1] * 100).toFixed(1));
      els[i].setAttribute("opacity", ds[i][3].toFixed(2));
    }
    requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
}
