// Plan editor page of the heat-load editor (iPad-sized): tap a room, tap a
// dimension, type what the tape measure says. The geometry rules live in
// layout-edit.js; this file draws, asks and saves through
// `climate_mesh/heat_load/layout`. Only the plan changes, never the heat
// load's elements (an area change is offered separately).
import { h, icon } from "./util.js";
import { BIG, areaOf, bbox, centreOf, gapOf, hostRect, model, patch, plan, span } from "./layout-edit.js";
import { openings } from "./plan.js";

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
  openSize(m, oi, rect, axis) {
    const o = m.owners[oi];
    const q = o.rects[rect];
    const [a, b] = axis === "x" ? ["W", "E"] : ["N", "S"];
    // Keep the wall that is already confirmed, else the last choice.
    const fixA = o.fixed.has(`${rect}${a}`);
    const fixB = o.fixed.has(`${rect}${b}`);
    const ref = fixB && !fixA ? "end" : fixA ? "start" : localStorage.getItem(`climate_mesh_le_ref_${axis}`) ?? "start";
    this.edit = { type: "size", owner: oi, rect, axis, value: axis === "x" ? q[2] : q[3], text: null, ref,
      lock: o.fixed.has(`${rect}${axis === "x" ? "w" : "d"}`), lockA: fixA, lockB: fixB, areas: null };
    this.s.rerender();
  }

  openOpening(m, oi, id) {
    const o = m.owners[oi];
    const x = o.openings.find((p) => p.id === id);
    const ref = x.ref ?? "start";
    this.edit = { type: "opening", owner: oi, id, value: gapOf({ ...x, ref }, o.rects), text: null, ref, lock: x.fixed, areas: null };
    this.s.rerender();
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
      h("button", { class: "chip act", onclick: () => s.go("heat_load", { kind: "house" }) }, icon("close"), t.le_close),
    ]);
    const m = this.current();
    if (!m) return [...out, h("p", { class: "empty" }, t.pl_no_floors)];
    if (this.edit && !m.owners[this.edit.owner]) this.edit = null;
    const oi = this.ownerIndex(m);
    const res = this.edit ? this.outcome(m) : null;
    const pick = (f) => { this.floorId = f.id; this.owner = null; this.edit = null; s.rerender(); };
    out.push(
      h("div", { class: "hint" }, t.le_hint),
      h("div", { class: "le-ctl" },
        h("div", { class: "segment" }, floors.map((f) => h("button", { class: f.id === this.floorId ? "active" : "", onclick: () => pick(f) }, f.name))),
        this.owner ? h("button", { class: "chip act", onclick: () => { this.owner = null; this.edit = null; s.rerender(); } }, icon("arrow-expand-all"), t.le_whole) : null,
        this.busy ? h("ha-circular-progress", { indeterminate: true, size: "small" }) : null),
      h("div", { class: `le-work ${this.edit ? "editing" : ""}` },
        h("div", { class: "le-main" },
          h("div", { class: "pl-view le-view" }, this.drawing(m, oi, res)),
          oi >= 0 ? this.dimList(m, oi) : h("p", { class: "empty" }, t.le_pick)),
        this.edit ? this.sheet(m, res) : null),
    );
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
    const pad = oi >= 0 ? Math.max(1.2, wall + 0.6) : wall + 0.7;
    const vb = [b[0] - pad, b[1] - pad, b[2] + 2 * pad, b[3] + 2 * pad];
    // Metres per screen pixel, guessed from the window (fixed after layout).
    const wide = window.innerWidth >= 1100;
    const availW = Math.max(300, window.innerWidth - 370 - (wide && this.edit ? 376 : 0));
    const availH = Math.max(240, window.innerHeight * (this.edit && !wide ? 0.42 : 0.62));
    this.mpp = 1 / Math.min(availW / vb[2], availH / vb[3]);
    const root = svg("svg", { class: "pl-svg le-svg", viewBox: vb.map((v) => v * S).join(" "), role: "img" });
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
      const select = () => { this.owner = o.key; this.edit = null; this.s.rerender(); };
      grp.addEventListener("click", select);
      grp.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); select(); } });
      g.append(grp);
      // Where it was, while a change is previewed.
      if (moved) for (const q of before.rects) g.append(R(q, { class: "le-was" }));
      for (const x of openings(this.pseudo(o), o.room ? 0.15 : wall)) g.append(R(x.b, { class: `pl-op ${x.el.kind} ${x.el.fixed ? "fixed" : ""}` }));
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
      const k = (vb[2] * S) / w;
      for (const el of root.querySelectorAll(".le-lab")) el.setAttribute("transform", `translate(${el.dataset.x} ${el.dataset.y}) scale(${k})`);
    };
    requestAnimationFrame(fit);
    if (window.ResizeObserver) new ResizeObserver(fit).observe(root);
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
}
