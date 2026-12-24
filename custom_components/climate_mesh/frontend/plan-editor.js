// Plan editor page of the heat-load editor (iPad-sized): tap a room, tap a
// dimension, type what the tape measure says. The geometry rules live in
// layout-edit.js; this file draws, asks and saves through
// `climate_mesh/heat_load/layout`. Only the plan changes, never the heat
// load's elements (an area change is offered separately).
import { h, icon } from "./util.js";
import { BIG, areaOf, bbox, centreOf, coord, gapOf, hostRect, model, patch, plan, span } from "./layout-edit.js";
import { openings } from "./plan.js";
import { GROUPS, KINDS, TOUCH, backOf, fitStairs, footprint, inPiece, moved as movedPiece, partsOf, placeAt, rectAt, rotated, stairLayout, stairPreset, symbol } from "./furniture.js";
import { DEFAULT_SIZE, FINE, GRID, atFromGap, beyond, edgeAt, hasLooseWalls, newId, ownerAt, placeOpening, rectOf, snap, snapPoint, usualConstruction, wallOn } from "./plan-tools.js";

const TOOLS = [["select", "cursor-default"], ["room", "vector-square-plus"], ["window", "window-closed-variant"], ["door", "door"], ["furniture", "sofa-outline"]];

const S = 100; // SVG units per metre, as plan.js
const NS = "http://www.w3.org/2000/svg";
const svg = (tag, attrs = {}, ...kids) => {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== undefined && v !== null) el.setAttribute(k, v);
  el.append(...kids.flat().filter(Boolean));
  return el;
};
const R = (q, attrs) => svg("rect", { x: q[0] * S, y: q[1] * S, width: q[2] * S, height: q[3] * S, ...attrs });
const parse = (v) => {
  const n = Number(String(v).trim().replace(",", "."));
  return String(v).trim() && Number.isFinite(n) ? n : null;
};

export class PlanEditor {
  constructor(hl) {
    this.hl = hl;
    this.floorId = null;
    this.owner = null; // key of the selected room or space
    this.edit = null; // the measurement being entered
    this.undo = []; // [{payload, floor}] newest last
    this.busy = false;
    this.tool = "select"; // select | room | window | door
    this.view = null; // {key, vb}: zoomed or panned view box (m)
    this.create = null; // what a tool is about to add (sheet)
    this.piece = null; // index of the selected piece of furniture on the floor
    this.furnType = localStorage.getItem("climate_mesh_le_furn") || "wardrobe";
    this.images = {}; // floor id -> {url, ratio} | null (building plans, loaded on demand)
    this.under = null; // building plan sheet: {mode: null | "move" | "calib", pts, text}
  }

  furniture(m) {
    return this.floors().find((f) => f.id === m.floor)?.furniture ?? [];
  }

  get t() {
    return this.hl.t;
  }

  get s() {
    return this.hl.s;
  }

  cm(v) {
    return `${v > 0 ? "+" : v < 0 ? "−" : "±"}${Math.round(Math.abs(v) * 100)} cm`;
  }

  m(v) {
    return this.hl.fmt(v, 2, " m");
  }

  floors() {
    return this.hl.data.house.floors ?? [];
  }

  // The stored plan of the chosen floor.
  current() {
    const floor = this.floors().find((f) => f.id === this.floorId);
    return floor ? model(floor, this.hl.planRooms()) : null;
  }

  ownerIndex(m) {
    return m.owners.findIndex((o) => o.key === this.owner);
  }

  // ── Measurements ─────────────────────────────────────────────────────
  openSize(m, oi, rect, axis, over = null) {
    const o = m.owners[oi];
    const q = o.rects[rect];
    const [a, b] = axis === "x" ? ["W", "E"] : ["N", "S"];
    // Keep the wall that is already confirmed, else the last choice.
    const fixA = o.fixed.has(`${rect}${a}`);
    const fixB = o.fixed.has(`${rect}${b}`);
    const ref = fixB && !fixA ? "end" : fixA ? "start" : localStorage.getItem(`climate_mesh_le_ref_${axis}`) ?? "start";
    this.edit = { type: "size", owner: oi, rect, axis, value: axis === "x" ? q[2] : q[3], text: null, ref,
      lock: o.fixed.has(`${rect}${axis === "x" ? "w" : "d"}`), lockA: fixA, lockB: fixB, areas: null };
    this.create = null;
    if (over) Object.assign(this.edit, over);
    else this.s.rerender();
  }

  openOpening(m, oi, id, over = null) {
    const o = m.owners[oi];
    const x = o.openings.find((p) => p.id === id);
    const ref = x.ref ?? "start";
    this.edit = { type: "opening", owner: oi, id, value: gapOf({ ...x, ref }, o.rects), text: null, ref, lock: x.fixed, areas: null };
    this.create = null;
    if (over) Object.assign(this.edit, over);
    else this.s.rerender();
  }

  // The edit as a plan() operation, its outcome and the locks applied.
  outcome(m) {
    const e = this.edit;
    const value = e.text === null ? e.value : parse(e.text);
    if (value === null || value < 0 || value > 50 || (e.type === "size" && value < 0.05)) return { bad: true };
    const op = e.type === "size"
      ? { type: "size", owner: e.owner, rect: e.rect, axis: e.axis, value, ref: e.ref }
      : { type: "opening", owner: e.owner, id: e.id, gap: value, ref: e.ref };
    const res = plan(m, op);
    const o = res.model.owners[e.owner];
    const set = (key, on) => (on ? o.fixed.add(key) : o.fixed.delete(key));
    if (e.type === "size") {
      const [a, b] = e.axis === "x" ? ["W", "E"] : ["N", "S"];
      set(`${e.rect}${e.axis === "x" ? "w" : "d"}`, e.lock);
      set(`${e.rect}${a}`, e.lockA);
      set(`${e.rect}${b}`, e.lockB);
    } else {
      const x = o.openings.find((p) => p.id === e.id);
      x.fixed = e.lock;
    }
    // Rooms whose plan area changes: take the new area over where the
    // stored one matched the plan so far (or the user said so).
    const areas = [];
    res.model.owners.forEach((n, i) => {
      const b = m.owners[i];
      if (!b.room) return;
      const from = areaOf(b);
      const to = areaOf(n);
      if (Math.abs(to - from) < 0.005) return;
      const matched = !b.area || Math.abs(b.area - from) <= 0.05;
      areas.push({ room: b.room, name: b.name, stored: b.area, to, on: e.areas?.has(b.room) ?? matched });
    });
    return { ...res, areas };
  }

  // ── Saving ─────────────────────────────────────────────────────────────
  async send(payload, done) {
    this.busy = true;
    this.s.rerender();
    try {
      this.hl.data = await this.s.hass.callWS({ type: "climate_mesh/heat_load/layout", ...payload });
      this.hl._fetched = Date.now();
      this.hl.startDraft();
      done();
    } catch (err) {
      this.s.error = this.hl.errorText(err);
    } finally {
      this.busy = false;
      this.s.rerender();
    }
  }

  apply(m, res) {
    const areas = new Set(res.areas.filter((a) => a.on).map((a) => a.room));
    const floors = this.floors();
    const payload = patch(m, res.model, floors, { areas });
    if (!Object.keys(payload.rooms).length && !payload.floors) {
      this.edit = null;
      this.s.rerender();
      return;
    }
    // The way back: the old plan, the old areas.
    const back = patch(res.model, m, payload.floors ?? floors);
    for (const id of areas) if (back.rooms[id]) back.rooms[id].area = m.owners.find((o) => o.room === id)?.area ?? null;
    if (this.edit.type === "size") localStorage.setItem(`climate_mesh_le_ref_${this.edit.axis}`, this.edit.ref);
    this.send(payload, () => {
      this.undo.push(back);
      if (this.undo.length > 20) this.undo.shift();
      this.edit = null;
      this.s.panel.toast(this.t.le_saved);
    });
  }

  revert() {
    const back = this.undo.at(-1);
    if (!back) return;
    this.send(back, () => {
      this.undo.pop();
      this.edit = null;
      this.s.panel.toast(this.t.le_undone);
    });
  }

  // ── Page ───────────────────────────────────────────────────────────────
  page() {
    const t = this.t;
    const s = this.s;
    const floors = this.floors();
    const rooms = this.hl.planRooms();
    const used = floors.filter((f) => rooms.some((r) => r.layout?.floor === f.id) || f.spaces?.length);
    if (!floors.some((f) => f.id === this.floorId)) this.floorId = (used[0] ?? floors[0])?.id ?? null;
    const out = this.hl.head(t.le_title, t.le_sub, [
      h("button", { class: "chip act", disabled: !this.undo.length || this.busy, onclick: () => this.revert() }, icon("undo"), t.le_undo),
      h("button", { class: "chip act", onclick: () => s.go("rooms") }, icon("close"), t.le_close),
    ]);
    const m = this.current();
    if (!m) return [...out, h("p", { class: "empty" }, t.pl_no_floors)];
    if (this.edit && !m.owners[this.edit.owner]) this.edit = null;
    const oi = this.ownerIndex(m);
    const res = this.edit ? this.outcome(m) : null;
    const pick = (f) => { this.floorId = f.id; this.owner = null; this.edit = null; this.piece = null; s.rerender(); };
    if (this.piece !== null && !this.furniture(m)[this.piece]) this.piece = null;
    out.push(
      h("div", { class: "hint" }, t.le_tool_hint[this.tool]),
      h("div", { class: "le-ctl" },
        h("div", { class: "segment" }, floors.map((f) => h("button", { class: f.id === this.floorId ? "active" : "", onclick: () => pick(f) }, f.name))),
        h("div", { class: "segment le-tools", role: "toolbar" }, TOOLS.map(([k, ic]) => h("button", {
          class: this.tool === k ? "active" : "", title: t.le_tools[k], "aria-pressed": String(this.tool === k),
          onclick: () => this.setTool(k) }, icon(ic), h("span", { class: "le-tool-name" }, t.le_tools[k])))),
        h("div", { class: "le-zoom" },
          h("button", { class: "icon-btn", title: t.le_zoom_in, onclick: () => this.zoom(1 / 1.3) }, icon("magnify-plus-outline")),
          h("button", { class: "icon-btn", title: t.le_zoom_out, onclick: () => this.zoom(1.3) }, icon("magnify-minus-outline")),
          h("button", { class: "icon-btn", title: t.le_zoom_fit, disabled: !this.view, onclick: () => { this.view = null; s.rerender(); } }, icon("fit-to-screen-outline")),
          h("button", { class: `chip act ${this.under ? "on" : ""}`, title: t.le_under_title, onclick: () => { this.under = this.under ? null : { mode: null, pts: [], text: {} }; this.edit = null; this.create = null; this.piece = null; s.rerender(); } },
            icon("image-outline"), t.le_under),
          h("button", { class: "chip act", title: t.le_north_title, onclick: () => this.openNorth() },
            h("span", { class: "le-compass", style: `transform: rotate(${-(this.hl.data.house.north ?? 0)}deg)` }, icon("navigation-variant")),
            `${t.le_north} ${Math.round(this.hl.data.house.north ?? 0)}°`)),
        this.tool === "furniture" ? h("select", { class: "text le-select le-furn-type", title: t.fu_pick, onchange: (ev) => { this.furnType = ev.target.value; localStorage.setItem("climate_mesh_le_furn", ev.target.value); } },
          GROUPS.map((g, i) => h("optgroup", { label: t.fu_groups[i] }, g.map((k) => h("option", { value: k, selected: k === this.furnType }, t.fu_types[k]))))) : null,
        this.owner ? h("button", { class: "chip act", onclick: () => { this.owner = null; this.edit = null; s.rerender(); } }, icon("arrow-expand-all"), t.le_whole) : null,
        this.busy ? h("ha-circular-progress", { indeterminate: true, size: "small" }) : null),
      h("div", { class: `le-work ${this.edit || this.create || this.piece !== null || this.under ? "editing" : ""}` },
        h("div", { class: "le-main" },
          h("div", { class: "pl-view le-view" }, this.drawing(m, oi, res)),
          oi >= 0 ? this.dimList(m, oi) : h("p", { class: "empty" }, t.le_pick)),
        this.edit ? this.sheet(m, res) : this.create ? this.createSheet(m) : this.piece !== null ? this.pieceSheet(m) : this.under ? this.underSheet(m)
          : h("div", { class: "le-sheet le-idle" }, icon("gesture-tap"), h("span", { class: "muted" }, t.le_idle))),
    );
    this.keys();
    return out;
  }

  // ── Drawing ────────────────────────────────────────────────────────────
  drawing(m, oi, res) {
    const floor = this.floors().find((f) => f.id === m.floor);
    const wall = floor.wall ?? 0.3;
    const shown = res && !res.bad ? res.model : m;
    // The selected owner fills the view (its neighbours around it).
    const all = (oi >= 0 ? [m.owners[oi], shown.owners[oi]] : [...m.owners, ...shown.owners]).flatMap((o) => o.rects);
    const b = bbox(all);
    // Drawing a room needs space beside the house.
    const pad = (oi >= 0 ? Math.max(1.2, wall + 0.6) : wall + 0.7) + (this.tool === "room" ? 3 : 0);
    const key = `${m.floor}|${this.owner ?? ""}|${this.tool === "room"}`;
    if (this.view && this.view.key !== key) this.view = null;
    const vb = this.view?.vb ?? [b[0] - pad, b[1] - pad, b[2] + 2 * pad, b[3] + 2 * pad];
    this.baseVb = [b[0] - pad, b[1] - pad, b[2] + 2 * pad, b[3] + 2 * pad];
    this.viewKey = key;
    // Metres per screen pixel, guessed from the window (fixed after layout).
    // The sheet has its own column on wide screens (see style.js), so the
    // drawing keeps its size whether a sheet is open or not.
    const availW = Math.max(300, window.innerWidth - 370 - (window.innerWidth >= 1100 ? 376 : 0));
    const availH = Math.max(240, window.innerHeight * 0.62);
    this.mpp = 1 / Math.min(availW / vb[2], availH / vb[3]);
    const root = svg("svg", { class: `pl-svg le-svg tool-${this.tool}`, viewBox: vb.map((v) => v * S).join(" "), role: "img" });
    this.root = root;
    const g = svg("g", oi >= 0 ? { "clip-path": "url(#le-clip)" } : {});
    if (oi >= 0) root.append(svg("clipPath", { id: "le-clip" }, R(vb, {})));
    root.append(g);
    for (const o of shown.owners) for (const q of o.rects) g.append(R([q[0] - wall, q[1] - wall, q[2] + 2 * wall, q[3] + 2 * wall], { class: "pl-wall" }));
    const labels = [];
    shown.owners.forEach((o, i) => {
      const before = m.owners[i];
      const moved = JSON.stringify(o.rects) !== JSON.stringify(before.rects);
      const grp = svg("g", { class: `le-owner ${o.room ? "room" : "space"} ${i === oi ? "on" : ""} ${moved ? "moved" : ""}`, role: "button", tabindex: 0 });
      for (const q of o.rects) grp.append(R(q, {}));
      const select = () => { this.owner = o.key; this.edit = null; this.create = null; this.s.rerender(); };
      grp.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); select(); } });
      g.append(grp);
      // Where it was, while a change is previewed.
      if (moved) for (const q of before.rects) g.append(R(q, { class: "le-was" }));
      for (const x of openings(this.pseudo(o), o.room ? 0.15 : wall)) {
        const on = this.edit?.type === "opening" && this.edit.owner === i && this.edit.id === x.el.id;
        g.append(R(x.b, { class: `pl-op ${x.el.kind} ${x.el.fixed ? "fixed" : ""} ${on ? "on" : ""}`, "data-op": x.el.id, "data-owner": i }));
      }
      // Confirmed walls: a solid line on the edge.
      o.rects.forEach((q, r) => {
        for (const side of ["N", "E", "S", "W"]) {
          if (!o.fixed.has(`${r}${side}`)) continue;
          const [a, z] = span(q, side);
          const c = side === "W" ? q[0] : side === "E" ? q[0] + q[2] : side === "N" ? q[1] : q[1] + q[3];
          const hor = side === "N" || side === "S";
          g.append(svg("line", { class: "le-lock", x1: (hor ? a : c) * S, y1: (hor ? c : a) * S, x2: (hor ? z : c) * S, y2: (hor ? c : z) * S }));
        }
      });
      const big = o.rects.reduce((a, q) => (q[2] * q[3] > a[2] * a[3] ? q : a));
      if (i !== oi && o.name) labels.push({ x: big[0] + big[2] / 2, y: big[1] + big[3] / 2, text: o.name, cls: "name" });
    });
    if (oi >= 0) {
      for (const d of this.dims(shown, oi, labels)) {
        const [x1, y1, x2, y2] = d.axis === "x" ? [d.a, d.at, d.b, d.at] : [d.at, d.a, d.at, d.b];
        const tick = d.axis === "x" ? [0, 0.12] : [0.12, 0];
        const cls = `le-dimline ${d.sure ? "sure" : ""} ${d.on ? "on" : ""} ${d.op ? "op" : ""}`;
        g.append(svg("line", { class: cls, x1: x1 * S, y1: y1 * S, x2: x2 * S, y2: y2 * S }));
        for (const [px, py] of [[x1, y1], [x2, y2]]) g.append(svg("line", { class: cls, x1: (px - tick[0]) * S, y1: (py - tick[1]) * S, x2: (px + tick[0]) * S, y2: (py + tick[1]) * S }));
      }
    }
    // The whole floor's outside dimensions, when no room is chosen.
    if (oi < 0 && shown.owners.length) {
      const ob = bbox(shown.owners.flatMap((o) => o.rects));
      const outer = [ob[0] - wall, ob[1] - wall, ob[2] + 2 * wall, ob[3] + 2 * wall];
      const off = 0.35;
      const lines = [
        { axis: "x", a: outer[0], b: outer[0] + outer[2], at: outer[1] - off },
        { axis: "y", a: outer[1], b: outer[1] + outer[3], at: outer[0] - off },
      ];
      for (const d of lines) {
        const [x1, y1, x2, y2] = d.axis === "x" ? [d.a, d.at, d.b, d.at] : [d.at, d.a, d.at, d.b];
        const tick = d.axis === "x" ? [0, 0.12] : [0.12, 0];
        g.append(svg("line", { class: "le-dimline", x1: x1 * S, y1: y1 * S, x2: x2 * S, y2: y2 * S }));
        for (const [px, py] of [[x1, y1], [x2, y2]]) g.append(svg("line", { class: "le-dimline", x1: (px - tick[0]) * S, y1: (py - tick[1]) * S, x2: (px + tick[0]) * S, y2: (py + tick[1]) * S }));
        labels.push({ x: d.axis === "x" ? (d.a + d.b) / 2 : d.at, y: d.axis === "x" ? d.at : (d.a + d.b) / 2, text: this.m(d.b - d.a), cls: "dim outer" });
      }
    }
    // The building plan over the rooms, see-through (traced on top).
    this.underEl = null;
    const img = this.image(m.floor);
    if (floor.underlay && img) {
      const u = floor.underlay;
      this.underEl = svg("image", { href: img.url, x: u.x * S, y: u.y * S, width: u.w * S, height: u.w * img.ratio * S, opacity: u.opacity, preserveAspectRatio: "none", class: "le-under" });
      g.append(this.underEl);
    }
    // Furniture over the rooms.
    this.furniture(m).forEach((p, i) => {
      const sy = symbol(p, { "data-furn": i });
      if (i === this.piece) sy.classList.add("on");
      g.append(sy);
    });
    // What a tool is about to add, drawn on top (updated while dragging).
    this.ghost = svg("g", { class: "le-ghost" });
    if (this.create?.type === "rect") this.ghost.append(R(this.create.rect, { class: "le-new" }));
    if (this.create?.type === "opening") this.ghost.append(R(this.openingBox(m, this.create), { class: "le-new op" }));
    for (const pt of this.under?.pts ?? []) g.append(svg("circle", { cx: pt[0] * S, cy: pt[1] * S, r: 9, class: "le-calib" }));
    if (this.under?.pts?.length === 2) {
      const [a, z] = this.under.pts;
      g.append(svg("line", { x1: a[0] * S, y1: a[1] * S, x2: z[0] * S, y2: z[1] * S, class: "le-calib" }));
    }
    g.append(this.ghost);
    // Nudge labels that would cover each other (screen pixels).
    const mpp = this.mpp ?? 0.012;
    const placed = [];
    const rank = (l) => (l.cls.includes(" on") ? 0 : l.cls.startsWith("name") ? 2 : 1);
    labels.sort((x, y) => rank(x) - rank(y));
    for (const l of labels) {
      const w = (Math.max(44, l.text.length * 8 + 18) + 6) * mpp;
      const hh = 30 * mpp;
      for (let n = 0; n < 6; n++) {
        const hit = placed.find((p) => Math.abs(p.x - l.x) < (p.w + w) / 2 && Math.abs(p.y - l.y) < (p.h + hh) / 2);
        if (!hit) break;
        l.y = hit.y + (l.y >= hit.y ? 1 : -1) * (hit.h + hh) / 2;
      }
      placed.push({ x: l.x, y: l.y, w, h: hh });
      g.append(this.label(l));
    }
    // Labels keep their screen size (44 px targets) whatever the zoom.
    const fit = () => {
      const w = root.getBoundingClientRect().width;
      if (!w) return;
      const k = root.viewBox.baseVal.width / w;
      for (const el of root.querySelectorAll(".le-lab")) el.setAttribute("transform", `translate(${el.dataset.x} ${el.dataset.y}) scale(${k})`);
    };
    requestAnimationFrame(fit);
    if (window.ResizeObserver) new ResizeObserver(fit).observe(root);
    this.fit = fit;
    this.pointer(root, m, oi, wall);
    return root;
  }

  // Owner as plan.js draws a room.
  pseudo(o) {
    return { layout: { rects: o.rects }, elements: o.openings.map((x) => ({ ...x, adjacent: o.room ? "room" : "outside", ...(x.at === null ? { at: undefined } : {}) })) };
  }

  label({ x, y, text, cls = "", onClick = null }) {
    const w = Math.max(44, text.length * 8 + 18);
    const k = (this.mpp ?? 0.012) * S; // first guess, fixed after layout
    const grp = svg("g", { class: `le-lab ${cls}`, transform: `translate(${x * S} ${y * S}) scale(${k})`, "data-x": x * S, "data-y": y * S });
    if (onClick) {
      grp.setAttribute("role", "button");
      grp.setAttribute("tabindex", "0");
      grp.append(svg("rect", { class: "hit", x: -Math.max(w, 64) / 2, y: -22, width: Math.max(w, 64), height: 44 }));
      grp.addEventListener("click", (ev) => { ev.stopPropagation(); onClick(); });
      grp.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); onClick(); } });
    }
    grp.append(svg("rect", { class: "bg", x: -w / 2, y: -13, width: w, height: 26, rx: 13 }));
    const tx = svg("text", { y: 5 });
    tx.textContent = text;
    grp.append(tx);
    return grp;
  }

  // Dimension lines of the selected owner: width and depth of every part,
  // each opening's distance from its corner.
  dims(m, oi, labels) {
    const o = m.owners[oi];
    const g = [];
    const e = this.edit;
    const px = (n) => n * (this.mpp ?? 0.012);
    o.rects.forEach((q, r) => {
      for (const axis of ["x", "y"]) {
        const v = axis === "x" ? q[2] : q[3];
        const sure = o.fixed.has(`${r}${axis === "x" ? "w" : "d"}`);
        const on = e?.type === "size" && e.rect === r && e.axis === axis;
        // Width along the north side, depth along the west side.
        const at = axis === "x" ? q[1] + px(24) : q[0] + px(40);
        const x = axis === "x" ? q[0] + q[2] / 2 : at;
        const y = axis === "x" ? at : q[1] + q[3] / 2;
        g.push({ axis, a: axis === "x" ? q[0] : q[1], b: axis === "x" ? q[0] + q[2] : q[1] + q[3], at, sure, on });
        labels.push({ x, y, text: `${sure ? "✓ " : ""}${this.m(v)}`, cls: `dim ${sure ? "sure" : ""} ${on ? "on" : ""}`,
          onClick: () => this.openSize(this.current(), oi, r, axis) });
      }
    });
    for (const x of o.openings) {
      const c = centreOf(x, o.rects);
      const r = hostRect(o.rects, x.side, c);
      const [a, b] = span(o.rects[r], x.side);
      const ref = x.ref ?? "start";
      const from = ref === "end" ? b : a;
      const to = ref === "end" ? c + x.width / 2 : c - x.width / 2;
      const q = o.rects[r];
      const hor = x.side === "N" || x.side === "S";
      const line = x.side === "N" ? q[1] + px(60) : x.side === "S" ? q[1] + q[3] - px(24) : x.side === "W" ? q[0] + px(110) : q[0] + q[2] - px(40);
      const on = e?.type === "opening" && e.id === x.id;
      g.push({ axis: hor ? "x" : "y", a: Math.min(from, to), b: Math.max(from, to), at: line, sure: x.fixed, on, op: true });
      const mid = (from + to) / 2;
      labels.push({ x: hor ? mid : line, y: hor ? line : mid, text: `${x.fixed ? "✓ " : ""}${this.m(Math.abs(to - from))}`,
        cls: `dim op ${x.fixed ? "sure" : ""} ${on ? "on" : ""}`, onClick: () => this.openOpening(this.current(), oi, x.id) });
    }
    return g;
  }

  // ── List below the drawing (also the way in without hitting a label) ──
  dimList(m, oi) {
    const t = this.t;
    const o = m.owners[oi];
    const items = [];
    o.rects.forEach((q, r) => {
      for (const axis of ["x", "y"]) {
        const sure = o.fixed.has(`${r}${axis === "x" ? "w" : "d"}`);
        items.push(h("button", { class: `chip le-item ${sure ? "sure" : ""}`, onclick: () => this.openSize(m, oi, r, axis) },
          icon(axis === "x" ? "arrow-left-right" : "arrow-up-down"),
          `${o.rects.length > 1 ? `${t.le_part(r + 1)} · ` : ""}${axis === "x" ? t.le_width : t.le_depth} ${this.m(axis === "x" ? q[2] : q[3])}`,
          sure ? icon("lock-outline") : null));
      }
    });
    for (const x of o.openings) {
      items.push(h("button", { class: `chip le-item ${x.fixed ? "sure" : ""}`, onclick: () => this.openOpening(m, oi, x.id) },
        icon(x.kind === "door" ? "door" : "window-closed-variant"),
        `${x.name || t.le_kind[x.kind]} · ${t.pl_sides[x.side]} · ${this.m(gapOf(x, o.rects))}`,
        x.fixed ? icon("lock-outline") : null));
    }
    const area = areaOf(o);
    return h("div", { class: "le-list" },
      h("div", { class: "le-name" }, h("b", {}, o.name ?? t.le_space), h("span", { class: "muted" },
        ` · ${this.hl.fmt(area, 2, " m²")}${o.room && o.area && Math.abs(o.area - area) > 0.05 ? ` (${t.le_stored} ${this.hl.fmt(o.area, 2, " m²")})` : ""}`)),
      h("div", { class: "chips" }, items));
  }

  // ── Bottom sheet: value, reference, locks, what moves ──────────────────
  sheet(m, res) {
    const t = this.t;
    const e = this.edit;
    const o = m.owners[e.owner];
    const redo = () => this.s.rerender();
    const toggle = (key, label) => h("button", { class: `chip ${e[key] ? "on" : ""}`, "aria-pressed": String(!!e[key]),
      onclick: () => { e[key] = !e[key]; redo(); } }, icon(e[key] ? "lock-outline" : "lock-open-variant-outline"), label);
    let title;
    let refs;
    let locks;
    if (e.type === "size") {
      const [a, b] = e.axis === "x" ? ["W", "E"] : ["N", "S"];
      title = `${o.name ?? t.le_space}${o.rects.length > 1 ? ` · ${t.le_part(e.rect + 1)}` : ""} · ${e.axis === "x" ? t.le_width : t.le_depth}`;
      refs = [["start", t.le_keep[a]], ["end", t.le_keep[b]]];
      locks = [toggle("lock", t.le_confirm_size), toggle("lockA", t.le_fixed[a]), toggle("lockB", t.le_fixed[b])];
    } else {
      const x = o.openings.find((p) => p.id === e.id);
      const hor = x.side === "N" || x.side === "S";
      title = `${o.name ?? t.le_space} · ${x.name || t.le_kind[x.kind]} (${t.pl_sides[x.side]})`;
      refs = [["start", t.le_from[hor ? "W" : "N"]], ["end", t.le_from[hor ? "E" : "S"]]];
      locks = [toggle("lock", t.le_confirm_op)];
    }
    const input = h("input", { class: "text le-input", type: "text", inputmode: "decimal", enterkeyhint: "done", autocomplete: "off",
      value: e.text ?? this.hl.fmt(e.value, 2), dataset: { k: "le-v" },
      oninput: (ev) => { e.text = ev.target.value; clearTimeout(this._typing); this._typing = setTimeout(redo, 500); },
      onkeydown: (ev) => { if (ev.key === "Enter") { ev.preventDefault(); clearTimeout(this._typing); redo(); } } });
    const setRef = (v) => {
      // Switching the reference keeps the typed value (for openings: the
      // same opening measured from the other corner).
      if (e.type === "opening" && e.text === null) {
        const x = o.openings.find((p) => p.id === e.id);
        e.value = gapOf({ ...x, ref: v }, o.rects);
      }
      e.ref = v;
      redo();
    };
    const body = [
      h("div", { class: "le-sh-head" }, h("b", { class: "grow" }, title),
        h("button", { class: "icon-btn", title: t.le_cancel, onclick: () => { this.edit = null; redo(); } }, icon("close"))),
      h("div", { class: "le-row" },
        h("label", { class: "le-val" }, h("span", { class: "muted small" }, e.type === "size" ? t.le_measured : t.le_gap), h("span", { class: "num" }, input, h("span", { class: "muted" }, "m"))),
        h("div", { class: "segment" }, refs.map(([v, l]) => h("button", { class: e.ref === v ? "active" : "", onclick: () => setRef(v) }, l)))),
      h("div", { class: "chips le-locks" }, locks),
    ];
    if (res.bad) body.push(h("div", { class: "st-note bad" }, icon("alert-circle-outline"), t.le_bad));
    else body.push(this.changes(m, res));
    const conflicts = !res.bad && res.conflicts.length;
    body.push(h("div", { class: "le-actions" },
      e.type === "opening" ? h("button", { class: "chip act warn le-del", disabled: this.busy, onclick: () => this.removeOpening(m, e.owner, e.id) }, icon("delete-outline"), t.le_remove) : null,
      h("button", { class: "chip act", onclick: () => { this.edit = null; redo(); } }, t.le_cancel),
      h("button", { class: `chip act ${conflicts ? "warn" : "primary"}`, disabled: res.bad || this.busy, onclick: () => this.apply(m, res) },
        icon(conflicts ? "alert-outline" : "check"), conflicts ? t.le_force : t.le_apply)));
    return h("div", { class: "le-sheet" }, body);
  }

  changes(m, res) {
    const t = this.t;
    const e = this.edit;
    const name = (oi) => m.owners[oi].name ?? t.le_space;
    const opName = (oi, id) => { const x = m.owners[oi].openings.find((p) => p.id === id); return x?.name || t.le_kind[x?.kind] || id; };
    const out = [];
    if (res.conflicts.length) {
      const seen = new Set();
      const lines = res.conflicts.map((c) => {
        const text = c.kind === "reference" ? t.le_c_reference(name(c.owner))
          : c.kind === "edge" ? t.le_c_edge(name(c.owner), t.pl_sides[c.side], this.cm(c.delta))
          : c.kind === "size" ? t.le_c_size
          : c.kind === "clash" ? t.le_c_clash(name(c.owner), t.pl_sides[c.side])
          : c.kind === "small" ? t.le_c_small(name(c.owner))
          : c.kind === "opening" ? t.le_c_opening(name(c.owner), opName(c.owner, c.id), this.cm(c.delta))
          : t.le_c_outside(opName(c.owner, c.id));
        if (seen.has(text)) return null;
        seen.add(text);
        return h("li", {}, text);
      }).filter(Boolean);
      out.push(h("div", { class: "st-note bad le-warn" }, icon("alert-outline"), h("div", {}, h("b", {}, t.le_warn), h("ul", {}, lines))));
    }
    // Per owner and part: new size, or how far it shifted.
    const rows = [];
    res.model.owners.forEach((n, oi) => {
      const b = m.owners[oi];
      n.rects.forEach((q, r) => {
        const p = b.rects[r];
        const bits = [];
        let big = false;
        const dw = q[2] - p[2];
        const dd = q[3] - p[3];
        if (Math.abs(dw) > 1e-6) bits.push(`${t.le_width} ${this.m(p[2])} → ${this.m(q[2])} (${this.cm(dw)})`);
        if (Math.abs(dd) > 1e-6) bits.push(`${t.le_depth} ${this.m(p[3])} → ${this.m(q[3])} (${this.cm(dd)})`);
        const dx = q[0] - p[0];
        const dy = q[1] - p[1];
        if (!bits.length && (Math.abs(dx) > 1e-6 || Math.abs(dy) > 1e-6)) bits.push(t.le_shift(this.cm(Math.abs(dx) > Math.abs(dy) ? dx : dy), Math.abs(dx) > Math.abs(dy) ? t.le_ew : t.le_ns));
        for (const v of [dw, dd, dx, dy]) if (Math.abs(v) >= BIG - 1e-6) big = true;
        if (!bits.length) return;
        const own = oi === e.owner && (e.type !== "size" || r === e.rect);
        rows.push(h("li", { class: big && !own ? "le-big" : "" }, h("b", {}, name(oi)), b.rects.length > 1 ? ` · ${t.le_part(r + 1)}` : "", `: ${bits.join(", ")}`));
      });
    });
    for (const x of res.openings) {
      if (Math.abs(x.delta) < 0.005 && !(e.type === "opening" && x.id === e.id)) continue;
      const big = Math.abs(x.delta) >= BIG - 1e-6 && !(e.type === "opening" && x.id === e.id);
      rows.push(h("li", { class: big ? "le-big" : "" }, h("b", {}, name(x.owner)), ` · ${opName(x.owner, x.id)}: ${t.le_op_moved(this.cm(x.delta))}`));
    }
    out.push(h("div", { class: "le-changes" }, h("div", { class: "muted small" }, t.le_changes),
      rows.length ? h("ul", {}, rows) : h("div", { class: "muted" }, t.le_none)));
    if (res.areas.length) {
      out.push(h("div", { class: "le-areas" }, res.areas.map((a) => h("button", { class: `chip ${a.on ? "on" : ""}`, "aria-pressed": String(a.on),
        onclick: () => {
          e.areas ??= new Set(res.areas.filter((x) => x.on).map((x) => x.room));
          if (a.on) e.areas.delete(a.room); else e.areas.add(a.room);
          this.s.rerender();
        } }, icon(a.on ? "checkbox-marked-outline" : "checkbox-blank-outline"),
        t.le_area(a.name, a.stored ? this.hl.fmt(a.stored, 2, " m²") : "–", this.hl.fmt(a.to, 2, " m²"))))));
    }
    return h("div", {}, out);
  }

  // ── Tools ──────────────────────────────────────────────────────────────
  setTool(k) {
    this.tool = k;
    this.piece = null;
    this.create = null;
    this.edit = null;
    this.s.rerender();
  }

  keys() {
    if (this._keys) return;
    this._keys = (ev) => {
      if (!this.root?.isConnected) return;
      const typing = ev.composedPath().some((el) => ["INPUT", "SELECT", "TEXTAREA"].includes(el.tagName));
      if (ev.key === "Escape") {
        if (this.under?.mode) { this.under.mode = null; this.under.pts = []; } else if (this.edit || this.create || this.piece !== null || this.under) { this.edit = null; this.create = null; this.piece = null; this.under = null; } else this.tool = "select";
        this.s.rerender();
        return;
      }
      if (typing || ev.altKey) return;
      if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === "z") { ev.preventDefault(); this.revert(); return; }
      if (ev.ctrlKey || ev.metaKey) return;
      const tools = { v: "select", r: "room", f: "window", w: "window", t: "door", d: "door", m: "furniture" };
      if (this.piece !== null && (ev.key === "r" || ev.key === "Delete" || ev.key === "Backspace")) {
        ev.preventDefault();
        const m = this.current();
        if (ev.key === "r") { const pc = this.furniture(m)[this.piece]; this.savePiece(m, rotated(pc, rectAt(m, [pc.x + pc.w / 2, pc.y + pc.d / 2]))); }
        else this.removePiece(m);
      } else if (tools[ev.key]) this.setTool(tools[ev.key]);
      else if (ev.key === "+") this.zoom(1 / 1.3);
      else if (ev.key === "-") this.zoom(1.3);
      else if ((ev.key === "Delete" || ev.key === "Backspace") && this.edit?.type === "opening") {
        ev.preventDefault();
        this.removeOpening(this.current(), this.edit.owner, this.edit.id);
      }
    };
    window.addEventListener("keydown", this._keys);
  }

  // ── View: zoom and pan ─────────────────────────────────────────────────
  toPlan(ev) {
    const ctm = this.root.getScreenCTM();
    if (!ctm) return [0, 0];
    const p = new DOMPoint(ev.clientX, ev.clientY).matrixTransform(ctm.inverse());
    return [p.x / S, p.y / S];
  }

  // Metres per screen pixel as the view is now.
  px() {
    const w = this.root?.getBoundingClientRect().width;
    return w ? this.root.viewBox.baseVal.width / S / w : 0.012;
  }

  setVb(vb) {
    this.view = { key: this.viewKey, vb };
    this.root.setAttribute("viewBox", vb.map((v) => v * S).join(" "));
    this.fit?.();
  }

  zoom(f, at = null) {
    if (!this.root) return;
    const vb = [...(this.view?.vb ?? this.baseVb)];
    const c = at ?? [vb[0] + vb[2] / 2, vb[1] + vb[3] / 2];
    const k = Math.min(200, Math.max(1, vb[2] * f)) / vb[2];
    this.setVb([c[0] - (c[0] - vb[0]) * k, c[1] - (c[1] - vb[1]) * k, vb[2] * k, vb[3] * k]);
  }

  clearGhost() {
    this.ghost?.replaceChildren();
  }

  ghostLabel(x, y, text) {
    this.ghost.append(this.label({ x, y, text, cls: "dim on" }));
    this.fit?.();
  }

  // Rectangle of an opening through its wall (create: {owner, rect, side, a, b, gap, ref, width}).
  openingBox(m, c) {
    const q = m.owners[c.owner].rects[c.rect];
    const width = parse(c.text?.width ?? c.width) ?? c.width;
    const gap = parse(c.text?.gap ?? c.gap) ?? c.gap;
    const centre = c.ref === "end" ? c.b - gap - width / 2 : c.a + gap + width / 2;
    const e = coord(q, c.side);
    const d = this.wall ?? 0.3;
    if (c.side === "N") return [centre - width / 2, e - d, width, d];
    if (c.side === "S") return [centre - width / 2, e, width, d];
    if (c.side === "W") return [e - d, centre - width / 2, d, width];
    return [e, centre - width / 2, d, width];
  }

  // ── Pointer: select, drag walls and openings, pan, draw, place ────────
  pointer(root, m, oi, wall) {
    this.wall = wall;
    const hor = (side) => side === "N" || side === "S";
    const pts = new Map();
    let act = null;
    const step = (ev) => (ev.shiftKey ? FINE : GRID);
    const two = () => [...pts.values()];
    const dist = () => { const [a, b] = two(); return Math.hypot(a[0] - b[0], a[1] - b[1]) || 1; };
    const centre = () => { const [a, b] = two(); return this.toPlan({ clientX: (a[0] + b[0]) / 2, clientY: (a[1] + b[1]) / 2 }); };
    const vbNow = () => [...(this.view?.vb ?? this.baseVb)];
    root.addEventListener("wheel", (ev) => { ev.preventDefault(); this.zoom(ev.deltaY > 0 ? 1.15 : 1 / 1.15, this.toPlan(ev)); }, { passive: false });
    root.addEventListener("pointerdown", (ev) => {
      if (ev.target.closest?.(".le-lab[role=button]")) return;
      if (ev.pointerType === "mouse" && ev.button !== 0 && ev.button !== 1) return;
      pts.set(ev.pointerId, [ev.clientX, ev.clientY]);
      root.setPointerCapture?.(ev.pointerId);
      if (pts.size === 2) {
        act = { type: "pinch", vb: vbNow(), d: dist(), c: centre() };
        this.clearGhost();
        return;
      }
      const p = this.toPlan(ev);
      const tol = 10 * this.px();
      const start = { x: ev.clientX, y: ev.clientY, p, vb: vbNow(), mpp: this.px() };
      if (ev.button === 1) act = { type: "pan", ...start };
      else if (this.under?.mode === "move") act = { type: "umove", ...start, u: { ...this.floors().find((f) => f.id === m.floor).underlay } };
      else if (this.under?.mode === "calib") act = { type: "calib", ...start };
      else if (this.tool === "room") act = { type: "rect", ...start, a: snapPoint(m, p, tol, wall, step(ev)) };
      else if (this.tool === "furniture") act = { type: "furn-new", ...start };
      else if (this.tool !== "select") act = { type: "place", ...start };
      else {
        const opEl = ev.target.closest?.("[data-op]");
        const pieces = this.furniture(m);
        let fi = -1;
        if (!opEl) for (let i = pieces.length - 1; i >= 0; i--) if (inPiece(pieces[i], p)) { fi = i; break; }
        const hit = oi >= 0 && !opEl ? edgeAt(m, p, tol, wall, oi) : null;
        if (opEl && +opEl.dataset.owner === oi) {
          const x = m.owners[oi].openings.find((y) => y.id === opEl.dataset.op);
          act = { type: "op", ...start, id: opEl.dataset.op, side: x?.side, box: [opEl.x.baseVal.value / S, opEl.y.baseVal.value / S, opEl.width.baseVal.value / S, opEl.height.baseVal.value / S] };
        } else if (fi >= 0) act = { type: "furn", ...start, i: fi };
        else if (hit) act = { type: "edge", ...start, hit };
        else act = { type: "press", ...start };
      }
      if (act.type === "op" || act.type === "edge" || act.type === "furn") ev.preventDefault();
    });
    root.addEventListener("pointermove", (ev) => {
      if (pts.has(ev.pointerId)) pts.set(ev.pointerId, [ev.clientX, ev.clientY]);
      if (!act) {
        if (this.tool === "window" || this.tool === "door") this.hoverOpening(m, this.toPlan(ev), wall);
        return;
      }
      if (act.type === "pinch") {
        if (pts.size < 2) return;
        const k = act.d / dist();
        const vb = act.vb;
        const w = Math.min(200, Math.max(1, vb[2] * k)) / vb[2];
        this.setVb([act.c[0] - (act.c[0] - vb[0]) * w, act.c[1] - (act.c[1] - vb[1]) * w, vb[2] * w, vb[3] * w]);
        return;
      }
      const moved = Math.hypot(ev.clientX - act.x, ev.clientY - act.y) > 4;
      if (act.type === "press" && moved) act.type = "pan";
      if (act.type === "pan") {
        const dx = (ev.clientX - act.x) * act.mpp;
        const dy = (ev.clientY - act.y) * act.mpp;
        this.setVb([act.vb[0] - dx, act.vb[1] - dy, act.vb[2], act.vb[3]]);
        return;
      }
      const p = this.toPlan(ev);
      this.clearGhost();
      if (act.type === "rect") {
        act.q = rectOf(act.a, snapPoint(m, p, 10 * this.px(), wall, step(ev)));
        this.ghost.append(R(act.q, { class: "le-new" }));
        this.ghostLabel(act.q[0] + act.q[2] / 2, act.q[1] + act.q[3] / 2, `${this.m(act.q[2])} × ${this.m(act.q[3])}`);
      } else if (act.type === "edge" && moved) {
        const { hit } = act;
        const q = m.owners[hit.owner].rects[hit.rect];
        act.delta = snap(hor(hit.side) ? p[1] - act.p[1] : p[0] - act.p[0], step(ev));
        const c = coord(q, hit.side) + act.delta;
        const [a, b] = span(q, hit.side);
        const [x1, y1, x2, y2] = hor(hit.side) ? [a, c, b, c] : [c, a, c, b];
        this.ghost.append(svg("line", { class: "le-drag", x1: x1 * S, y1: y1 * S, x2: x2 * S, y2: y2 * S }));
        const size = (hor(hit.side) ? q[3] : q[2]) + (hit.side === "E" || hit.side === "S" ? act.delta : -act.delta);
        this.ghostLabel(hor(hit.side) ? (a + b) / 2 : c, hor(hit.side) ? c : (a + b) / 2, this.m(size));
      } else if (act.type === "umove" && moved && this.underEl) {
        act.to = { ...act.u, x: Math.round((act.u.x + p[0] - act.p[0]) * 1000) / 1000, y: Math.round((act.u.y + p[1] - act.p[1]) * 1000) / 1000 };
        this.underEl.setAttribute("x", act.to.x * S);
        this.underEl.setAttribute("y", act.to.y * S);
      } else if (act.type === "furn" && moved) {
        const piece = this.furniture(m)[act.i];
        const dx = p[0] - act.p[0];
        const dy = p[1] - act.p[1];
        const q = rectAt(m, [piece.x + piece.w / 2 + dx, piece.y + piece.d / 2 + dy]);
        act.to = movedPiece(piece, dx, dy, q, step(ev));
        const sy = symbol(act.to);
        sy.classList.add("on");
        this.ghost.append(sy);
      } else if (act.type === "op" && moved) {
        act.delta = snap(hor(act.side) ? p[0] - act.p[0] : p[1] - act.p[1], step(ev));
        const b = [...act.box];
        b[hor(act.side) ? 0 : 1] += act.delta;
        this.ghost.append(R(b, { class: "le-new op" }));
        this.ghostLabel(b[0] + b[2] / 2, b[1] + b[3] / 2 + (hor(act.side) ? -0.45 : 0), this.cm(act.delta));
      }
    });
    const end = (ev) => {
      pts.delete(ev.pointerId);
      const a = act;
      if (!a) return;
      if (a.type === "pinch") { if (!pts.size) act = null; return; }
      act = null;
      const p = this.toPlan(ev);
      if (a.type === "press") {
        const hit = ownerAt(m, p);
        this.owner = hit >= 0 ? m.owners[hit].key : null;
        this.piece = null;
        this.edit = null;
        this.create = null;
        this.s.rerender();
      } else if (a.type === "rect") {
        if (a.q && a.q[2] >= 0.3 && a.q[3] >= 0.3) this.openCreateRect(m, a.q);
        else this.clearGhost();
      } else if (a.type === "umove") {
        if (a.to) this.saveUnderlay(m, a.to);
      } else if (a.type === "calib") {
        const u = this.under;
        u.pts = u.pts.length >= 2 ? [p] : [...u.pts, p];
        this.s.rerender();
      } else if (a.type === "furn") {
        if (a.to) this.savePiece(m, a.to, a.i);
        else { this.piece = a.i; this.edit = null; this.create = null; this.s.rerender(); }
      } else if (a.type === "furn-new") {
        const piece = placeAt(this.furnType, p, rectAt(m, p));
        const list = this.furniture(m);
        this.savePiece(m, piece, list.length);
      } else if (a.type === "place") {
        const hit = edgeAt(m, p, 14 * this.px(), wall);
        if (hit) this.openCreateOpening(m, hit);
      } else if (a.type === "edge") {
        if (Math.abs(a.delta ?? 0) < 1e-6) this.clearGhost();
        else this.dragSize(m, a.hit, a.delta);
      } else if (a.type === "op") {
        if (Math.abs(a.delta ?? 0) < 1e-6) this.openOpening(m, oi, a.id);
        else this.dragOpening(m, oi, a.id, a.delta);
      }
    };
    root.addEventListener("pointerup", end);
    root.addEventListener("pointercancel", (ev) => { pts.delete(ev.pointerId); act = null; this.clearGhost(); });
    root.addEventListener("pointerleave", () => { if (!act && this.tool !== "select" && this.tool !== "room") this.clearGhost(); });
  }

  hoverOpening(m, p, wall) {
    this.clearGhost();
    const hit = edgeAt(m, p, 14 * this.px(), wall);
    if (!hit) return;
    const width = DEFAULT_SIZE[this.tool][0];
    const o = m.owners[hit.owner];
    const pl = placeOpening(o.rects, hit, width);
    this.ghost.append(R(this.openingBox(m, { ...hit, gap: pl.gap, ref: "start", width }), { class: "le-new op" }));
  }

  // A dragged wall: its new size, the wall opposite stays.
  dragSize(m, hit, delta) {
    const hor = hit.side === "N" || hit.side === "S";
    const q = m.owners[hit.owner].rects[hit.rect];
    const axis = hor ? "y" : "x";
    const grow = hit.side === "E" || hit.side === "S" ? delta : -delta;
    const value = Math.round(((axis === "x" ? q[2] : q[3]) + grow) * 1000) / 1000;
    this.openSize(m, hit.owner, hit.rect, axis, { value, ref: hit.side === "E" || hit.side === "S" ? "start" : "end" });
    this.autoApply(m);
  }

  // A dragged opening: its new distance from the corner it is measured from.
  dragOpening(m, oi, id, delta) {
    const x = m.owners[oi].openings.find((y) => y.id === id);
    const ref = x.ref ?? "start";
    const gap = gapOf({ ...x, ref }, m.owners[oi].rects) + (ref === "end" ? -delta : delta);
    this.openOpening(m, oi, id, { value: Math.round(gap * 1000) / 1000 });
    this.autoApply(m);
  }

  // Without a conflict a drag is saved at once (undo brings it back);
  // otherwise the sheet shows what would move.
  autoApply(m) {
    const res = this.outcome(m);
    if (!res.bad && !res.conflicts.length) this.apply(m, res);
    else this.s.rerender();
  }

  // ── Creating: a room or space, an opening, the north ───────────────────
  unplaced() {
    const placed = new Set(this.hl.planRooms().filter((r) => r.layout?.rects?.length).map((r) => r.id));
    return (this.s.cfg?.rooms ?? []).filter((r) => !placed.has(r.id));
  }

  openCreateRect(m, q) {
    const free = this.unplaced();
    const own = m.owners.filter((o) => o.room);
    this.edit = null;
    this.create = { type: "rect", rect: q, text: {}, mode: free.length ? "place" : own.length ? "append" : "space",
      room: free[0]?.id ?? null, part: own[0]?.room ?? null, name: "" };
    this.s.rerender();
  }

  openCreateOpening(m, hit) {
    const kind = this.tool;
    const data = this.hl.data;
    const [width, height] = DEFAULT_SIZE[kind];
    const o = m.owners[hit.owner];
    const pl = placeOpening(o.rects, hit, width);
    const nb = beyond(m, hit);
    const other = nb >= 0 ? m.owners[nb] : null;
    const adjacent = !other ? "outside" : other.room ? "room" : "unheated";
    const rd = o.room ? data.rooms?.[o.room] : null;
    const wallEl = o.room ? wallOn(data, rd, hit.side, adjacent, other?.room ?? null) : null;
    const canWall = !!o.room && adjacent === "outside" && !wallEl && !hasLooseWalls(data, rd);
    this.edit = null;
    this.create = { type: "opening", kind, owner: hit.owner, rect: hit.rect, side: hit.side, a: hit.a, b: hit.b, width, height,
      gap: pl.gap, ref: "start", text: {}, construction: usualConstruction(data, kind), adjacent, other: other?.room ?? null,
      otherName: other?.name ?? null, within: wallEl?.id ?? null, canWall, makeWall: canWall,
      wallConstruction: usualConstruction(data, "wall"), loose: !!o.room && adjacent === "outside" && !wallEl && !canWall };
    this.s.rerender();
  }

  openNorth() {
    this.edit = null;
    this.create = { type: "north", value: this.hl.data.house.north ?? 0, text: {} };
    this.s.rerender();
  }

  createSheet(m) {
    const t = this.t;
    const c = this.create;
    const redo = () => this.s.rerender();
    const close = () => { this.create = null; redo(); };
    const num = (k, label, unit = "m") => h("label", { class: "le-val" }, h("span", { class: "muted small" }, label),
      h("span", { class: "num" }, h("input", { class: "text le-input", type: "text", inputmode: "decimal", autocomplete: "off",
        value: c.text[k] ?? this.hl.fmt(c[k] ?? 0, unit === "°" ? 0 : 2), dataset: { k: `le-c-${k}` },
        oninput: (ev) => { c.text[k] = ev.target.value; clearTimeout(this._typing); this._typing = setTimeout(redo, 500); } }),
        h("span", { class: "muted" }, unit)));
    const val = (k) => (c.text[k] === undefined ? c[k] : parse(c.text[k]));
    const pick = (options, value, onchange) => h("select", { class: "text le-select", onchange: (ev) => { onchange(ev.target.value); redo(); } },
      options.map(([v, l]) => h("option", { value: v, selected: v === value }, l)));
    let title;
    const body = [];
    let ok = true;
    if (c.type === "rect") {
      c.w ??= c.rect[2];
      c.d ??= c.rect[3];
      const w = val("w");
      const d = val("d");
      if (w && d) c.rect = [c.rect[0], c.rect[1], w, d];
      ok = !!(w >= 0.3 && d >= 0.3);
      title = t.le_new_area(this.m(c.rect[2]), this.m(c.rect[3]));
      const free = this.unplaced();
      const own = m.owners.filter((o) => o.room);
      const modes = [["place", free.length], ["append", own.length], ["space", true]].filter(([, on]) => on).map(([k]) => k);
      body.push(h("div", { class: "le-row" }, num("w", t.le_width), num("d", t.le_depth)),
        h("div", { class: "segment" }, modes.map((k) => h("button", { class: c.mode === k ? "active" : "", onclick: () => { c.mode = k; redo(); } }, t.le_mode[k]))));
      if (c.mode === "place") body.push(pick(free.map((r) => [r.id, r.name]), c.room, (v) => { c.room = v; }), h("div", { class: "hint" }, t.le_place_hint));
      else if (c.mode === "append") body.push(pick(own.map((o) => [o.room, o.name]), c.part, (v) => { c.part = v; }), h("div", { class: "hint" }, t.le_append_hint));
      else body.push(h("label", { class: "le-val" }, h("span", { class: "muted small" }, t.le_space_name),
        h("input", { class: "text", type: "text", value: c.name, placeholder: t.le_space_eg, oninput: (ev) => { c.name = ev.target.value; } })));
    } else if (c.type === "opening") {
      const o = m.owners[c.owner];
      const hor = c.side === "N" || c.side === "S";
      title = `${t.le_kind[c.kind]} · ${o.name ?? t.le_space} · ${t.pl_sides[c.side]}`;
      const width = val("width");
      const height = val("height");
      const gap = val("gap");
      ok = !!(width >= 0.1 && height >= 0.1 && gap !== null && gap >= 0 && gap + width <= c.b - c.a + 0.005);
      body.push(h("div", { class: "le-row" }, num("width", t.le_width), num("height", t.le_height)),
        h("div", { class: "le-row" }, num("gap", t.le_gap),
          h("div", { class: "segment" }, [["start", t.le_from[hor ? "W" : "N"]], ["end", t.le_from[hor ? "E" : "S"]]].map(([v, l]) =>
            h("button", { class: c.ref === v ? "active" : "", onclick: () => {
              // The same place measured from the other corner.
              const g = val("gap") ?? c.gap;
              c.gap = Math.round((c.b - c.a - g - (val("width") ?? c.width)) * 1000) / 1000;
              delete c.text.gap;
              c.ref = v;
              redo();
            } }, l)))));
      if (o.room) {
        const cons = (this.hl.data.house.constructions ?? []).filter((x) => x.kind === c.kind);
        if (!cons.length) {
          ok = false;
          body.push(h("div", { class: "st-note bad" }, icon("alert-circle-outline"), t.le_no_construction(t.le_kind[c.kind])));
        } else body.push(h("label", { class: "le-val" }, h("span", { class: "muted small" }, t.le_construction),
          pick(cons.map((x) => [x.id, x.name]), c.construction, (v) => { c.construction = v; })));
        if (c.adjacent === "room") body.push(h("div", { class: "hint" }, t.le_between(c.otherName)));
        if (c.canWall && c.wallConstruction) {
          const walls = (this.hl.data.house.constructions ?? []).filter((x) => x.kind === "wall");
          body.push(h("button", { class: `chip ${c.makeWall ? "on" : ""}`, "aria-pressed": String(c.makeWall), onclick: () => { c.makeWall = !c.makeWall; redo(); } },
            icon(c.makeWall ? "checkbox-marked-outline" : "checkbox-blank-outline"), t.le_make_wall(this.m(c.b - c.a))));
          if (c.makeWall) body.push(pick(walls.map((x) => [x.id, x.name]), c.wallConstruction, (v) => { c.wallConstruction = v; }));
        }
        if (c.loose) body.push(h("div", { class: "hint" }, t.le_loose_walls));
      }
    } else {
      title = t.le_north_title;
      const v = val("value");
      ok = v !== null && v >= -180 && v <= 180;
      body.push(num("value", t.le_north_angle, "°"), h("div", { class: "hint" }, t.le_north_hint));
    }
    return h("div", { class: "le-sheet" },
      h("div", { class: "le-sh-head" }, h("b", { class: "grow" }, title), h("button", { class: "icon-btn", title: t.le_cancel, onclick: close }, icon("close"))),
      ...body,
      h("div", { class: "le-actions" },
        h("button", { class: "chip act", onclick: close }, t.le_cancel),
        h("button", { class: "chip act primary", disabled: !ok || this.busy, onclick: () => this.saveCreate(m) }, icon("check"), c.type === "north" ? t.le_apply : t.le_create)));
  }

  saveCreate(m) {
    const t = this.t;
    const c = this.create;
    const r3 = (v) => Math.round(v * 1000) / 1000;
    const val = (k) => (c.text[k] === undefined ? c[k] : parse(c.text[k]));
    const floors = this.floors();
    let payload;
    let back;
    if (c.type === "rect") {
      const q = c.rect.map(r3);
      if (c.mode === "place") {
        const has = !!this.hl.data.rooms?.[c.room];
        payload = { rooms: { [c.room]: { layout: { floor: m.floor, rects: [q] }, ...(has ? {} : { area: Math.round(q[2] * q[3] * 100) / 100 }) } } };
        back = { rooms: { [c.room]: { layout: null } } };
      } else if (c.mode === "append") {
        const o = m.owners.find((x) => x.room === c.part);
        const fixed = [...o.fixed].sort();
        payload = { rooms: { [c.part]: { layout: { floor: m.floor, rects: [...o.rects, q], fixed } } } };
        back = { rooms: { [c.part]: { layout: { floor: m.floor, rects: o.rects, fixed } } } };
      } else {
        payload = { rooms: {}, floors: floors.map((f) => (f.id === m.floor ? { ...f, spaces: [...(f.spaces ?? []), { name: c.name.trim() || t.le_space, rects: [q] }] } : f)) };
        back = { rooms: {}, floors };
      }
    } else if (c.type === "opening") {
      const o = m.owners[c.owner];
      const width = r3(val("width"));
      const height = r3(val("height"));
      const at = atFromGap(o.rects, c.side, c.a, c.b, val("gap"), c.ref, width);
      if (o.room) {
        const add = [];
        let within = c.within;
        if (c.canWall && c.makeWall && c.wallConstruction) {
          within = newId("e");
          add.push({ id: within, construction: c.wallConstruction, adjacent: "outside", side: c.side, width: r3(c.b - c.a) });
        }
        add.push({ id: newId("e"), construction: c.construction, adjacent: c.adjacent, ...(c.adjacent === "room" ? { room: c.other } : {}),
          width, height, side: c.side, at, ref: c.ref, ...(within ? { within } : {}) });
        payload = { rooms: { [o.room]: { add } } };
        back = { rooms: { [o.room]: { remove: add.map((e) => e.id) } } };
      } else {
        payload = { rooms: {}, floors: floors.map((f) => (f.id === m.floor ? { ...f, spaces: f.spaces.map((sp, i) => (i === o.space
          ? { ...sp, openings: [...(sp.openings ?? []), { kind: c.kind, side: c.side, width, height, at, ref: c.ref }] } : sp)) } : f)) };
        back = { rooms: {}, floors };
      }
    } else {
      payload = { rooms: {}, north: val("value") };
      back = { rooms: {}, north: this.hl.data.house.north ?? 0 };
    }
    this.send(payload, () => {
      this.undo.push(back);
      if (this.undo.length > 20) this.undo.shift();
      if (c.type === "rect" && c.mode !== "space") this.owner = `r:${c.mode === "place" ? c.room : c.part}`;
      this.create = null;
      this.s.panel.toast(t.le_saved);
    });
  }

  removeOpening(m, oi, id) {
    const o = m.owners[oi];
    let payload;
    let back;
    if (o.room) {
      const els = this.hl.data.rooms?.[o.room]?.elements ?? [];
      const gone = els.filter((e) => e.id === id || e.within === id);
      payload = { rooms: { [o.room]: { remove: [id] } } };
      back = { rooms: { [o.room]: { add: gone } } };
    } else {
      const floors = this.floors();
      const k = Number(id.slice(1));
      payload = { rooms: {}, floors: floors.map((f) => (f.id === m.floor ? { ...f, spaces: f.spaces.map((sp, i) => (i === o.space
        ? { ...sp, openings: (sp.openings ?? []).filter((_, j) => j !== k) } : sp)) } : f)) };
      back = { rooms: {}, floors };
    }
    this.send(payload, () => {
      this.undo.push(back);
      this.edit = null;
      this.s.panel.toast(this.t.le_removed);
    });
  }

  // ── Furniture ──────────────────────────────────────────────────────────
  saveFurniture(m, list, select, toast) {
    const floors = this.floors();
    const payload = { rooms: {}, floors: floors.map((f) => (f.id === m.floor ? { ...f, furniture: list } : f)) };
    this.send(payload, () => {
      this.undo.push({ rooms: {}, floors });
      if (this.undo.length > 20) this.undo.shift();
      this.piece = select;
      this.s.panel.toast(toast ?? this.t.le_saved);
    });
  }

  // ``i`` the piece's index (one past the end: a new one).
  savePiece(m, piece, i = this.piece) {
    const list = [...this.furniture(m)];
    list[i] = piece;
    this.saveFurniture(m, list, i);
  }

  removePiece(m) {
    const list = this.furniture(m).filter((_, j) => j !== this.piece);
    this.saveFurniture(m, list, null, this.t.le_removed);
  }

  pieceSheet(m) {
    const t = this.t;
    const p = this.furniture(m)[this.piece];
    const k = KINDS[p.type];
    const close = () => { this.piece = null; this.s.rerender(); };
    const field = (key, label, value) => h("label", { class: "le-val" }, h("span", { class: "muted small" }, label),
      h("span", { class: "num" }, h("input", { class: "text le-input", type: "text", inputmode: "decimal", autocomplete: "off",
        value: this.hl.fmt(value, 2), dataset: { k: `le-f-${key}` },
        onchange: (ev) => {
          const v = parse(ev.target.value);
          if (v === null || v < (key === "h" ? 0.02 : 0.1) || v > 20) return;
          const next = { ...p };
          if (key === "h") next.h = v;
          else if (key === "len") { if (p.rot % 180 === 0) next.w = v; else next.d = v; }
          else if (p.rot % 180 === 0) next.d = v;
          else next.w = v;
          this.savePiece(m, next);
        } }), h("span", { class: "muted" }, "m")));
    const [len, dep] = p.rot % 180 === 0 ? [p.w, p.d] : [p.d, p.w];
    // What it does to the heat: against a wall, over the floor.
    const q = rectAt(m, [p.x + p.w / 2, p.y + p.d / 2]);
    const back = backOf(p);
    const gap = q ? { N: p.y - q[1], S: q[1] + q[3] - p.y - p.d, W: p.x - q[0], E: q[0] + q[2] - p.x - p.w }[back] : 99;
    const notes = [];
    if (k.rsi >= 0.5 && gap <= TOUCH) notes.push(t.fu_wall_note(this.hl.fmt(k.rsi, 2)));
    const cover = k.cover ?? 0;
    if (cover) notes.push(t.fu_floor_note(this.hl.fmt(footprint(p) * cover, 1)));
    return h("div", { class: "le-sheet" },
      h("div", { class: "le-sh-head" }, icon(k.icon), h("b", { class: "grow" }, t.fu_types[p.type]), h("button", { class: "icon-btn", title: t.le_close, onclick: close }, icon("close"))),
      h("select", { class: "text le-select", onchange: (ev) => {
        const kind = KINDS[ev.target.value];
        const [w, d] = p.rot % 180 === 0 ? [kind.w, kind.d] : [kind.d, kind.w];
        const { h: _h, flip: _f, ...rest } = p;
        this.savePiece(m, { ...rest, type: ev.target.value, w, d, x: p.x + (p.w - w) / 2, y: p.y + (p.d - d) / 2 });
      } }, GROUPS.map((g, i) => h("optgroup", { label: t.fu_groups[i] }, g.map((x) => h("option", { value: x, selected: x === p.type }, t.fu_types[x]))))),
      ...(p.type === "stairs" ? this.stairRows(m, p) : [
        h("div", { class: "le-row" }, field("len", t.fu_length, len), field("dep", t.le_depth, dep)),
        h("div", { class: "le-row" }, field("h", t.le_height, p.h ?? k.h)),
        h("div", { class: "hint" }, t.fu_facing(t.pl_sides[{ 0: "S", 90: "W", 180: "N", 270: "E" }[p.rot]]))]),
      ...notes.map((n) => h("div", { class: "hint" }, icon("information-outline"), " ", n)),
      h("div", { class: "le-actions" },
        h("button", { class: "chip act le-del", onclick: () => this.removePiece(m) }, icon("delete-outline"), t.le_remove),
        h("button", { class: "chip act", onclick: () => this.savePiece(m, rotated(p, q)) }, icon("rotate-right"), t.fu_rotate),
        k.arm ? h("button", { class: "chip act", onclick: () => {
          const { flip: _f, ...rest } = p;
          this.savePiece(m, p.flip ? rest : { ...rest, flip: true });
        } }, icon("flip-horizontal"), t.fu_flip) : null,
        h("button", { class: "chip act", onclick: () => {
          const copy = movedPiece(p, p.rot % 180 === 0 ? p.w : 0, p.rot % 180 === 0 ? 0 : p.d, null, 0.01);
          this.savePiece(m, copy, this.furniture(m).length);
        } }, icon("content-copy"), t.fu_copy)));
  }

  // ── Stairs from flights and landings ─────────────────────────────────
  // The height the stairs on this floor climb (to the floor above).
  stairRise(m, p) {
    if (p.h) return p.h;
    const floors = this.floors();
    const i = floors.findIndex((f) => f.id === m.floor);
    const rooms = Object.values(this.hl.data?.rooms ?? {}).filter((r) => r?.layout?.floor === m.floor);
    const hs = rooms.map((r) => r.height || 2.5);
    const room = hs.length ? Math.max(...hs) : floors[i]?.height ?? 2.5;
    return Math.round((room + (i < floors.length - 1 ? 0.25 : 0)) * 100) / 100;
  }

  stairRows(m, p) {
    const t = this.t;
    const rise = this.stairRise(m, p);
    const parts = partsOf(p);
    const lay = stairLayout(p, rise);
    const save = (next) => this.savePiece(m, fitStairs({ ...p, ...next }));
    const setPart = (i, patch) => save({ parts: parts.map((s, j) => {
      if (j !== i) return { ...s };
      const out = { ...s, ...patch };
      for (const [key, v] of Object.entries(patch)) if (v === undefined) delete out[key];
      return out;
    }) });
    const num = (value, ok, set, unit = "m", placeholder = "") => h("span", { class: "num" }, h("input", {
      class: "text le-input", type: "text", inputmode: "decimal", autocomplete: "off", placeholder,
      value: value === undefined || value === null ? "" : this.hl.fmt(value, unit === "°" ? 0 : 2),
      onchange: (ev) => {
        if (ev.target.value.trim() === "") return set(undefined);
        const v = parse(ev.target.value);
        if (v !== null && ok(v)) set(v);
      } }), h("span", { class: "muted" }, unit));
    const val = (label, input) => h("label", { class: "le-val" }, h("span", { class: "muted small" }, label), input);
    const pick = (value, options, set) => h("select", { class: "text le-select", onchange: (ev) => set(ev.target.value) },
      Object.entries(options).map(([k, label]) => h("option", { value: k, selected: k === value }, label)));
    const centre = [p.x + p.w / 2, p.y + p.d / 2];
    const width = parts[0]?.width ?? 1;
    const preset = (kind) => {
      const next = stairPreset(kind, [0, 0], width, rise);
      this.savePiece(m, { ...next, x: Math.round((centre[0] - next.w / 2) * 100) / 100, y: Math.round((centre[1] - next.d / 2) * 100) / 100, ...(p.h ? { h: p.h } : {}) });
    };
    const rows = [
      h("div", { class: "hint" }, t.sr_hint),
      h("div", { class: "chips" }, Object.entries(t.sr_presets).map(([kind, label]) =>
        h("button", { class: "chip", onclick: () => preset(kind) }, label))),
      h("div", { class: "le-row" }, val(t.sr_rise, num(p.h, (v) => v >= 0.2 && v <= 5, (v) => save({ h: v }), "m", this.hl.fmt(rise, 2)))),
    ];
    lay.forEach((s, i) => {
      const landing = s.kind === "landing";
      const own = parts[i].sx !== undefined;
      rows.push(h("div", { class: "le-part" },
        h("div", { class: "le-sh-head" }, h("b", { class: "grow" }, `${i + 1} · ${t.sr_kinds[s.kind]}`),
          h("span", { class: "muted small" }, landing ? `${this.hl.fmt(s.z0, 2)} m` : `${this.hl.fmt(s.z0, 2)} → ${this.hl.fmt(s.z1, 2)} m · ${Math.max(1, Math.round(Math.abs(s.z1 - s.z0) / 0.18))} ${t.sr_steps}`),
          parts.length > 1 ? h("button", { class: "icon-btn", title: t.le_remove, onclick: () => save({ parts: parts.filter((_, j) => j !== i).map((x, j) => (j === 0 && x.sx === undefined ? { ...x, sx: lay[i === 0 ? 1 : 0].start[0], sy: lay[i === 0 ? 1 : 0].start[1] } : x)) }) }, icon("delete-outline")) : null),
        h("div", { class: "le-row" },
          val(t.sr_kind, pick(s.kind, t.sr_kinds, (v) => setPart(i, { kind: v, ...(v === "landing" ? { len: s.width } : { z: undefined }) }))),
          val(t.sr_dir, num(s.dir, (v) => v >= -360 && v <= 360, (v) => setPart(i, { dir: ((v % 360) + 360) % 360 }), "°"))),
        h("div", { class: "chips" }, [[0, "↑"], [90, "→"], [180, "↓"], [270, "←"]].map(([d, a]) =>
          h("button", { class: `chip${s.dir === d ? " on" : ""}`, title: `${d}°`, onclick: () => setPart(i, { dir: d }) }, a))),
        h("div", { class: "le-row" },
          val(t.fu_length, num(s.len, (v) => v >= 0.2 && v <= 12, (v) => setPart(i, { len: v }))),
          val(t.sr_width, num(s.width, (v) => v >= 0.4 && v <= 6, (v) => setPart(i, { width: v })))),
        h("div", { class: "le-row" },
          landing ? val(t.sr_landing_z, num(parts[i].z, (v) => v >= 0 && v <= 8, (v) => setPart(i, { z: v }), "m", this.hl.fmt(s.z0, 2))) : null,
          val(t.sr_side, num(parts[i].side, (v) => v >= -6 && v <= 6, (v) => setPart(i, { side: v || undefined }), "m", "0"))),
        h("div", { class: "le-row" },
          val(t.sr_start_x, num(own ? p.x + parts[i].sx : undefined, (v) => Math.abs(v) < 200, (v) => setPart(i, v === undefined ? { sx: undefined, sy: undefined } : { sx: v - p.x, sy: parts[i].sy ?? s.start[1] - (parts[i].side ?? 0) * s.r[1] }), "m", this.hl.fmt(p.x + s.start[0], 2))),
          val(t.sr_start_y, num(own ? p.y + parts[i].sy : undefined, (v) => Math.abs(v) < 200, (v) => setPart(i, v === undefined ? { sx: undefined, sy: undefined } : { sy: v - p.y, sx: parts[i].sx ?? s.start[0] - (parts[i].side ?? 0) * s.r[0] }), "m", this.hl.fmt(p.y + s.start[1], 2)))),
        h("div", { class: "le-row" },
          val(t.sr_rail, pick(s.rail ?? "none", t.sr_rails, (v) => setPart(i, { rail: v }))),
          val(t.sr_below, pick(s.below ?? "closed", t.sr_open, (v) => setPart(i, { below: v }))),
          val(t.sr_above, pick(s.above ?? "open", t.sr_open, (v) => setPart(i, { above: v }))))));
    });
    const last = parts[parts.length - 1] ?? { dir: 0, width: 1 };
    const add = (kind) => save({ parts: [...parts.map((x, j) => (j === 0 && x.sx === undefined ? { ...x, sx: lay[0].start[0], sy: lay[0].start[1] } : { ...x })),
      { kind, dir: last.dir ?? 0, len: kind === "landing" ? last.width ?? 1 : 1.5, width: last.width ?? 1, rail: last.rail ?? "none", below: last.below ?? "closed", above: last.above ?? "open" }] });
    rows.push(h("div", { class: "le-actions" },
      h("button", { class: "chip act", onclick: () => add("flight"), disabled: parts.length >= 12 }, icon("plus"), t.sr_add_flight),
      h("button", { class: "chip act", onclick: () => add("landing"), disabled: parts.length >= 12 }, icon("plus"), t.sr_add_landing)));
    return rows;
  }

  // ── Building plan under the drawing ───────────────────────────────────
  // The floor's image ({url, ratio}), fetched once; null while loading or none.
  image(floor) {
    if (floor in this.images) return this.images[floor];
    this.images[floor] = null;
    this.s.hass.callWS({ type: "climate_mesh/plan_image/get", floor }).then(({ image }) => {
      if (!image) return;
      const img = new Image();
      img.onload = () => { this.images[floor] = { url: image, ratio: img.naturalHeight / img.naturalWidth }; this.s.rerender(); };
      img.src = image;
    }).catch(() => {});
    return null;
  }

  saveUnderlay(m, underlay) {
    const floors = this.floors();
    const payload = { rooms: {}, floors: floors.map((f) => {
      if (f.id !== m.floor) return f;
      const { underlay: _u, ...rest } = f;
      return underlay ? { ...rest, underlay } : rest;
    }) };
    this.send(payload, () => {
      this.undo.push({ rooms: {}, floors });
      if (this.undo.length > 20) this.undo.shift();
    });
  }

  // A picked file shrunk to a JPEG data URL that the storage takes (< 2.8 MB).
  async shrink(file) {
    const url = await new Promise((ok, bad) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = bad; r.readAsDataURL(file); });
    const img = await new Promise((ok, bad) => { const i = new Image(); i.onload = () => ok(i); i.onerror = bad; i.src = url; });
    for (const [max, q] of [[3000, 0.85], [2400, 0.8], [1800, 0.75], [1400, 0.7]]) {
      const k = Math.min(1, max / Math.max(img.naturalWidth, img.naturalHeight));
      const c = document.createElement("canvas");
      c.width = Math.round(img.naturalWidth * k);
      c.height = Math.round(img.naturalHeight * k);
      const ctx = c.getContext("2d");
      ctx.fillStyle = "#fff";
      ctx.fillRect(0, 0, c.width, c.height);
      ctx.drawImage(img, 0, 0, c.width, c.height);
      const out = c.toDataURL("image/jpeg", q);
      if (out.length < 2_800_000) return { url: out, ratio: c.height / c.width };
    }
    throw new Error("too large");
  }

  async upload(m, file) {
    const t = this.t;
    try {
      this.busy = true;
      this.s.rerender();
      const { url, ratio } = await this.shrink(file);
      await this.s.hass.callWS({ type: "climate_mesh/plan_image/set", floor: m.floor, image: url });
      this.images[m.floor] = { url, ratio };
      this.busy = false;
      // First placed over the floor's outline (outer walls).
      const floor = this.floors().find((f) => f.id === m.floor);
      const rects = m.owners.flatMap((o) => o.rects);
      const wall = floor.wall ?? 0.3;
      const b = rects.length ? bbox(rects) : [0, 0, 10, 10];
      this.saveUnderlay(m, floor.underlay ?? { x: b[0] - wall, y: b[1] - wall, w: b[2] + 2 * wall, opacity: 0.5 });
      this.under = { mode: "calib", pts: [], text: {} };
    } catch (err) {
      this.busy = false;
      this.s.panel.toast(t.le_under_failed);
      this.s.rerender();
    }
  }

  underSheet(m) {
    const t = this.t;
    const u = this.under;
    const floor = this.floors().find((f) => f.id === m.floor);
    const ul = floor.underlay;
    const img = this.images[m.floor];
    const redo = () => this.s.rerender();
    const close = () => { this.under = null; redo(); };
    const body = [];
    const file = h("input", { type: "file", accept: "image/png,image/jpeg,image/webp", class: "le-file",
      onchange: (ev) => { const f = ev.target.files?.[0]; if (f) this.upload(m, f); } });
    if (!ul || !img) {
      body.push(h("div", { class: "hint" }, t.le_under_hint), file);
    } else {
      body.push(
        h("label", { class: "le-val" }, h("span", { class: "muted small" }, t.le_under_opacity),
          h("input", { type: "range", min: 0.1, max: 1, step: 0.05, value: ul.opacity,
            oninput: (ev) => { if (this.underEl) this.underEl.setAttribute("opacity", ev.target.value); },
            onchange: (ev) => this.saveUnderlay(m, { ...ul, opacity: Number(ev.target.value) }) })),
        h("div", { class: "segment" }, [["move", t.le_under_move], ["calib", t.le_under_calib]].map(([k, label]) =>
          h("button", { class: u.mode === k ? "active" : "", onclick: () => { u.mode = u.mode === k ? null : k; u.pts = []; redo(); } }, label))),
        h("div", { class: "hint" }, u.mode === "move" ? t.le_under_move_hint : u.mode === "calib" ? t.le_under_calib_hint : t.le_under_size(this.m(ul.w), this.m(ul.w * img.ratio))));
      if (u.mode === "calib" && u.pts.length === 2) {
        const [a, z] = u.pts;
        const now = Math.hypot(z[0] - a[0], z[1] - a[1]);
        body.push(h("label", { class: "le-val" }, h("span", { class: "muted small" }, t.le_under_real(this.m(now))),
          h("span", { class: "num" }, h("input", { class: "text le-input", type: "text", inputmode: "decimal", autocomplete: "off", value: u.text.real ?? "", dataset: { k: "le-u-real" },
            oninput: (ev) => { u.text.real = ev.target.value; } }), h("span", { class: "muted" }, "m"))),
          h("button", { class: "chip act primary", disabled: !(now > 0.01), onclick: () => {
            const r = parse(u.text.real ?? "");
            if (!(r > 0.05)) return;
            // Scale about the first point, which stays where it is.
            const k = r / now;
            const r3 = (v) => Math.round(v * 1000) / 1000;
            this.saveUnderlay(m, { ...ul, x: r3(a[0] - (a[0] - ul.x) * k), y: r3(a[1] - (a[1] - ul.y) * k), w: r3(ul.w * k) });
            u.mode = "move";
            u.pts = [];
            u.text = {};
          } }, icon("check"), t.le_apply));
      }
      body.push(h("div", { class: "le-actions" },
        h("button", { class: "chip act le-del", onclick: async () => {
          await this.s.hass.callWS({ type: "climate_mesh/plan_image/set", floor: m.floor, image: null });
          this.images[m.floor] = null;
          this.under = null;
          this.saveUnderlay(m, null);
        } }, icon("delete-outline"), t.le_remove),
        h("label", { class: "chip act le-file-btn" }, icon("image-plus"), t.le_under_other, file)));
    }
    return h("div", { class: "le-sheet" },
      h("div", { class: "le-sh-head" }, h("b", { class: "grow" }, t.le_under_title), h("button", { class: "icon-btn", title: t.le_close, onclick: close }, icon("close"))),
      ...body);
  }
}
