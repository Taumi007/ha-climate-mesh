// Heat-load editor (desktop only): house constructions and every room's
// envelope, calculated by core/heat_load.py through
// `climate_mesh/heat_load/*`. Saved in .storage, no reload.
import { h, icon } from "./util.js";
import { drawFloor, glazed, planRooms, roomArea, SIDE_KEYS } from "./plan.js";
import { PlanEditor } from "./plan-editor.js";

const KINDS = ["wall", "window", "door", "ceiling", "floor", "roof"];
const KIND_ICON = {
  wall: "wall", window: "window-closed-variant", door: "door", ceiling: "format-vertical-align-top",
  floor: "format-vertical-align-bottom", roof: "home-roof",
};
const ADJ = ["outside", "ground", "unheated", "fixed"];
const RSI = { wall: 0.13, window: 0.13, door: 0.13, ceiling: 0.1, roof: 0.1, floor: 0.17 };
const AIR_CHANGES = [0.3, 0.5, 0.7, 1.0];
const BRIDGES = [0.05, 0.1, 0.15];

const clone = (v) => JSON.parse(JSON.stringify(v ?? null));
const newId = (p) => `${p}${Date.now().toString(36)}${Math.random().toString(36).slice(2, 5)}`;
// Time-weighted mean of a numeric history between start and end (seconds).
const timeMean = (list, start, end) => {
  let sum = 0;
  let span = 0;
  for (let i = 0; i < (list?.length ?? 0); i++) {
    const v = Number(list[i].s);
    const from = Math.max(list[i].lu ?? start, start);
    const to = Math.min(list[i + 1]?.lu ?? end, end);
    if (!Number.isFinite(v) || to <= from) continue;
    sum += v * (to - from);
    span += to - from;
  }
  return span > 0 ? sum / span : null;
};
// Outer diameters of common pipes (steel DN, copper), mm.
const PIPE_SIZES = [["DN10 (17,2)", 17.2], ["DN15 (21,3)", 21.3], ["DN20 (26,9)", 26.9], ["DN25 (33,7)", 33.7],
  ["DN32 (42,4)", 42.4], ["DN40 (48,3)", 48.3], ["DN50 (60,3)", 60.3],
  ["Cu 12", 12], ["Cu 15", 15], ["Cu 18", 18], ["Cu 22", 22], ["Cu 28", 28], ["Cu 35", 35]];
const numOrNull = (v) => (v === "" || v === null || v === undefined ? null : Number(v));

export class HeatLoadView {
  constructor(settings) {
    this.s = settings;
    this.data = null; // payload of climate_mesh/heat_load/get
    this.draft = null;
    this.preview = null;
    this.problem = null; // why the draft cannot be calculated yet
    this._timer = null;
    this._seq = 0;
    this.draftFor = null; // room the draft belongs to
    this.saveState = null; // room autosave: pending | saved | error
    this.saveError = null;
    this._saveTimer = null;
    this._saveSeq = 0;
    this.editor = new PlanEditor(this);
  }

  get t() {
    return this.s.t;
  }

  get fmt() {
    return this.s.panel.fmt;
  }

  get sel() {
    return this.s.sel ?? { kind: "house" };
  }

  async load() {
    try {
      this.data = await this.s.hass.callWS({ type: "climate_mesh/heat_load/get" });
      this._fetched = Date.now();
    } catch (err) {
      this.s.error = this.s.errorText(err);
    }
    this.startDraft();
    this.s.rerender();
  }

  // ── Draft ───────────────────────────────────────────────────────────────
  startDraft() {
    this.preview = null;
    this.problem = null;
    this.saveState = null;
    this.saveError = null;
    if (!this.data) return;
    const sel = this.sel;
    this.draftFor = sel.kind === "room" ? sel.id : null;
    if (sel.kind === "construction") {
      const c = this.data.house.constructions.find((x) => x.id === sel.id);
      this.draft = c ? clone(c) : { id: newId("c"), name: "", kind: sel.newKind ?? "wall", u: null, layers: [], isNew: true };
    } else if (sel.kind === "room") {
      const stored = this.data.rooms[sel.id];
      this.draft = clone(stored) ?? { area: null, height: 2.5, air_change: 0.5, design_temp: null, elements: [] };
      if (stored) this.schedulePreview(0);
    } else {
      const { constructions, ...rest } = this.data.house;
      this.draft = clone(rest);
    }
  }

  // A room's heat load saves itself shortly after each change (its tab in
  // the room page has no save button); house data and constructions wait
  // for the save bar.
  change(redraw = true) {
    if (this.sel.kind === "room") {
      this.schedulePreview();
      this.scheduleSave();
    } else {
      this.s.dirty = true;
      this.s.error = null;
    }
    if (redraw) this.s.rerender();
  }

  scheduleSave(ms = 800) {
    clearTimeout(this._saveTimer);
    this.saveState = "pending";
    this._saveTimer = setTimeout(() => this.autoSave(), ms);
  }

  async autoSave() {
    this._saveTimer = null;
    const sel = this.sel;
    if (sel.kind !== "room" || !this.draft || this.draftFor !== sel.id) return;
    const seq = ++this._saveSeq;
    try {
      const data = await this.s.hass.callWS({ type: "climate_mesh/heat_load/room", room_id: sel.id, data: this.payloadRoom() });
      if (seq !== this._saveSeq) return;
      this.data = data;
      this.saveState = "saved";
      this.saveError = null;
    } catch (err) {
      if (seq !== this._saveSeq) return;
      this.saveState = "error";
      this.saveError = this.errorText(err);
    }
    this.s.rerender();
  }

  // Save a pending room change now (before the page changes).
  flush() {
    if (!this._saveTimer) return;
    clearTimeout(this._saveTimer);
    this.autoSave();
  }

  schedulePreview(ms = 250) {
    clearTimeout(this._timer);
    this._timer = setTimeout(() => this.runPreview(), ms);
  }

  async runPreview() {
    const sel = this.sel;
    if (sel.kind !== "room" || !this.draft) return;
    const seq = ++this._seq;
    try {
      const res = await this.s.hass.callWS({ type: "climate_mesh/heat_load/preview", room_id: sel.id, data: this.payloadRoom() });
      if (seq !== this._seq) return;
      this.preview = res;
      this.problem = null;
    } catch (err) {
      if (seq !== this._seq) return;
      this.preview = null;
      this.problem = this.errorText(err);
    }
    this.s.rerender();
  }

  payloadRoom() {
    const d = this.draft;
    return { ...d, elements: d.elements.map((e) => {
      const out = { ...e };
      for (const k of Object.keys(out)) if (out[k] === null || out[k] === "") delete out[k];
      return out;
    }) };
  }

  errorText(err) {
    const t = this.t;
    const code = err?.code;
    const what = t.hl_err[code] ?? code;
    if (!err?.message || err.message === code) return what;
    const detail = err.message.replace(/^[a-z_]+/, (w) => t.hl_fields[w] ?? w);
    return `${what}: ${detail}`;
  }

  // ── Saving ──────────────────────────────────────────────────────────────
  async save() {
    const sel = this.sel;
    const hass = this.s.hass;
    let msg;
    if (sel.kind === "room") msg = { type: "climate_mesh/heat_load/room", room_id: sel.id, data: this.payloadRoom() };
    else {
      const house = { ...this.data.house, constructions: [...this.data.house.constructions] };
      if (sel.kind === "construction") {
        const { isNew, ...c } = this.draft;
        if (!c.name.trim()) c.name = this.t.hl_kinds[c.kind];
        const i = house.constructions.findIndex((x) => x.id === c.id);
        if (i >= 0) house.constructions[i] = c;
        else house.constructions.push(c);
      } else {
        // Values removed in the draft (the roof) go away on save too.
        for (const k of Object.keys(house)) if (k !== "constructions" && !(k in this.draft)) delete house[k];
        Object.assign(house, this.draft);
      }
      msg = { type: "climate_mesh/heat_load/house", house };
    }
    await this.send(msg, sel.kind === "construction" ? { kind: "construction", id: this.draft.id } : sel);
  }

  async send(msg, next) {
    try {
      this.data = await this.s.hass.callWS(msg);
    } catch (err) {
      this.s.error = this.errorText(err);
      this.s.rerender();
      return;
    }
    this.s.dirty = false;
    this.s.sel = next;
    this.startDraft();
    this.s.panel.toast(this.t.st_saved);
    this.s.rerender();
  }

  async removeConstruction() {
    const house = { ...this.data.house, constructions: this.data.house.constructions.filter((c) => c.id !== this.draft.id) };
    await this.send({ type: "climate_mesh/heat_load/house", house }, { kind: "house" });
  }

  // Delete a room's heat load (the room's own settings stay as they are).
  async removeRoom() {
    clearTimeout(this._saveTimer);
    this._saveTimer = null;
    ++this._saveSeq;
    try {
      this.data = await this.s.hass.callWS({ type: "climate_mesh/heat_load/room", room_id: this.sel.id, data: null });
    } catch (err) {
      this.saveState = "error";
      this.saveError = this.errorText(err);
      this.s.rerender();
      return;
    }
    this.startDraft();
    this.s.panel.toast(this.t.st_saved);
    this.s.rerender();
  }

  // ── Helpers ─────────────────────────────────────────────────────────────
  construction(id) {
    if (this.sel.kind === "construction" && this.draft?.id === id) return this.draft;
    return this.data.house.constructions.find((c) => c.id === id);
  }

  // U value as the backend computes it (EN ISO 6946), for the construction page.
  uValue(c, exterior) {
    const mats = this.data.materials;
    let layers = 0;
    for (const l of c.layers ?? []) {
      const m = mats[l.material] ?? {};
      const lam = l.lambda ?? m.lambda;
      if (m.r !== undefined && l.lambda === undefined) layers += m.r;
      else if (lam && l.d) layers += l.d / 1000 / lam;
    }
    if (c.u) return 1 / (1 / c.u + layers);
    if (!layers) return null;
    const rsi = RSI[c.kind] ?? 0.13;
    return 1 / (rsi + layers + (exterior ? 0.04 : rsi));
  }

  usedIn(cid) {
    return Object.entries(this.data.rooms).filter(([, r]) => r.elements.some((e) => e.construction === cid)).map(([id]) => id);
  }

  roomArea(id) {
    return this.data.rooms[id]?.area ?? null;
  }

  W(v) {
    return v === null || v === undefined ? "–" : this.fmt(v, 0, " W");
  }

  // ── Tree ────────────────────────────────────────────────────────────────
  tree() {
    const t = this.t;
    const s = this.s;
    if (!this.data) {
      if (!this._loading) this._loading = this.load().finally(() => (this._loading = null));
      return h("div", { class: "st-col st-tree" }, h("p", { class: "empty" }, t.loading));
    }
    const sel = this.sel;
    const active = (kind, id) => sel.kind === kind && (id === undefined || sel.id === id);
    const res = this.data.results;
    const total = Object.values(res).reduce((a, r) => a + (r.design?.total ?? 0), 0);
    const out = [
      h("button", { class: `st-node ${active("house") ? "active" : ""}`, onclick: () => s.go("heat_load", { kind: "house" }) },
        icon("home-thermometer-outline"), h("span", { class: "grow name" }, t.hl_house),
        h("span", { class: "pct" }, total ? this.W(total) : "")),
      h("h4", {}, t.hl_constructions, h("span", { class: "grow" }),
        h("button", { class: "mini", title: t.hl_add_construction, onclick: () => s.go("heat_load", { kind: "construction", id: null }) }, icon("plus"))),
    ];
    const cons = [...this.data.house.constructions].sort((a, b) => KINDS.indexOf(a.kind) - KINDS.indexOf(b.kind) || a.name.localeCompare(b.name));
    if (!cons.length) out.push(h("div", { class: "st-none" }, t.hl_no_constructions));
    for (const c of cons) {
      const u = this.data.u[c.id]?.exterior;
      out.push(h("button", { class: `st-node ${active("construction", c.id) ? "active" : ""}`, onclick: () => s.go("heat_load", { kind: "construction", id: c.id }) },
        icon(KIND_ICON[c.kind]), h("span", { class: "grow name" }, c.name),
        h("span", { class: "pct" }, u ? `U ${this.fmt(u, 2)}` : "")));
    }
    return h("div", { class: "st-col st-tree" }, out);
  }

  // ── Pages ───────────────────────────────────────────────────────────────
  page() {
    if (!this.data || !this.draft) return [h("p", { class: "empty" }, this.t.loading)];
    const kind = this.sel.kind;
    if (kind === "construction") return this.constructionPage();
    return this.housePage();
  }

  head(title, sub, extra = []) {
    const t = this.t;
    const s = this.s;
    return [
      h("div", { class: "st-head" }, h("div", { class: "grow" }, h("h2", {}, title), sub ? h("div", { class: "muted small" }, sub) : null), ...extra),
      s.error ? h("div", { class: "st-note bad" }, icon("alert-circle-outline"), s.error) : null,
      s.dirty ? h("div", { class: "st-note save" }, icon("information-outline"), h("span", { class: "grow" }, t.hl_unsaved),
        h("button", { class: "chip act", onclick: () => { s.dirty = false; s.error = null; this.startDraft(); s.rerender(); } }, t.st_discard),
        h("button", { class: "chip act primary", onclick: () => this.save() }, icon("content-save-outline"), t.st_save)) : null,
    ];
  }

  num(value, set, { step = "any", min, max, placeholder = "", unit = "", width = "", k } = {}) {
    return h("div", { class: "num" },
      h("input", { class: `text ${width}`, type: "number", inputmode: "decimal", step, min, max, value: value ?? "", placeholder,
        dataset: k ? { k } : {}, onchange: (e) => set(numOrNull(e.target.value)) }),
      unit ? h("span", { class: "muted" }, unit) : null);
  }

  housePage() {
    const t = this.t;
    const d = this.draft;
    const set = (key) => (v) => { d[key] = v; this.change(); };
    const out = this.head(t.hl_house, t.hl_house_sub);
    out.push(this.s.card("home-thermometer-outline", t.hl_basics, [
      this.s.row(t.hl_design_outdoor, this.num(d.design_outdoor, set("design_outdoor"), { step: 1, min: -40, max: 10, unit: "°C", k: "do" }), t.hl_design_outdoor_help),
      this.s.row(t.hl_bridge, h("div", { class: "hl-inline" },
        h("div", { class: "segment small" }, BRIDGES.map((b) => h("button", { class: d.bridge === b ? "active" : "", onclick: () => set("bridge")(b) }, this.fmt(b, 2)))),
        this.num(d.bridge, set("bridge"), { step: 0.01, min: 0, max: 0.5, unit: "W/m²K", width: "short", k: "br" })), t.hl_bridge_help),
      this.s.row(t.hl_unheated, this.num(d.unheated, set("unheated"), { step: 0.1, min: 0, max: 1, width: "short", k: "ub" }), t.hl_unheated_help),
      this.s.row(t.hl_ground, this.num(d.ground, set("ground"), { step: 1, min: -5, max: 20, unit: "°C", width: "short", k: "gr" }), t.hl_ground_help),
      this.s.row(t.hl_north, this.num(d.north, set("north"), { step: 1, min: -180, max: 180, unit: "°", width: "short", k: "no" }), t.hl_north_help),
    ]));
    out.push(this.pipesCard(d));
    // Window insulation behind the shutters: in for the winter, out for the summer.
    const ins = this.s.panel?.desc?.hub?.window_insulation;
    const st = ins && this.s.hass.states[ins];
    if (st) {
      const on = st.state === "on";
      out.push(this.s.card("window-shutter-cog", t.hl_insulation, [
        h("div", { class: "hint" }, t.hl_insulation_hint((st.attributes.constructions ?? []).join(", "))),
        this.s.row(t.hl_insulation_state, h("div", { class: "segment small" },
          h("button", { class: on ? "active" : "", onclick: () => this.s.hass.callService("switch", "turn_on", { entity_id: ins }) }, t.hl_insulation_in),
          h("button", { class: on ? "" : "active", onclick: () => this.s.hass.callService("switch", "turn_off", { entity_id: ins }) }, t.hl_insulation_out))),
      ]));
    }
    return out;
  }

  // Heating pipes as heat sources (core/pipes.py): where they run, how
  // thick and insulated, which circuit and which rooms they feed. Live heat
  // from the hub's pipe sensor.
  pipesCard(d) {
    const t = this.t;
    const runs = d.pipes ?? (d.pipes = []);
    const rooms = this.s.cfg.rooms;
    const st = this.s.panel?.desc?.hub?.pipe_heat && this.s.hass.states[this.s.panel.desc.hub.pipe_heat];
    const live = Object.fromEntries((st?.attributes?.items ?? []).map((x) => [x.id, x]));
    const opt = (value, label, cur) => h("option", { value, selected: value === cur }, label);
    const seg = (cur, values, labels, set) => h("div", { class: "segment small" },
      values.map((v, i) => h("button", { class: cur === v ? "active" : "", onclick: () => set(v) }, labels[i])));
    const body = [h("div", { class: "hint" }, t.pp_hint)];
    if (st) {
      const a = st.attributes;
      body.push(h("div", { class: "hl-inline" }, h("b", {}, this.W(Number(st.state) || 0)),
        h("span", { class: "muted small" }, t.pp_live(this.W(a.in_rooms ?? 0), this.W(a.elsewhere ?? 0),
          a.unexplained === null || a.unexplained === undefined ? "–" : this.W(a.unexplained)))));
    }
    runs.forEach((p, i) => {
      const set = (key) => (v) => { if (v === null || v === "") delete p[key]; else p[key] = v; this.change(); };
      const l = live[p.id];
      const inRoom = !!p.room;
      const feeds = new Set(p.feeds ?? []);
      body.push(h("div", { class: "pp-run" },
        h("div", { class: "hl-inline" },
          h("input", { class: "text", value: p.name ?? "", placeholder: t.pp_name, dataset: { k: `pn${i}` }, onchange: (e) => set("name")(e.target.value) }),
          h("span", { class: "grow" }),
          l ? h("span", { class: `pill ${l.moving ? "warn" : "ok"}` }, this.W(l.heat)) : null,
          h("button", { class: "icon-btn", title: t.st_remove, onclick: () => { runs.splice(i, 1); this.change(); } }, icon("close"))),
        l ? h("div", { class: "muted small" }, t.pp_state(l.reason, l.water?.supply, l.water?.return, l.ambient, this.fmt)) : null,
        this.s.row(t.pp_room, h("select", { class: "text", dataset: { k: `pr${i}` }, onchange: (e) => set("room")(e.target.value) },
          opt("", t.pp_room_none, p.room ?? ""), ...rooms.map((r) => opt(r.id, r.name, p.room ?? "")))),
        inRoom ? null : this.s.row(t.pp_ambient, h("div", { class: "hl-inline" },
          this.num(p.ambient ?? 15, set("ambient"), { step: 0.5, min: -20, max: 40, unit: "°C", width: "short", k: `pa${i}` }),
          h("input", { class: "text", value: p.ambient_entity ?? "", placeholder: "sensor.…", dataset: { k: `pe${i}` }, onchange: (e) => set("ambient_entity")(e.target.value.trim()) })), t.pp_ambient_help),
        this.s.row(t.pp_circuit, seg(p.circuit ?? "heating", ["heating", "primary", "dhw"], [t.pp_heating, t.pp_primary, t.pp_dhw], (v) => {
          p.circuit = v; if (v === "primary") p.always = true; this.change(); })),
        (p.circuit ?? "heating") === "heating" ? null : this.s.row(t.pp_sensors, h("div", { class: "hl-inline" },
          h("input", { class: "text", value: p.supply_entity ?? "", placeholder: t.pp_supply_entity, dataset: { k: `ps${i}` }, onchange: (e) => set("supply_entity")(e.target.value.trim()) }),
          h("input", { class: "text", value: p.return_entity ?? "", placeholder: t.pp_return_entity, dataset: { k: `pt${i}` }, onchange: (e) => set("return_entity")(e.target.value.trim()) })), t.pp_sensors_help),
        this.s.row(t.pp_lines, seg(p.lines ?? "both", ["both", "supply", "return"], [t.pp_both, t.pp_supply, t.pp_return], set("lines"))),
        this.s.row(t.pp_length, this.num(p.length, set("length"), { step: 0.5, min: 0.1, max: 500, unit: "m", width: "short", k: `pl${i}` })),
        this.s.row(t.pp_size, h("div", { class: "hl-inline" },
          h("select", { class: "text", dataset: { k: `pd${i}` }, onchange: (e) => set("diameter")(numOrNull(e.target.value)) },
            ...PIPE_SIZES.map(([label, mm]) => opt(String(mm), label, String(p.diameter ?? 26.9))),
            PIPE_SIZES.some(([, mm]) => mm === (p.diameter ?? 26.9)) ? null : opt(String(p.diameter), `${this.fmt(p.diameter, 1)} mm`, String(p.diameter))),
          this.num(p.diameter ?? 26.9, set("diameter"), { step: 0.1, min: 6, max: 160, unit: "mm", width: "short", k: `pm${i}` })), t.pp_size_help),
        this.s.row(t.pp_insulation, seg(p.insulation ?? "none", ["none", "thin", "good"], [t.pp_ins_none, t.pp_ins_thin, t.pp_ins_good], set("insulation"))),
        (p.circuit ?? "heating") === "heating" ? this.s.row(t.pp_feeds, h("div", { class: "chips" },
          rooms.map((r) => h("button", { class: `chip ${feeds.has(r.id) ? "on" : ""}`, onclick: () => {
            if (feeds.has(r.id)) feeds.delete(r.id); else feeds.add(r.id);
            p.feeds = [...feeds]; this.change(); } }, r.name))), t.pp_feeds_help) : null,
        this.s.row(t.pp_always, seg(!!(p.always ?? p.circuit === "primary"), [false, true], [t.pp_always_no, t.pp_always_yes], set("always")), t.pp_always_help)));
    });
    body.push(h("button", { class: "chip act", onclick: () => {
      runs.push({ id: newId("p"), name: "", room: "", circuit: "heating", lines: "both", length: 5, diameter: 26.9, insulation: "none", feeds: [], always: false, ambient: 15 });
      this.change(); } }, icon("plus"), t.pp_add));
    return this.s.card("pipe", t.pp_title, body);
  }

  // Every room side by side: calculated heat load at design, at today's
  // outdoor temperature (design and actual setpoint inside), the measured
  // heat supply (mean of the last hour: own devices, shared with the
  // neighbours, net) and the heat-loss coefficient. Below: zone balances.
  overview() {
    const t = this.t;
    const s = this.s;
    const res = this.data.results;
    const byFloor = localStorage.getItem("climate_mesh_hl_group") !== "0";
    this.refreshAverage();
    this.refreshShare();
    const shared = this._share?.rooms ?? {};
    const latest = (id) => this.data.measurements?.[id]?.results?.[0] ?? null;
    const line = (r) => {
      const x = res[r.id];
      const own = this.average(r.id);
      const sh = shared[r.id];
      // A room without a heat source of its own can still get heat.
      const flow = sh && (sh.received || sh.given) ? sh.received - sh.given : null;
      const supply = own === null && flow === null ? null : (own ?? 0) + (flow ?? 0);
      const sp = x?.setpoint_now?.total ?? null;
      const m = latest(r.id);
      const hCalc = x ? x.design.h_outside + x.design.h_ventilation : null;
      return {
        r, x, area: this.roomArea(r.id), own, flow, supply, sp,
        design: x?.design.total ?? null, designNow: x?.design_now?.total ?? null,
        diff: sp !== null && supply !== null ? supply - sp : null,
        hCalc, hMeas: m?.h_outside ?? null, learned: this.learned(r.id),
        // Measured if there is a measurement, else the learned model once it is sure.
        hDiff: hCalc === null ? null : m ? m.h_outside - hCalc
          : this.learned(r.id)?.status === "learned" ? this.learned(r.id).ua - hCalc : null,
      };
    };
    const sign = (v, digits, unit) => (v > 0 ? "+" : v < 0 ? "−" : "±") + this.fmt(Math.abs(v), digits, unit);
    const pct = (d, base) => (d !== null && base > 0 ? `${d > 0 ? "+" : ""}${Math.round((d / base) * 100)} %` : "");
    const tone = (d) => (d === null ? "" : d < 0 ? "under" : "over");
    // Units live in the header; the cells stay narrow.
    const W = (v) => (v === null ? "" : this.fmt(v, 0));
    const K = (v) => (v === null ? "" : this.fmt(v, 1));
    const cells = (l) => [
      h("td", { class: "n" }, l.area ? this.fmt(l.area, 1, " m²") : ""),
      l.x ? h("td", { class: "n calc gs", title: `${this.fmt(l.x.design.inside, 1, " °C")} / ${this.fmt(l.x.design.outdoor, 1, " °C")}` }, W(l.design))
        : h("td", { class: "n calc gs muted", colspan: 3 }, t.hl_not_entered),
      l.x ? h("td", { class: "n calc", title: l.x.design_now ? `${this.fmt(l.x.design_now.inside, 1, " °C")} / ${this.fmt(l.x.design_now.outdoor, 1, " °C")}` : "" }, W(l.designNow)) : null,
      l.x ? h("td", { class: "n calc", title: l.x.setpoint_now ? `${this.fmt(l.x.setpoint_now.inside, 1, " °C")} / ${this.fmt(l.x.setpoint_now.outdoor, 1, " °C")}` : "" }, W(l.sp)) : null,
      h("td", { class: "n meas gs", title: this.supply(l.r.id) !== null ? `${t.hl_supply_instant} ${this.W(this.supply(l.r.id))}` : "" }, W(l.own)),
      h("td", { class: "n meas", title: this.flowTitle(l.r.id) }, l.flow !== null && Math.round(l.flow) !== 0 ? sign(l.flow, 0, "") : ""),
      h("td", { class: "n meas" }, W(l.supply)),
      h("td", { class: `n dev gs ${tone(l.diff)}` }, l.diff !== null ? sign(l.diff, 0, "") : ""),
      h("td", { class: `n dev ${tone(l.diff)}` }, pct(l.diff, l.sp)),
      h("td", { class: "n calc gs" }, K(l.hCalc)),
      h("td", { class: "n meas" }, K(l.hMeas)),
      h("td", { class: `n meas ${l.learned?.status === "learned" ? "" : "muted"}`, title: this.learnedTitle(l.learned) }, K(l.learned?.samples ? l.learned.ua : null)),
      h("td", { class: `n dev ${tone(l.hDiff)}` }, l.hDiff !== null ? `${sign(l.hDiff, 1, "")} (${pct(l.hDiff, l.hCalc)})` : ""),
    ];
    const sumRow = (label, ls, cls) => {
      const add = (f) => (ls.some((l) => f(l) !== null) ? ls.reduce((a, l) => a + (f(l) ?? 0), 0) : null);
      const both = ls.filter((l) => l.diff !== null);
      const diff = both.length ? add((l) => l.diff) : null;
      const spBoth = both.reduce((a, l) => a + l.sp, 0);
      const hBoth = ls.filter((l) => l.hDiff !== null);
      const hDiff = hBoth.length ? hBoth.reduce((a, l) => a + l.hDiff, 0) : null;
      const hBase = hBoth.reduce((a, l) => a + l.hCalc, 0);
      return h("tr", { class: cls },
        h("td", {}, label),
        h("td", { class: "n" }, add((l) => l.area) ? this.fmt(add((l) => l.area), 1, " m²") : ""),
        h("td", { class: "n calc gs" }, W(add((l) => l.design))),
        h("td", { class: "n calc" }, W(add((l) => l.designNow))),
        h("td", { class: "n calc" }, W(add((l) => l.sp))),
        h("td", { class: "n meas gs" }, W(add((l) => l.own))),
        h("td", { class: "n meas" }, ((f) => (f !== null && Math.round(f) !== 0 ? sign(f, 0, "") : ""))(add((l) => l.flow))),
        h("td", { class: "n meas" }, W(add((l) => l.supply))),
        h("td", { class: `n dev gs ${tone(diff)}` }, diff !== null ? sign(diff, 0, "") : ""),
        h("td", { class: `n dev ${tone(diff)}` }, pct(diff, spBoth)),
        h("td", { class: "n calc gs" }, K(add((l) => l.hCalc))),
        h("td", { class: "n meas" }, K(add((l) => l.hMeas))),
        h("td", { class: "n meas" }, K(add((l) => (l.learned?.status === "learned" ? l.learned.ua : null)))),
        h("td", { class: `n dev ${tone(hDiff)}` }, hDiff !== null ? `${sign(hDiff, 1, "")} (${pct(hDiff, hBase)})` : ""));
    };
    const roomRow = (l) => h("tr", { class: "click", onclick: () => s.go("rooms", { kind: "room", id: l.r.id, tab: "heat" }) },
      h("td", {}, l.r.name), ...cells(l));
    const all = s.cfg.rooms.slice().sort((a, b) => a.name.localeCompare(b.name)).map(line);
    const body = [];
    if (byFloor) {
      const areaFloor = new Map(s.areas.map((a) => [a.area_id, a.floor_id]));
      const groups = [...s.floors.map((f) => ({ id: f.floor_id, name: f.name })), { id: null, name: t.no_floor }];
      const multi = groups.filter((g) => all.some((l) => (areaFloor.get(l.r.data.area) ?? null) === g.id)).length > 1;
      for (const g of groups) {
        const ls = all.filter((l) => (areaFloor.get(l.r.data.area) ?? null) === g.id);
        if (!ls.length) continue;
        body.push(h("tr", { class: "floor" }, h("td", { colspan: 14 }, g.name)));
        body.push(...ls.map(roomRow));
        if (multi && ls.length > 1) body.push(sumRow(`${t.hl_subtotal} ${g.name}`, ls, "sub"));
      }
    } else body.push(...all.map(roomRow));
    const ins = [...new Set(all.filter((l) => l.x).map((l) => l.x.design.inside))];
    const designIn = ins.length === 1 ? this.fmt(ins[0], 0) : t.hl_design_short;
    const outdoor = this.data.outdoor;
    const out = outdoor === null || outdoor === undefined ? "–" : this.fmt(outdoor, 1);
    const th = (main, sub, cls = "") => h("th", { class: `n ${cls}` }, main, sub ? h("span", { class: "thsub" }, sub) : null);
    const group = (label, span, cls, ico) => h("th", { colspan: span, class: `grp ${cls}` }, ico ? icon(ico) : null, label);
    return s.card("table", t.hl_overview, [
      h("div", { class: "hl-tools" }, h("div", { class: "segment small" },
        [[true, t.hl_by_floor], [false, t.hl_alpha]].map(([v, l]) => h("button", { class: byFloor === v ? "active" : "",
          onclick: () => { localStorage.setItem("climate_mesh_hl_group", v ? "1" : "0"); s.rerender(); } }, l)))),
      h("div", { class: "hl-scroll" }, h("table", { class: "hl-table hl-ov" },
        h("thead", {},
          h("tr", {}, h("th", { colspan: 2 }),
            group(t.hl_g_load, 3, "calc gs", "calculator-variant-outline"),
            group(`${t.hl_c_supply} · ${t.hl_avg_1h}`, 3, "meas gs", "gauge"),
            group(t.hl_deviation, 2, "dev gs", "plus-minus-variant"),
            group(t.hl_g_h, 4, "hk gs", "home-export-outline")),
          h("tr", {},
            h("th", {}, t.room), th(t.hl_area),
            th(t.hl_c_design, `${this.fmt(this.data.house.design_outdoor, 0)} / ${designIn} °C`, "gs"),
            th(t.hl_c_today, `${out} / ${designIn} °C`),
            th(t.hl_c_setpoint, `${out} °C / ${t.hl_setpoint_short}`),
            th(t.hl_c_own, "", "gs"), th(t.hl_c_neighbours), th(t.hl_c_net),
            th("W", t.hl_vs_setpoint, "gs"), th("%"),
            th(t.hl_c_calc, "", "gs"), th(t.hl_c_meas), th(t.hl_c_learned), th(t.hl_c_dev))),
        h("tbody", {}, body),
        h("tfoot", {}, sumRow(t.hl_total, all, "total")))),
      this.zones(),
      h("div", { class: "hint" }, t.hl_overview_hint),
    ]);
  }

  // Rooms joined through open connections compared as a whole: no
  // assumption on how the heat spreads inside the zone.
  // ── Heat demand of the next 24 h (core/forecast.py, hub sensor) ────────
  forecastCard() {
    const t = this.t;
    const s = this.s;
    const ent = s.panel.desc?.hub?.heat_demand_forecast;
    const st = ent && s.hass.states[ent];
    if (!ent) return null;
    const f = st?.attributes ?? {};
    const hours = f.hours ?? [];
    if (!hours.length) {
      return s.card("weather-snowy-heavy", t.fc_title, [h("div", { class: "hint" }, f.error ? t.fc_error(f.error) : t.fc_waiting)]);
    }
    // Bars: demand per hour; line: outdoor temperature.
    const W = 720, H = 150, top = 14, bottom = 22, left = 4;
    const bw = (W - left) / hours.length;
    const peak = Math.max(...hours.map((x) => x.power), 1);
    const temps = hours.map((x) => x.outdoor);
    const tmin = Math.min(...temps) - 1, tmax = Math.max(...temps) + 1;
    const yP = (p) => H - bottom - (p / peak) * (H - top - bottom);
    const yT = (v) => H - bottom - ((v - tmin) / (tmax - tmin)) * (H - top - bottom);
    let svg = "";
    hours.forEach((x, i) => {
      const y = yP(x.power);
      svg += `<rect x="${left + i * bw + 1}" y="${y}" width="${bw - 2}" height="${H - bottom - y}" rx="2" fill="var(--cm-heat)" opacity=".75"><title>${this.hour(x.time)} · ${this.fmt(x.power, 0)} W · ${this.fmt(x.outdoor, 1)} °C${x.sun ? ` · ☀ ${this.fmt(x.sun, 0)} W` : ""}</title></rect>`;
      if (x.sun > 0) {
        const ys = yP(x.power + x.sun);
        svg += `<rect x="${left + i * bw + 1}" y="${ys}" width="${bw - 2}" height="${y - ys}" rx="2" fill="var(--warning-color, #f4b400)" opacity=".45"><title>${this.hour(x.time)} · ☀ ${this.fmt(x.sun, 0)} W</title></rect>`;
      }
      if (i % 3 === 0) svg += `<text x="${left + i * bw + bw / 2}" y="${H - 6}" text-anchor="middle" font-size="10" fill="var(--cm-sub)">${this.hour(x.time)}</text>`;
    });
    svg += `<polyline fill="none" stroke="var(--primary-color)" stroke-width="2" points="${hours.map((x, i) => `${left + i * bw + bw / 2},${yT(x.outdoor)}`).join(" ")}"/>`;
    const chart = h("div", { class: "fc-chart" });
    chart.innerHTML = `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" width="100%" height="${H}">${svg}</svg>`;
    const val = (label, value) => h("div", { class: "lr-val" }, h("span", { class: "muted small" }, label), h("b", {}, value));
    const rooms = Object.entries(f.rooms ?? {}).sort((a, b) => b[1] - a[1]);
    return s.card("weather-snowy-heavy", t.fc_title, [
      h("div", { class: "hint" }, t.fc_hint),
      h("div", { class: "lr-grid" },
        val(t.fc_total, `${this.fmt(f.total_kwh, 1)} kWh`),
        val(t.fc_peak, `${this.fmt(f.peak_w, 0)} W`),
        f.sun_kwh ? val(t.fc_sun, `${this.fmt(f.sun_kwh, 1)} kWh`) : null,
        val(t.fc_outdoor, `${this.fmt(f.min_outdoor, 1)} … ${this.fmt(f.max_outdoor, 1)} °C`)),
      chart,
      h("div", { class: "muted small fc-legend" }, h("span", { class: "fc-key bar" }), t.fc_bars, h("span", { class: "fc-key line" }), t.fc_line),
      h("table", { class: "hl-ov fc-rooms" },
        h("thead", {}, h("tr", {}, h("th", {}, t.rl_room), h("th", { class: "n" }, "kWh"), h("th", {}, t.fc_ua))),
        h("tbody", {}, rooms.map(([rid, kwh]) => h("tr", {}, h("td", {}, s.roomName(rid)), h("td", { class: "n" }, this.fmt(kwh, 1)),
          h("td", { class: "muted" }, t.fc_sources[f.sources?.[rid]] ?? ""))))),
    ]);
  }

  hour(iso) {
    return new Date(iso).toLocaleTimeString(this.s.hass.language, { hour: "2-digit", minute: "2-digit" });
  }

  zones() {
    const t = this.t;
    const zones = (this._share?.zones ?? []).filter((z) => z.rooms.length > 1);
    if (!zones.length) return null;
    const W = (v) => (v === null || v === undefined ? "–" : this.fmt(v, 0));
    const tone = (v) => (v === null ? "" : v < 0 ? "under" : "over");
    return h("div", { class: "hl-zones" },
      h("h4", { class: "ms-h" }, t.hl_zones),
      h("table", { class: "hl-table hl-ov" },
        h("thead", {}, h("tr", {},
          h("th", {}, t.hl_zone_rooms), h("th", { class: "n gs" }, t.hl_c_supply, h("span", { class: "thsub" }, t.hl_avg_1h)),
          h("th", { class: "n" }, t.hl_zone_demand, h("span", { class: "thsub" }, "W")),
          h("th", { class: "n gs" }, t.hl_zone_balance, h("span", { class: "thsub" }, "W")))),
        h("tbody", {}, zones.map((z) => h("tr", {},
          h("td", {}, z.rooms.map((id) => this.roomName(id)).join(" · "),
            z.missing.length ? h("div", { class: "muted small" }, `${t.hl_zone_missing}: ${z.missing.map((id) => this.roomName(id)).join(", ")}`) : null),
          h("td", { class: "n meas gs" }, W(z.supply)),
          h("td", { class: "n calc" }, W(z.demand)),
          h("td", { class: `n dev gs ${tone(z.balance)}` }, z.balance === null ? "–" : (z.balance > 0 ? "+" : z.balance < 0 ? "−" : "±") + this.fmt(Math.abs(z.balance), 0)))))));
  }

  roomName(id) {
    return this.s.cfg.rooms.find((r) => r.id === id)?.name ?? id;
  }

  // Tooltip of the neighbour column: every flow into or out of the room.
  flowTitle(roomId) {
    const t = this.t;
    return (this._share?.flows ?? [])
      .filter((f) => f.from === roomId || f.to === roomId)
      .map((f) => (f.to === roomId
        ? `+${this.fmt(f.power, 0)} W ${t.hl_from} ${this.roomName(f.from)}`
        : `−${this.fmt(f.power, 0)} W ${t.hl_to} ${this.roomName(f.to)}`))
      .join("\n");
  }

  // Split the averaged supply between rooms and zones on the server
  // (core/heat_share.py), once per recorder average.
  refreshShare() {
    const avg = this._avg;
    if (!avg || this._shareBusy || this._share?.at === avg.at) return;
    const supply = Object.fromEntries(this.s.cfg.rooms.map((r) => [r.id, this.average(r.id)]));
    this._shareBusy = this.s.hass.callWS({ type: "climate_mesh/heat_load/share", supply })
      .then((res) => { this._share = { ...res, at: avg.at }; this.s.rerender(); })
      .catch(() => { this._share = { at: avg.at, rooms: {}, zones: [], flows: [] }; })
      .finally(() => { this._shareBusy = null; });
  }

  // Mean heat supply of the last hour from the recorder: two-point
  // thermostats switch on and off, the moment says little.
  average(roomId) {
    const v = this._avg?.values[roomId];
    return v === undefined ? this.supply(roomId) : v;
  }

  refreshAverage() {
    if (this._avgBusy || (this._avg && Date.now() - this._avg.at < 300000)) return;
    const rooms = this.s.panel.desc?.rooms ?? [];
    const ids = Object.fromEntries(rooms.map((r) => [r.entities?.heat_supply, r.id]).filter(([e]) => e));
    if (!Object.keys(ids).length) return;
    const end = new Date();
    const start = new Date(end.getTime() - 3600000);
    this._avgBusy = this.s.hass.callWS({
      type: "history/history_during_period", start_time: start.toISOString(), end_time: end.toISOString(),
      entity_ids: Object.keys(ids), minimal_response: true, no_attributes: true, significant_changes_only: false,
    }).then((hist) => {
      const values = {};
      for (const [eid, list] of Object.entries(hist ?? {})) {
        const v = timeMean(list, start.getTime() / 1000, end.getTime() / 1000);
        if (v !== null) values[ids[eid]] = v;
      }
      this._avg = { at: Date.now(), values };
      this.s.rerender();
    }).catch(() => { this._avg = { at: Date.now(), values: {} }; }).finally(() => { this._avgBusy = null; });
  }

  supply(roomId) {
    const id = this.s.panel.desc?.rooms.find((r) => r.id === roomId)?.entities?.heat_supply;
    const st = id && this.s.hass.states[id];
    const v = st ? Number(st.state) : NaN;
    return Number.isFinite(v) ? v : null;
  }

  constructionPage() {
    const t = this.t;
    const s = this.s;
    const d = this.draft;
    const used = this.usedIn(d.id);
    const extra = d.isNew ? [] : [used.length
      ? h("span", { class: "muted small" }, `${t.hl_used_in} ${used.length} ${used.length === 1 ? t.hl_room1 : t.hl_rooms}`)
      : s.deleteButton(t.hl_delete_construction, () => this.removeConstruction())];
    const out = this.head(d.name || t.hl_new_construction, t.hl_kinds[d.kind], extra);
    if (d.isNew) {
      out.push(this.s.card("auto-fix", t.hl_templates, [h("div", { class: "hint" }, t.hl_templates_hint),
        h("div", { class: "chips" }, Object.entries(this.data.templates).filter(([, tpl]) => tpl.kind === d.kind).map(([key, tpl]) =>
          h("button", { class: "chip", onclick: () => {
            Object.assign(d, clone(tpl), { name: t.hl_tpl[key] ?? key });
            this.change();
          } }, icon(KIND_ICON[tpl.kind]), t.hl_tpl[key] ?? key)))]));
    }
    const ue = this.uValue(d, true);
    const ui = this.uValue(d, false);
    out.push(this.s.card(KIND_ICON[d.kind], t.hl_construction, [
      this.s.row(t.hl_name, h("input", { class: "text grow", value: d.name, dataset: { k: "cn" }, placeholder: t.hl_kinds[d.kind],
        onchange: (e) => { d.name = e.target.value; this.change(); } })),
      this.s.row(t.hl_kind, h("div", { class: "segment small" }, KINDS.map((k) =>
        h("button", { class: d.kind === k ? "active" : "", onclick: () => { d.kind = k; this.change(); } }, icon(KIND_ICON[k]), t.hl_kinds[k])))),
      this.s.row(t.hl_u_known, this.num(d.u, (v) => { d.u = v; this.change(); }, { step: 0.05, min: 0.05, max: 10, unit: "W/m²K", width: "short", k: "cu" }), t.hl_u_known_help),
      d.kind === "door" ? this.s.row(t.hl_glazed, h("div", { class: "segment small" }, [[true, t.hl_glazed_yes], [false, t.hl_glazed_no]].map(([v, label]) =>
        h("button", { class: glazed(d) === v ? "active" : "", onclick: () => { d.glazed = v; this.change(); } }, label))), t.hl_glazed_help) : null,
      d.kind === "window" || glazed(d) ? this.s.row(t.hl_g, this.num(d.g, (v) => { if (v === null) delete d.g; else d.g = v; this.change(); }, { step: 0.05, min: 0.05, max: 1, placeholder: "0,7", width: "short", k: "cg" }), t.hl_g_help) : null,
    ]));
    // Layers
    const mats = this.data.materials;
    const layerRows = d.layers.map((l, i) => {
      const m = mats[l.material] ?? {};
      const lam = l.lambda ?? m.lambda;
      const r = m.r !== undefined && l.lambda === undefined ? m.r : lam && l.d ? l.d / 1000 / lam : null;
      return h("tr", {},
        h("td", {}, h("select", { class: "text", dataset: { k: `lm${i}` }, onchange: (e) => { l.material = e.target.value; delete l.lambda; this.change(); } },
          Object.keys(mats).map((k) => h("option", { value: k, selected: k === l.material }, t.hl_mat[k] ?? k)))),
        h("td", {}, this.num(l.d, (v) => { l.d = v; this.change(); }, { step: 1, min: 1, unit: "mm", width: "short", k: `ld${i}` })),
        h("td", {}, m.r !== undefined && l.lambda === undefined
          ? h("span", { class: "muted small" }, t.hl_fixed_r)
          : this.num(l.lambda, (v) => { if (v === null || v === m.lambda) delete l.lambda; else l.lambda = v; this.change(); },
            { step: 0.001, min: 0.01, max: 5, placeholder: m.lambda ?? "", width: "short", k: `ll${i}` })),
        h("td", { class: "n" }, r !== null ? this.fmt(r, 2) : ""),
        h("td", {}, h("button", { class: "icon-btn", title: t.st_remove, onclick: () => { d.layers.splice(i, 1); this.change(); } }, icon("close"))));
    });
    out.push(this.s.card("layers-outline", t.hl_layers, [
      h("div", { class: "hint" }, d.u ? t.hl_layers_extra : t.hl_layers_hint),
      d.layers.length ? h("table", { class: "hl-table" },
        h("thead", {}, h("tr", {}, [t.hl_material, t.hl_thickness, "λ W/mK", "R m²K/W", ""].map((c, i) => h("th", { class: i === 3 ? "n" : "" }, c)))),
        h("tbody", {}, layerRows)) : null,
      h("button", { class: "st-addent", onclick: () => { d.layers.push({ material: d.kind === "window" ? "air_layer" : "brick_hollow_old", d: d.kind === "window" ? 30 : 100 }); this.change(); } }, icon("plus"), t.hl_add_layer),
      h("div", { class: "hl-result" },
        h("span", {}, t.hl_u_ext, h("b", {}, ue ? this.fmt(ue, 2, " W/m²K") : "–")),
        d.u ? null : h("span", {}, t.hl_u_int, h("b", {}, ui ? this.fmt(ui, 2, " W/m²K") : "–"))),
    ]));
    if (used.length) out.push(h("div", { class: "hint" }, `${t.hl_used_in}: ${used.map((id) => s.roomName(id)).join(", ")}`));
    return out;
  }

  // The heat-load tab of a room page (settings.js): the cards without a
  // head, saved automatically.
  roomCards(id) {
    const t = this.t;
    const s = this.s;
    const d = this.draft;
    const out = [];
    if (!this.data.house.constructions.length) {
      out.push(h("div", { class: "st-note" }, icon("information-outline"), h("span", { class: "grow" }, t.hl_need_constructions),
        h("button", { class: "chip act", onclick: () => s.go("heat_load", { kind: "construction", id: null }) }, icon("plus"), t.hl_add_construction)));
    }
    out.push(this.summary(d));
    // Geometry
    const comfort = this.data.design_inside[id];
    const set = (key) => (v) => { d[key] = v; this.change(); };
    const volume = d.area && d.height ? d.area * d.height : null;
    out.push(s.card("cube-outline", t.hl_geometry, [
      s.row(t.hl_area, this.num(d.area, set("area"), { step: 0.1, min: 0.5, unit: "m²", width: "short", k: "ra" })),
      s.row(t.hl_height, this.num(d.height, set("height"), { step: 0.05, min: 1.5, max: 10, unit: "m", width: "short", k: "rh" }),
        volume ? `${t.hl_volume} ${this.fmt(volume, 1, " m³")}` : ""),
      s.row(t.hl_air_change, h("div", { class: "hl-inline" },
        h("div", { class: "segment small" }, AIR_CHANGES.map((n) => h("button", { class: d.air_change === n ? "active" : "", title: t.hl_air_hint[n], onclick: () => set("air_change")(n) }, this.fmt(n, 1)))),
        this.num(d.air_change, set("air_change"), { step: 0.05, min: 0, max: 5, unit: "1/h", width: "short", k: "rn" })), t.hl_air_help),
      s.row(t.hl_design_inside, this.num(d.design_temp, set("design_temp"), { step: 0.5, min: 5, max: 30, unit: "°C", width: "short", placeholder: comfort ?? 20, k: "rt" }), t.hl_design_inside_help),
    ]));
    out.push(this.layoutCard(d, id));
    out.push(this.elementsCard(d, id));
    if (this.data.rooms[id]) out.push(h("div", { class: "st-danger" }, s.deleteButton(t.hl_delete_room, () => this.removeRoom())));
    return out;
  }

  // Autosave state of the room's heat load, shown above its cards.
  saveNote() {
    const t = this.t;
    if (this.saveState === "error") return h("div", { class: "st-note bad" }, icon("alert-circle-outline"), h("span", { class: "grow" }, `${t.hl_autosave_failed} ${this.saveError ?? ""}`),
      h("button", { class: "chip act", onclick: () => this.scheduleSave(0) }, icon("refresh"), t.hl_autosave_retry));
    const text = this.saveState === "pending" ? t.hl_autosave_pending : this.saveState === "saved" ? t.hl_autosave_saved : t.hl_autosave;
    return h("div", { class: "hint hl-autosave" }, icon(this.saveState === "saved" ? "check" : "content-save-outline"), text);
  }

  // ── Measurement (co-heating test) ──────────────────────────────────────
  lossEntity(roomId) {
    return this.s.panel.desc?.rooms.find((r) => r.id === roomId)?.entities?.heat_loss;
  }

  // ── Learned room model (core/rc_model.py) ─────────────────────────────
  // Live from the loss sensor, else from the last get.
  learned(roomId) {
    const st = this.s.hass.states[this.lossEntity(roomId)];
    if (st && "learned" in st.attributes) return st.attributes.learned;
    return this.data?.learning?.[roomId] ?? null;
  }

  learnedTitle(l) {
    const t = this.t;
    if (!l || l.ua === null) return "";
    const parts = [l.status === "learned" ? t.lr_status.learned : `${t.lr_status.learning} (${t.lr_hours(Math.round(l.samples / 2))})`,
      `C ${this.fmt(l.capacity, 2)} kWh/K`, `τ ${this.fmt(l.tau, 0)} h`];
    if (l.ua_spread !== null && l.samples) parts.push(`± ${Math.round(l.ua_spread * 100)} %`);
    return parts.join(" · ");
  }

  learnCard(roomId) {
    const t = this.t;
    const s = this.s;
    const l = this.learned(roomId);
    if (!l) return null;
    const x = this.data.results?.[roomId];
    const hCalc = x ? x.design.h_outside + x.design.h_ventilation : null;
    const val = (label, value, help = "") => h("div", { class: "lr-val" }, h("span", { class: "muted small" }, label), h("b", {}, value), help ? h("span", { class: "muted small" }, help) : null);
    const sure = l.status === "learned";
    const body = [
      h("div", { class: "hint" }, t.lr_intro),
      h("div", { class: `ms-check ${sure ? "ok" : "warn"}` }, icon(sure ? "check-circle-outline" : "school-outline"),
        h("span", {}, `${t.lr_status[l.status]} · ${t.lr_hours(Math.round(l.samples / 2))}`,
          l.skip ? ` · ${t.lr_paused}: ${t.lr_skip[l.skip] ?? l.skip}` : "")),
    ];
    if (l.ua !== null) {
      body.push(h("div", { class: "lr-grid" },
        val(t.lr_ua, `${this.fmt(l.ua, 1)} W/K`, [l.ua_spread !== null && l.samples ? `± ${Math.round(l.ua_spread * 100)} %` : "",
          hCalc ? `${t.ms_calc} ${this.fmt(hCalc, 1)}` : ""].filter(Boolean).join(" · ")),
        val(t.lr_capacity, `${this.fmt(l.capacity, 2)} kWh/K`),
        val(t.lr_tau, `${this.fmt(l.tau, 0)} h`, t.lr_tau_help),
        val(t.lr_gains, `${this.fmt(l.gains, 0)} W`, t.lr_gains_help),
        l.open !== null && l.open !== undefined ? val(t.lr_open, `${this.fmt(l.open, 0)} W/K`, t.lr_open_help) : null,
        l.person !== null && l.person !== undefined && l.occupied_h > 0 ? val(t.lr_person, `${this.fmt(l.person, 0)} W`, t.lr_person_help(this.fmt(l.occupied_h, 0))) : null,
        l.sun !== null && l.sun !== undefined && (this.data.light_sensor ?? []).includes(roomId) ? val(t.lr_sun, `${this.fmt(l.sun, 0)} W/klx`, t.lr_sun_help) : null));
      if (!sure) body.push(h("div", { class: "muted small" }, t.lr_prior(this.fmt(l.prior_ua, 1))));
    }
    body.push(h("div", { class: "hl-inline" }, h("button", { class: "chip", onclick: () => this.resetLearning(roomId) }, icon("restart"), t.lr_reset),
      h("span", { class: "muted small" }, t.lr_reset_help)));
    return s.card("school-outline", t.lr_title, body);
  }

  // ── Learned split efficiency (core/cop_model.py) ───────────────────────
  // Live from the COP sensor, else from the last get.
  copLearned(roomId) {
    const ent = this.s.panel.desc?.rooms.find((r) => r.id === roomId)?.entities?.heat_pump_cop;
    const st = this.s.hass.states[ent];
    if (st && st.attributes.learned) return st.attributes.learned;
    return this.data?.cop?.[roomId] ?? null;
  }

  copCard(roomId) {
    const t = this.t;
    const s = this.s;
    const c = this.copLearned(roomId);
    if (!c) return null;
    const val = (label, value, help = "") => h("div", { class: "lr-val" }, h("span", { class: "muted small" }, label), h("b", {}, value), help ? h("span", { class: "muted small" }, help) : null);
    const sure = c.status === "learned";
    const waiting = this.learned(roomId)?.status !== "learned";
    const state = waiting && !c.samples ? t.cop_waiting : `${t.lr_status[c.status]} · ${t.cop_hours(Math.round(c.samples / 2))}`;
    const body = [
      h("div", { class: "hint" }, t.cop_intro),
      h("div", { class: `ms-check ${sure ? "ok" : "warn"}` }, icon(sure ? "check-circle-outline" : "school-outline"), h("span", {}, state)),
    ];
    if (c.efficiency !== null) {
      const spread = c.spread !== null ? `± ${Math.round(c.spread * 100)} %` : "";
      body.push(h("div", { class: "lr-grid" },
        val(t.cop_eta, this.fmt(c.efficiency, 2), [spread, `${c.default_source === "scop" ? t.cop_scop : t.cop_default} ${this.fmt(c.default_efficiency, 2)}`].filter(Boolean).join(" · ")),
        c.cop !== null ? val(t.cop_mean, this.fmt(c.cop, 2), t.cop_energy(this.fmt(c.heat_kwh, 1), this.fmt(c.electric_kwh, 1))) : null,
        ...(c.points ?? []).map((p) => val(t.cop_point(this.fmt(p.outdoor, 0)), this.fmt(p.cop, 2), t.cop_point_help))));
      if (c.bands?.length) {
        body.push(h("table", { class: "hl-ov cop-bands" },
          h("thead", {}, h("tr", {}, h("th", {}, t.cop_c_outdoor), h("th", { class: "n" }, t.cop_c_cop), h("th", { class: "n" }, t.cop_c_energy))),
          h("tbody", {}, c.bands.map((b) => h("tr", {}, h("td", {}, t.cop_band(this.fmt(b.outdoor, 0))),
            h("td", { class: "n" }, this.fmt(b.cop, 2)), h("td", { class: "n" }, `${this.fmt(b.electric_kwh, 1)} kWh`))))));
      }
    }
    if (c.samples) {
      body.push(h("div", { class: "hl-inline" }, h("button", { class: "chip", onclick: () => this.resetLearning(roomId, "cop") }, icon("restart"), t.lr_reset),
        h("span", { class: "muted small" }, t.cop_reset_help)));
    }
    return s.card("heat-pump-outline", t.cop_title, body);
  }

  // Defrosts of the split, from its electric power (core/defrost.py).
  defrostCard(roomId) {
    const t = this.t;
    const s = this.s;
    const ents = s.panel.desc?.rooms.find((x) => x.id === roomId)?.entities ?? {};
    const st = ents.defrosts && s.hass.states[ents.defrosts];
    if (!st) return null;
    const a = st.attributes ?? {};
    const now = ents.defrosting && s.hass.states[ents.defrosting]?.state === "on";
    const factor = ents.heat_pump_cop && s.hass.states[ents.heat_pump_cop]?.attributes?.defrost_factor;
    const val = (label, value, help = "") => h("div", { class: "lr-val" }, h("span", { class: "muted small" }, label), h("b", {}, value), help ? h("span", { class: "muted small" }, help) : null);
    const min = (sec) => (sec === null || sec === undefined ? "–" : `${this.fmt(sec / 60, 1)} min`);
    const when = (iso) => (iso ? new Date(iso).toLocaleString(s.hass.language, { weekday: "short", hour: "2-digit", minute: "2-digit" }) : "–");
    const body = [h("div", { class: "hint" }, t.df_intro)];
    body.push(h("div", { class: `ms-check ${now ? "warn" : "ok"}` }, icon(now ? "snowflake-melt" : "check-circle-outline"),
      h("span", {}, now ? t.df_now : a.count ? t.df_seen(a.count) : t.df_none)));
    if (a.count) {
      body.push(h("div", { class: "lr-grid" },
        val(t.df_24h, String(a.count_24h ?? 0), a.last ? `${t.df_last} ${when(a.last)}` : ""),
        val(t.df_duration, min(a.mean_duration_s)),
        val(t.df_share, a.time_share === null || a.time_share === undefined ? "–" : `${this.fmt(a.time_share, 1)} %`, t.df_share_help),
        val(t.df_factor, factor !== null && factor !== undefined && factor < 1 ? `− ${this.fmt((1 - factor) * 100, 0)} %` : "–", t.df_factor_help)));
    }
    const bands = (a.bands ?? []).filter((b) => b.count || b.run_h >= 1);
    if (bands.length) {
      body.push(h("div", { class: "hl-scroll" }, h("table", { class: "hl-ov cop-bands" },
        h("thead", {}, h("tr", {}, h("th", {}, t.cop_c_outdoor), h("th", { class: "n" }, t.df_c_run), h("th", { class: "n" }, t.df_c_count),
          h("th", { class: "n" }, t.df_c_every), h("th", { class: "n" }, t.df_c_duration), h("th", { class: "n" }, t.df_c_share))),
        h("tbody", {}, bands.map((b) => h("tr", {},
          h("td", {}, `${this.fmt(b.from, 0)} … ${this.fmt(b.to, 0)} °C`),
          h("td", { class: "n" }, `${this.fmt(b.run_h, 1)} h`),
          h("td", { class: "n" }, String(b.count)),
          h("td", { class: "n" }, b.interval_min ? `${this.fmt(b.interval_min, 0)} min` : "–"),
          h("td", { class: "n" }, min(b.duration_s)),
          h("td", { class: "n" }, `${this.fmt(b.time_share, 1)} %`)))))));
    }
    if (a.events?.length) {
      body.push(h("div", { class: "muted small" }, t.df_recent),
        h("div", { class: "df-events" }, a.events.slice(0, 6).map((e) =>
          h("span", { class: "pill" }, `${when(e.start)} · ${min(e.duration)} · ${this.fmt(e.outdoor, 1)} °C`))));
    }
    return s.card("snowflake-melt", t.df_title, body);
  }

  async resetLearning(roomId, what = "model") {
    if (!window.confirm(what === "cop" ? this.t.cop_reset_confirm : this.t.lr_reset_confirm)) return;
    try {
      this.data = await this.s.hass.callWS({ type: "climate_mesh/learning/reset", room_id: roomId, what });
      this.s.error = null;
    } catch (err) {
      this.s.error = this.errorText(err);
    }
    this.s.rerender();
  }

  // The live run from the loss sensor, else from the last get.
  run(roomId) {
    const st = this.s.hass.states[this.lossEntity(roomId)];
    if (st && "measurement" in st.attributes) return st.attributes.measurement;
    return this.data.measurements?.[roomId]?.run ?? null;
  }

  liveChanged() {
    if (this.sel.kind !== "room" || !this.data) return false;
    const tune = this.heaterControl(this.sel.id);
    const key = JSON.stringify([this.run(this.sel.id), this.learned(this.sel.id), this.copLearned(this.sel.id),
      tune ? [tune.mode, tune.tune, tune.last_tune, tune.gains] : null]);
    const changed = this._liveKey !== undefined && key !== this._liveKey;
    this._liveKey = key;
    return changed;
  }

  async measure(type, extra = {}) {
    try {
      this.data = await this.s.hass.callWS({ type: `climate_mesh/measurement/${type}`, room_id: this.sel.id, ...extra });
      this.s.error = null;
    } catch (err) {
      this.s.error = this.t.ms_err[err?.code] ?? this.errorText(err);
    }
    this.s.rerender();
  }

  measureCard(roomId, d) {
    const t = this.t;
    const s = this.s;
    const m = this.data.measurements?.[roomId] ?? { ready: {}, results: [] };
    const ready = m.ready ?? {};
    const run = this.run(roomId);
    const running = run && ["heat_up", "settle", "measure", "cool_down"].includes(run.phase);
    const body = [];
    const check = (ok, text, warn = false) => h("div", { class: `ms-check ${ok ? "ok" : warn ? "warn" : "bad"}` },
      icon(ok ? "check-circle-outline" : warn ? "alert-outline" : "close-circle-outline"), h("span", {}, text));
    if (running) {
      const pct = run.progress ?? 0;
      const cooling = run.phase === "cool_down";
      const counted = run.phase === "measure"
        ? `${this.fmt(run.hours, 1)} / ${this.fmt(run.measure_h, 0)} h`
        : cooling && run.cool ? `${this.fmt(run.cool.hours, 1)} / ${this.fmt(run.cool_h, 0)} h` : "";
      body.push(h("div", { class: "ms-status" },
        h("div", { class: "row" }, h("b", { class: "grow" }, t.ms_phase[run.phase]),
          h("span", { class: "muted small" }, counted)),
        h("span", { class: "ms-track" }, h("i", { style: { width: `${run.phase === "measure" || cooling ? pct : 0}%` } })),
        h("div", { class: "muted small" }, [
          `${t.ms_target} ${this.fmt(run.target, 1, " °C")}`,
          `${t.ms_heater} ${run.heater_on ? t.ms_on : t.ms_off}`,
          cooling && run.cool ? `${this.fmt(run.cool.start, 1)} → ${this.fmt(run.cool.inside, 1, " °C")}` : null,
          run.pause ? `${t.ms_paused}: ${t.ms_pause[run.pause] ?? run.pause}` : null,
        ].filter(Boolean).join(" · ")),
        run.phase === "measure" && run.blocks?.length ? h("div", { class: "muted small" },
          `${t.ms_blocks}: ${run.blocks.map(([a]) => (a === null ? "–" : this.fmt(a, 1))).join(" · ")} W/K${run.auto_stop ? ` · ${t.ms_auto_on}` : ""}`) : null,
        cooling && run.result ? h("div", { class: "muted small" }, `${t.ms_measured} ${this.fmt(run.result.h_outside, 1, " W/K")}`) : null,
        h("div", { class: "hint" }, cooling ? t.ms_cool_running : t.ms_running_hint)));
      body.push(h("div", { class: "chips" }, s.deleteButton(t.ms_stop, () => this.measure("stop"), "stop")));
    } else {
      if (run && (run.phase === "done" || run.phase === "aborted")) body.push(this.measureResult(run, d), h("div", { class: "chips" },
        h("button", { class: "chip", onclick: () => this.measure("dismiss") }, icon("eye-off-outline"), t.ms_dismiss)));
      body.push(h("div", { class: "hint" }, t.ms_intro));
      body.push(h("div", { class: "ms-checks" },
        check(ready.heater, ready.heater ? t.ms_ready_heater : t.ms_need_heater),
        check(ready.active, ready.active ? t.ms_ready_active : t.ms_need_active),
        ready.heater ? check(ready.measured_power, ready.measured_power ? t.ms_ready_power : ready.power ? t.ms_rated_only : t.ms_need_power, ready.power) : null,
        ready.manual_radiator ? check(false, t.ms_manual_radiator, true) : null,
        ready.split ? check(true, t.ms_split_off) : null,
        check(true, t.ms_doors)));
      const f = (this._measureForm ??= { target: null, settle_h: 2, measure_h: 8, night_only: true, cool_h: 4, auto_stop: true });
      const target = f.target ?? Math.round((ready.comfort ?? 21) * 2) / 2;
      const can = ready.heater && ready.active && ready.power;
      body.push(
        s.row(t.ms_target, this.num(target, (v) => { f.target = v; }, { step: 0.5, min: 10, max: 26, unit: "°C", width: "short", k: "mt" }), t.ms_target_help),
        s.row(t.ms_settle, this.num(f.settle_h, (v) => { f.settle_h = v ?? 2; }, { step: 0.5, min: 0, max: 12, unit: "h", width: "short", k: "ms" }), t.ms_settle_help),
        ready.temperature !== null && ready.temperature !== undefined && Math.abs(ready.temperature - target) <= 0.5 && f.settle_h > 1
          ? h("div", { class: "st-note" }, icon("lightbulb-on-outline"), h("span", { class: "grow" }, t.ms_settle_short(this.fmt(ready.temperature, 1, " °C"))),
            h("button", { class: "chip act", onclick: () => { f.settle_h = 1; f.auto_stop = true; s.rerender(); } }, t.ms_settle_short_apply))
          : null,
        s.row(t.ms_duration, this.num(f.measure_h, (v) => { f.measure_h = v ?? 8; }, { step: 1, min: 3, max: 36, unit: "h", width: "short", k: "md" }), t.ms_duration_help),
        s.row(t.ms_night, h("div", { class: "segment small" },
          [[true, t.ms_night_yes], [false, t.ms_night_no]].map(([v, l]) => h("button", { class: f.night_only === v ? "active" : "", onclick: () => { f.night_only = v; s.rerender(); } }, l))), t.ms_night_help),
        s.row(t.ms_auto, h("div", { class: "segment small" },
          [[true, t.ms_night_yes], [false, t.ms_night_no]].map(([v, l]) => h("button", { class: f.auto_stop === v ? "active" : "", onclick: () => { f.auto_stop = v; s.rerender(); } }, l))), t.ms_auto_help),
        s.row(t.ms_cool, this.num(f.cool_h, (v) => { f.cool_h = v ?? 0; }, { step: 1, min: 0, max: 12, unit: "h", width: "short", k: "mc" }), t.ms_cool_help),
        h("div", { class: "chips" }, h("button", { class: "chip act primary", disabled: !can, onclick: () => this.measure("start", {
          target, settle_h: f.settle_h, measure_h: f.measure_h, night_only: f.night_only, cool_h: f.cool_h, auto_stop: f.auto_stop }) }, icon("play"), t.ms_start)));
    }
    const history = (m.results ?? []).slice(run?.result ? 1 : 0);
    if (history.length) {
      body.push(h("h4", { class: "ms-h" }, t.ms_history), h("table", { class: "hl-table" },
        h("thead", {}, h("tr", {}, [t.ms_when, t.ms_measured, t.ms_calc, t.ms_delta, t.ms_power, t.ms_capacity, t.ms_tau].map((c, i) => h("th", { class: i ? "n" : "" }, c)))),
        h("tbody", {}, history.map((r) => h("tr", {},
          h("td", {}, new Date(r.ended * 1000).toLocaleDateString(s.hass.language)),
          h("td", { class: "n" }, this.fmt(r.h_outside, 1, " W/K")),
          h("td", { class: "n" }, r.h_calc ? this.fmt(r.h_calc, 1, " W/K") : "–"),
          h("td", { class: "n" }, this.fmt(r.delta, 1, " K")),
          h("td", { class: "n" }, this.W(r.power)),
          h("td", { class: "n" }, r.cool_down?.capacity ? this.fmt(r.cool_down.capacity, 2, " kWh/K") : "–"),
          h("td", { class: "n" }, r.cool_down?.tau ? this.fmt(r.cool_down.tau, 1, " h") : "–"))))));
    }
    return s.card("chart-bell-curve-cumulative", t.ms_title, body);
  }

  // ── Bivalence point: split against district heating (core/bivalence.py)
  bivalence(roomId) {
    const id = this.s.panel.desc?.rooms.find((r) => r.id === roomId)?.entities?.thermostat;
    const st = id ? this.s.hass.states[id] : null;
    return st?.attributes?.bivalence ?? this.data.measurements?.[roomId]?.bivalence ?? null;
  }

  bivalenceCard(roomId) {
    const t = this.t;
    const s = this.s;
    const b = this.bivalence(roomId);
    if (!b) return null;
    const deg = (v) => (v === null || v === undefined ? "–" : this.fmt(v, 1, " °C"));
    const cost = b.cost_side === "always" ? t.bv_always : b.cost_side === "never" ? t.bv_never : deg(b.cost);
    const body = [
      h("div", { class: "hint" }, t.bv_hint),
      s.row(t.bv_point, h("b", {}, b.cost_side === "never" ? t.bv_never : deg(b.point)), t.bv_point_hint),
      s.row(t.bv_cost, h("span", {}, cost), b.cop_needed ? t.bv_cost_hint(this.fmt(b.cop_needed, 2)) : ""),
      s.row(t.bv_capacity, h("span", {}, deg(b.capacity)), b.capacity === null || b.capacity === undefined ? t.bv_capacity_missing : t.bv_capacity_hint(t.bv_ua[b.ua_source] ?? "")),
      s.row(t.bv_limit, h("span", {}, deg(b.limit))),
    ];
    return s.card("scale-balance", t.bv_title, body);
  }

  // ── Heater PID and autotune (core/heater_pid.py) ──────────────────────
  heaterControl(roomId) {
    const id = this.s.panel.desc?.rooms.find((r) => r.id === roomId)?.entities?.thermostat;
    const st = id ? this.s.hass.states[id] : null;
    return st?.attributes?.heater_control ?? this.data.measurements?.[roomId]?.heater_control ?? null;
  }

  async tune(action) {
    try {
      this.data = await this.s.hass.callWS({ type: "climate_mesh/heater_tune", room_id: this.sel.id, action });
      this.s.error = null;
    } catch (err) {
      this.s.error = this.t.pt_err[err?.code] ?? this.errorText(err);
    }
    this.s.rerender();
  }

  tuneCard(roomId) {
    const t = this.t;
    const s = this.s;
    const ready = this.data.measurements?.[roomId]?.ready ?? {};
    const c = this.heaterControl(roomId);
    if (!ready.heater || !c) return null;
    const g = c.gains ?? {};
    const date = (ts) => new Date(ts * 1000).toLocaleDateString(s.hass.language);
    const body = [
      s.row(t.pt_mode_label, h("span", {}, t.pt_mode[c.mode] ?? c.mode), t.pt_mode_hint),
      s.row(t.pt_gains, h("span", {}, `Kp ${this.fmt(g.kp, 2)} · Ti ${this.fmt((g.ti ?? 0) / 60, 0, " min")} · Td ${this.fmt((g.td ?? 0) / 60, 0, " min")}`),
        c.learned && c.tuned_at ? t.pt_tuned(date(c.tuned_at)) : t.pt_default),
    ];
    if (c.duty !== null && c.duty !== undefined) body.push(s.row(t.pt_duty, h("span", {}, `${Math.round(c.duty * 100)} %`)));
    const last = c.last_tune;
    if (last && !c.tune) {
      body.push(last.ok
        ? h("div", { class: "ms-check ok" }, icon("check-circle-outline"), h("span", {}, t.pt_last_ok(this.fmt(last.tu / 60, 0), this.fmt(last.amplitude, 2))))
        : h("div", { class: "ms-check warn" }, icon("alert-outline"), h("span", {}, `${t.pt_last_fail}: ${t.pt_reason[last.reason] ?? last.reason}`)));
    }
    if (c.tune) {
      const tn = c.tune;
      body.push(h("div", { class: "ms-status" },
        h("div", { class: "row" }, h("b", { class: "grow" }, t.pt_running(tn.cycles, tn.needed, this.fmt(tn.hours, 1)))),
        h("span", { class: "ms-track" }, h("i", { style: { width: `${Math.min(100, (tn.cycles / tn.needed) * 100)}%` } })),
        h("div", { class: "muted small" }, t.pt_relay(tn.on, this.fmt(tn.setpoint, 1, " °C")))));
      body.push(h("div", { class: "chips" }, s.deleteButton(t.pt_stop, () => this.tune("stop"), "stop")));
    } else {
      body.push(h("div", { class: "hint" }, t.pt_intro));
      body.push(h("div", { class: "ms-checks" },
        h("div", { class: `ms-check ${ready.active ? "ok" : "bad"}` }, icon(ready.active ? "check-circle-outline" : "close-circle-outline"),
          h("span", {}, ready.active ? t.ms_ready_active : t.ms_need_active))));
      body.push(h("div", { class: "chips" },
        h("button", { class: "chip act primary", disabled: !ready.active, onclick: () => this.tune("start") }, icon("play"), t.pt_start),
        c.learned ? h("button", { class: "chip", onclick: () => this.tune("reset") }, icon("restore"), t.pt_reset) : null));
    }
    return s.card("tune-variant", t.pt_title, body);
  }

  measureResult(run, d) {
    const t = this.t;
    const r = run.result;
    if (run.phase === "aborted" || !r) {
      return h("div", { class: "st-note bad" }, icon("alert-circle-outline"), h("span", {}, `${t.ms_aborted}: ${t.ms_reason[run.reason] ?? run.reason}`));
    }
    const ratio = r.ratio ? Math.round(r.ratio * 100) : null;
    return h("div", { class: "ms-result" },
      h("div", { class: "hl-big" },
        h("div", {}, h("div", { class: "muted small" }, t.ms_measured), h("div", { class: "big" }, this.fmt(r.h_outside, 1, " W/K")),
          h("div", { class: "muted small" }, `${this.W(r.power)} · ΔT ${this.fmt(r.delta, 1, " K")} · ${this.fmt(r.hours, 1, " h")}`)),
        h("div", {}, h("div", { class: "muted small" }, t.ms_calc), h("div", { class: "big" }, r.h_calc ? this.fmt(r.h_calc, 1, " W/K") : "–"),
          h("div", { class: "muted small" }, ratio !== null ? `${t.ms_ratio} ${ratio} %` : t.ms_no_calc))),
      r.estimated ? h("div", { class: "hint" }, t.ms_estimated) : null,
      r.stable ? h("div", { class: "hint" }, t.ms_stable(this.fmt(r.hours, 1))) : null,
      this.coolResult(r.cool_down),
      r.air_change !== undefined ? h("div", { class: "st-note" }, icon("weather-windy"),
        h("span", { class: "grow" }, `${t.ms_air_change} ${this.fmt(r.air_change, 2)} /h (${t.ms_now} ${this.fmt(d.air_change, 2)})`),
        h("button", { class: "chip act", onclick: () => { d.air_change = r.air_change; this.change(); } }, t.ms_apply)) : null);
  }

  // The cool-down after a measurement: heat capacity and time constant.
  coolResult(c) {
    if (!c) return null;
    const t = this.t;
    const seen = `${this.fmt(c.start, 1)} → ${this.fmt(c.end, 1, " °C")} · ${this.fmt(c.hours, 1, " h")}`;
    if (c.reason) {
      return h("div", { class: "st-note warn" }, icon("thermometer-minus"),
        h("span", {}, `${t.ms_cool_none}: ${t.ms_cool_reason[c.reason] ?? c.reason}${c.ended !== "complete" ? ` (${t.ms_cool_ended[c.ended] ?? c.ended})` : ""} · ${seen}`));
    }
    return h("div", { class: "hl-big" },
      h("div", {}, h("div", { class: "muted small" }, t.ms_capacity), h("div", { class: "big" }, this.fmt(c.capacity, 2, " kWh/K")),
        h("div", { class: "muted small" }, seen)),
      h("div", {}, h("div", { class: "muted small" }, t.ms_tau), h("div", { class: "big" }, this.fmt(c.tau, 1, " h")),
        h("div", { class: "muted small" }, t.ms_tau_help)));
  }

  summary(d) {
    const t = this.t;
    const p = this.preview;
    if (this.problem) return h("div", { class: "st-note" }, icon("calculator-variant-outline"), h("span", { class: "grow" }, `${t.hl_cannot} ${this.problem}`));
    if (!p) return null;
    const design = p.design;
    const area = d.area;
    const supply = this.supply(this.sel.id);
    const els = [...design.elements].filter((e) => e.loss > 0).sort((a, b) => b.loss - a.loss);
    const max = Math.max(design.ventilation, ...els.map((e) => e.loss), 1);
    const bar = (label, w, cls = "") => h("div", { class: "hl-bar" },
      h("span", { class: "lbl" }, label), h("span", { class: "track" }, h("i", { class: cls, style: { width: `${(Math.max(w, 0) / max) * 100}%` } })),
      h("span", { class: "n" }, this.W(w)));
    const elName = (e) => e.name || this.construction(e.construction)?.name || t.hl_kinds[e.kind];
    return h("section", { class: "st-card hl-summary" },
      h("div", { class: "hl-big" },
        h("div", {}, h("div", { class: "muted small" }, `${t.hl_load} ${this.fmt(design.outdoor, 0, " °C")} · ${this.fmt(design.inside, 1, " °C")} ${t.hl_inside}`),
          h("div", { class: "big" }, this.W(design.total)),
          h("div", { class: "muted small" }, [area ? this.fmt(design.total / area, 0, " W/m²") : null,
            `${t.hl_transmission} ${this.W(design.transmission)}`, `${t.hl_ventilation} ${this.W(design.ventilation)}`].filter(Boolean).join(" · "))),
        p.now ? h("div", {}, h("div", { class: "muted small" }, `${t.hl_now} · ${this.fmt(p.now.inside, 1, " °C")} / ${this.fmt(p.now.outdoor, 1, " °C")}`),
          h("div", { class: "big" }, this.W(p.now.total)),
          h("div", { class: "muted small" }, supply !== null ? `${t.heat_supply_title} ${this.W(supply)}${p.now.total > 0 ? ` · ${t.hl_coverage} ${Math.round((supply / p.now.total) * 100)} %` : ""}` : "")) : null,
        h("div", {}, h("div", { class: "muted small" }, t.hl_h_title),
          h("div", { class: "big" }, this.fmt(design.h_outside + design.h_ventilation, 1, " W/K")),
          h("div", { class: "muted small" }, t.hl_h_hint))),
      h("div", { class: "hl-bars" }, els.slice(0, 12).map((e) => bar(elName(e), e.loss)), bar(t.hl_ventilation, design.ventilation, "vent")));
  }

  elementsCard(d, roomId) {
    const t = this.t;
    const s = this.s;
    const cons = this.data.house.constructions;
    const results = Object.fromEntries((this.preview?.design.elements ?? []).map((e) => [e.id, e]));
    const walls = d.elements.filter((e) => this.construction(e.construction)?.kind === "wall");
    const otherRooms = s.cfg.rooms.filter((r) => r.id !== roomId).sort((a, b) => a.name.localeCompare(b.name));
    const designOf = (rid) => this.data.rooms[rid]?.design_temp ?? this.data.design_inside[rid];
    const byId = new Map(d.elements.map((e) => [e.id, e]));
    const rows = d.elements.map((e, i) => {
      const c = this.construction(e.construction);
      const isWall = (c?.kind ?? "wall") === "wall";
      const kind = c?.kind ?? "wall";
      const r = results[e.id];
      const set = (key, redraw = true) => (v) => {
        if (v === null || v === "") delete e[key];
        else e[key] = v;
        this.change(redraw);
      };
      const byArea = e.area !== undefined || e.useArea;
      const dims = byArea
        ? h("div", { class: "hl-dims" }, this.num(e.area, set("area"), { step: 0.01, min: 0.01, unit: "m²", width: "short", k: `ea${i}` }),
          h("button", { class: "mini", title: t.hl_by_size, onclick: () => { delete e.area; delete e.useArea; this.change(); } }, icon("ruler")))
        : h("div", { class: "hl-dims" },
          this.num(e.width, set("width"), { step: 0.01, min: 0.05, width: "tiny", placeholder: t.hl_w, k: `ew${i}` }), "×",
          // Walls default to the room's height (grey placeholder).
          this.num(e.height, set("height"), { step: 0.01, min: 0.05, width: "tiny", placeholder: isWall && d.height ? String(d.height) : t.hl_h, k: `eh${i}` }), "m ×",
          this.num(e.count ?? 1, (v) => set("count")(v === 1 ? null : v), { step: 1, min: 1, max: 50, width: "tiny", k: `en${i}` }),
          h("button", { class: "mini", title: t.hl_by_area, onclick: () => { delete e.width; delete e.height; e.useArea = true; this.change(); } }, icon("texture-box")));
      const adjVal = e.adjacent === "room" ? `room:${e.room}` : e.adjacent ?? "outside";
      const adj = h("select", { class: "text", dataset: { k: `ej${i}` }, onchange: (ev) => {
        const v = ev.target.value;
        delete e.room; delete e.temperature; delete e.factor;
        if (v.startsWith("room:")) { e.adjacent = "room"; e.room = v.slice(5); } else e.adjacent = v;
        this.change();
      } },
      ADJ.map((a) => h("option", { value: a, selected: adjVal === a }, t.hl_adj[a])),
      h("optgroup", { label: t.hl_adj_room }, otherRooms.map((o) => h("option", { value: `room:${o.id}`, selected: adjVal === `room:${o.id}` }, o.name))));
      let adjExtra = null;
      if (e.adjacent === "fixed") adjExtra = this.num(e.temperature, set("temperature"), { step: 0.5, unit: "°C", width: "tiny", k: `et${i}` });
      else if (e.adjacent === "unheated") adjExtra = this.num(e.factor, set("factor"), { step: 0.1, min: 0, max: 1, width: "tiny", placeholder: `b ${this.data.house.unheated}`, k: `eb${i}` });
      else if (e.adjacent === "room") adjExtra = this.num(e.temperature, set("temperature"), { step: 0.5, unit: "°C", width: "tiny", placeholder: designOf(e.room) ?? "", k: `et${i}` });
      const within = (kind === "window" || kind === "door") ? h("select", { class: "text", dataset: { k: `ei${i}` }, onchange: (ev) => set("within")(ev.target.value || null) },
        h("option", { value: "" }, t.hl_within_none),
        walls.map((w) => h("option", { value: w.id, selected: e.within === w.id }, w.name || this.construction(w.construction)?.name))) : h("span", {});
      return h("div", { class: `hl-el ${e.within && byId.has(e.within) ? "inner" : ""}` },
        h("select", { class: "text", dataset: { k: `ec${i}` }, onchange: (ev) => set("construction")(ev.target.value) },
          KINDS.filter((k) => cons.some((c2) => c2.kind === k)).map((k) => h("optgroup", { label: t.hl_kinds[k] },
            cons.filter((c2) => c2.kind === k).map((c2) => h("option", { value: c2.id, selected: c2.id === e.construction }, c2.name))))),
        h("input", { class: "text", value: e.name ?? "", placeholder: t.hl_el_name, dataset: { k: `eN${i}` }, onchange: (ev) => set("name")(ev.target.value.trim() || null) }),
        dims,
        h("div", { class: "hl-adj" }, adj, adjExtra),
        within,
        h("div", { class: "hl-res" }, r ? [h("span", { class: "muted" }, `${this.fmt(r.area, 2, " m²")} · U ${this.fmt(r.u, 2)}`), h("b", { class: r.loss < 0 ? "gain" : "" }, this.W(r.loss))] : ""),
        h("button", { class: "icon-btn", title: t.st_remove, onclick: () => {
          d.elements.splice(i, 1);
          for (const o of d.elements) if (o.within === e.id) delete o.within;
          this.change();
        } }, icon("close")));
    });
    // Windows and doors that sit in one of the room's walls.
    const openings = cons.filter((c) => c.kind === "window" || c.kind === "door");
    const addOpening = (wall, c) => {
      const el = { id: newId("e"), construction: c.id, within: wall.id, adjacent: wall.adjacent ?? "outside" };
      for (const k of ["room", "factor", "temperature"]) if (wall[k] !== undefined) el[k] = wall[k];
      d.elements.splice(d.elements.indexOf(wall) + 1 + d.elements.filter((o) => o.within === wall.id).length, 0, el);
      this.change();
    };
    const kindOf = (e) => this.construction(e.construction)?.kind ?? "wall";
    const lossOf = (list) => list.reduce((sum, e) => sum + (results[e.id]?.loss ?? 0), 0);
    const head = h("div", { class: "hl-el head" }, [t.hl_construction, t.hl_label, t.hl_size, t.hl_adjacent, t.hl_within, t.hl_loss_design, ""].map((c) => h("span", {}, c)));
    const view = this.elementView ?? "wall";
    const groups = [];
    if (view === "wall") {
      this.collapsed ??= new Set();
      const inWall = (w) => d.elements.filter((o) => o.within === w.id);
      for (const w of walls) {
        const kids = inWall(w);
        const open = !this.collapsed.has(w.id);
        const toggle = () => { open ? this.collapsed.add(w.id) : this.collapsed.delete(w.id); this.s.rerender(); };
        const adj = w.adjacent === "room" ? s.cfg.rooms.find((r) => r.id === w.room)?.name : t.hl_adj[w.adjacent ?? "outside"];
        const pick = openings.length ? h("select", { class: "text hl-addsel", onchange: (ev) => {
          const c = openings.find((o) => o.id === ev.target.value);
          ev.target.value = "";
          if (c) addOpening(w, c);
        } },
        h("option", { value: "" }, t.hl_in_wall_add),
        ["window", "door"].map((k) => {
          const list = openings.filter((c) => c.kind === k);
          return list.length ? h("optgroup", { label: t.hl_kinds[k] }, list.map((c) => h("option", { value: c.id }, c.name))) : null;
        })) : null;
        groups.push(h("div", { class: `hl-wall ${open ? "open" : ""}` },
          h("div", { class: "hl-wall-h" },
            h("button", { class: "hl-wall-t", "aria-expanded": String(open), onclick: toggle },
              icon(open ? "chevron-down" : "chevron-right"),
              h("b", {}, w.name || this.construction(w.construction)?.name || t.hl_kinds.wall),
              h("span", { class: "muted small" }, [adj, kids.length ? t.hl_openings_n(kids.length) : null].filter(Boolean).join(" · "))),
            h("select", { class: "text hl-side", title: t.pl_side, dataset: { k: `es${d.elements.indexOf(w)}` }, onchange: (ev) => {
              if (ev.target.value) w.side = ev.target.value; else delete w.side;
              this.change();
            } }, h("option", { value: "" }, t.pl_side_none), SIDE_KEYS.map((k) => h("option", { value: k, selected: w.side === k }, t.pl_sides[k]))),
            h("b", { class: "hl-wall-loss" }, results[w.id] ? this.W(lossOf([w, ...kids])) : "")),
          open ? h("div", { class: "hl-wall-b" },
            rows[d.elements.indexOf(w)],
            kids.map((o) => rows[d.elements.indexOf(o)]),
            pick ? h("div", { class: "hl-addopen" }, icon("plus"), pick) : null) : null));
      }
      const rest = d.elements.filter((e) => !walls.includes(e) && !(e.within && byId.has(e.within)));
      if (rest.length) {
        groups.push(h("div", { class: "hl-wall open other" },
          h("div", { class: "hl-wall-h" }, h("span", { class: "hl-wall-t" }, h("b", {}, t.hl_other_elements)),
            h("b", { class: "hl-wall-loss" }, this.preview ? this.W(lossOf(rest)) : "")),
          h("div", { class: "hl-wall-b" }, rest.map((e) => rows[d.elements.indexOf(e)]))));
      }
    } else {
      for (const k of ["wall", "door", "window", "ceiling", "floor", "roof"]) {
        const list = d.elements.filter((e) => kindOf(e) === k);
        if (!list.length) continue;
        groups.push(h("div", { class: "hl-wall open" },
          h("div", { class: "hl-wall-h" }, h("span", { class: "hl-wall-t" }, icon(KIND_ICON[k]), h("b", {}, t.hl_kinds_pl[k]), h("span", { class: "muted small" }, String(list.length))),
            h("b", { class: "hl-wall-loss" }, this.preview ? this.W(lossOf(list)) : "")),
          h("div", { class: "hl-wall-b" }, list.map((e) => rows[d.elements.indexOf(e)]))));
      }
    }
    const switcher = h("div", { class: "chips hl-view" },
      [["wall", "wall", t.hl_view_wall], ["kind", "format-list-group", t.hl_view_kind]].map(([v, ic, label]) =>
        h("button", { class: `chip ${view === v ? "on" : ""}`, "aria-pressed": String(view === v), onclick: () => { this.elementView = v; this.s.rerender(); } }, icon(ic), label)));
    const add = (kind) => {
      const c = cons.find((x) => x.kind === kind);
      if (!c) return;
      const wall = kind === "window" || kind === "door" ? walls.find((w) => (w.adjacent ?? "outside") === "outside") : null;
      d.elements.push({ id: newId("e"), construction: c.id, adjacent: kind === "floor" ? "ground" : "outside", ...(wall ? { within: wall.id } : {}), ...(kind === "ceiling" || kind === "floor" || kind === "roof" ? { useArea: true } : {}) });
      this.change();
    };
    return s.card("wall", t.hl_elements, [
      this.roomView(d, roomId),
      h("div", { class: "hint" }, t.hl_elements_hint),
      rows.length ? switcher : null,
      rows.length ? h("div", { class: `hl-els ${view}` }, head, groups) : null,
      h("div", { class: "chips" }, KINDS.map((k) => h("button", { class: "chip", disabled: !cons.some((c) => c.kind === k), onclick: () => add(k) }, icon("plus"), t.hl_kinds[k]))),
    ]);
  }

  // ── Floor plan (plan.js) ──────────────────────────────────────────────
  // Fresh live figures (temperatures, losses) without touching the draft.
  async refreshData() {
    if (this._refreshing) return;
    this._refreshing = true;
    try {
      this.data = await this.s.hass.callWS({ type: "climate_mesh/heat_load/get" });
      this._fetched = Date.now();
      this.s.rerender();
    } catch {
      // keep the figures we have
    } finally {
      this._refreshing = false;
    }
  }

  // Every room with plan data; ``draft`` replaces the stored data of one room.
  planRooms(draft = null) {
    return planRooms(this.data, (id) => this.s.roomName(id), draft);
  }

  planOpts(extra) {
    return {
      fmtW: (v) => this.fmt(v, 0, " W"),
      fmtT: (v) => this.fmt(v, 1, " °C"),
      t: this.t,
      ...extra,
    };
  }

  // Settings → rooms → edit plan: the editor (plan-editor.js), below it the
  // floors and the roof. The editor saves every step and reloads the plan,
  // so changed floors are saved (or discarded) first.
  planPage() {
    const t = this.t;
    const s = this.s;
    if (!this.data) {
      if (!this._loading) this._loading = this.load().finally(() => (this._loading = null));
      return [h("p", { class: "empty" }, t.loading)];
    }
    if (!this.draft) this.startDraft();
    if (s.dirty) return [...this.head(t.le_title, t.le_sub), h("div", { class: "st-note" }, icon("information-outline"), t.le_save_first), this.floorsCard()];
    return [...this.editor.page(), this.floorsCard()];
  }

  floorsCard() {
    const t = this.t;
    const s = this.s;
    const d = this.draft;
    d.floors ??= [];
    const floors = d.floors;
    const set = (f, key) => (v) => { f[key] = v; this.change(); };
    const floorRows = floors.map((f, i) => h("div", { class: "pl-floor" },
      h("span", { class: "muted small pl-fid" }, f.id),
      h("input", { class: "text", value: f.name ?? "", placeholder: t.pl_floor_name, dataset: { k: `fn${i}` }, onchange: (ev) => set(f, "name")(ev.target.value.trim() || f.id) }),
      this.num(f.wall, set(f, "wall"), { step: 0.01, min: 0, max: 1, unit: t.pl_wall_unit, width: "short", k: `fw${i}` }),
      h("span", { class: "muted small" }, t.pl_wall_height),
      this.num(f.height, (v) => { if (v === null) delete f.height; else f.height = v; this.change(); },
        { step: 0.01, min: 0.3, max: 8, unit: "m", width: "short", placeholder: t.pl_auto, k: `fh${i}` }),
      h("span", { class: "muted small grow" }, f.spaces?.length ? t.pl_spaces_n(f.spaces.length) : ""),
      h("button", { class: "icon-btn", title: t.st_remove, onclick: () => { floors.splice(i, 1); this.change(); } }, icon("close"))));
    const addFloor = () => {
      let n = floors.length + 1;
      while (floors.some((f) => f.id === `F${n}`)) n++;
      floors.push({ id: `F${n}`, name: `${t.pl_floor} ${n}`, wall: 0.3, spaces: [] });
      this.editor.floorId = `F${n}`;
      this.change();
    };
    return s.card("layers-triple-outline", t.le_floors, [
      h("div", { class: "hint" }, t.le_floors_hint),
      floorRows,
      h("button", { class: "chip", onclick: addFloor }, icon("plus"), t.pl_add_floor),
      floors.length ? this.roofRows(d) : null,
      floors.length ? h("div", { class: "pl-roof" },
        h("h4", { class: "pl-sub" }, t.pl_terrain),
        h("div", { class: "hint" }, t.pl_terrain_hint),
        h("div", { class: "pl-floor" },
          this.num(d.terrain, (v) => { if (v === null) delete d.terrain; else d.terrain = v; this.change(); },
            { step: 0.05, min: -1, max: 15, unit: "m", width: "short", placeholder: t.pl_terrain_auto, k: "tg" }))) : null,
    ]);
  }

  // Gable roof over the top floor (3D view only).
  roofRows(d) {
    const t = this.t;
    const r = d.roof;
    const set = (key) => (v) => { if (v !== null) { r[key] = v; this.change(); } };
    const axis = h("select", { class: "text", dataset: { k: "ra" }, onchange: (ev) => {
      const v = ev.target.value;
      if (!v) delete d.roof;
      else d.roof = { ridge: 0, top: 2.5, pitch: 30, overhang: 0.5, ...r, axis: v };
      this.change();
    } }, Object.entries(t.pl_roof_axis).map(([v, label]) => h("option", { value: v, selected: (r?.axis ?? "") === v }, label)));
    return h("div", { class: "pl-roof" },
      h("h4", { class: "pl-sub" }, t.pl_roof),
      h("div", { class: "hint" }, t.pl_roof_hint),
      h("div", { class: "pl-floor" }, axis,
        r ? [
          h("span", { class: "muted small" }, t.pl_roof_ridge), this.num(r.ridge, set("ridge"), { step: 0.01, min: -100, max: 100, unit: "m", width: "short", k: "rr" }),
          h("span", { class: "muted small" }, t.pl_roof_top), this.num(r.top, set("top"), { step: 0.01, min: 0.3, max: 20, unit: "m", width: "short", k: "rt" }),
          h("span", { class: "muted small" }, t.pl_roof_pitch), this.num(r.pitch, set("pitch"), { step: 1, min: 0, max: 75, unit: "°", width: "short", k: "rp" }),
          h("span", { class: "muted small" }, t.pl_roof_overhang), this.num(r.overhang, set("overhang"), { step: 0.05, min: 0, max: 3, unit: "m", width: "short", k: "ro" }),
        ] : null));
  }

  // Live drawing of the room being edited (draft and its preview).
  roomView(d, roomId) {
    const floor = this.data.house.floors?.find((f) => f.id === d.layout?.floor);
    if (!floor || !d.layout?.rects?.length) return null;
    const rooms = this.planRooms({ id: roomId, data: d, result: this.preview });
    const mode = localStorage.getItem("climate_mesh_pl_mode") ?? "temp";
    const drawing = drawFloor(this.planOpts({ floor, rooms, mode: mode === "none" ? "none" : mode, flow: true, highlight: roomId, focus: roomId }));
    return drawing ? h("div", { class: "pl-view room" }, drawing) : null;
  }

  // Room page: the room's place on the plan and where its openings sit.
  layoutCard(d, roomId) {
    const t = this.t;
    const s = this.s;
    const floors = this.data.house.floors ?? [];
    if (!floors.length) {
      return s.card("floor-plan", t.pl_layout, [h("div", { class: "hint" }, t.pl_no_floors),
        h("button", { class: "chip act", onclick: () => s.go("rooms", { kind: "plan" }) }, icon("pencil-ruler"), t.le_open)]);
    }
    const lay = d.layout;
    const setFloor = (v) => {
      if (!v) delete d.layout;
      else d.layout = { floor: v, rects: lay?.rects?.length ? lay.rects : [[0, 0, 4, 4]] };
      this.change();
    };
    const body = [
      h("div", { class: "hint" }, t.pl_layout_hint),
      s.row(t.pl_floor, h("select", { class: "text", dataset: { k: "lf" }, onchange: (ev) => setFloor(ev.target.value) },
        h("option", { value: "" }, t.pl_not_placed),
        floors.map((f) => h("option", { value: f.id, selected: lay?.floor === f.id }, f.name)))),
    ];
    if (lay) {
      const head = h("div", { class: "pl-rect head" }, [t.pl_x, t.pl_y, t.pl_w, t.pl_d, ""].map((c) => h("span", {}, c)));
      const rows = lay.rects.map((q, i) => h("div", { class: "pl-rect" },
        [0, 1, 2, 3].map((j) => this.num(q[j], (v) => { if (v !== null) { q[j] = v; this.change(); } },
          { step: 0.01, min: j > 1 ? 0.05 : -100, max: j > 1 ? 50 : 100, unit: "m", width: "short", k: `lr${i}${j}` })),
        h("button", { class: "icon-btn", title: t.st_remove, disabled: lay.rects.length < 2, onclick: () => { lay.rects.splice(i, 1); this.change(); } }, icon("close"))));
      const planArea = roomArea(lay);
      const differs = d.area && Math.abs(planArea - d.area) > 0.05;
      body.push(h("div", { class: "pl-rects" }, head, rows),
        h("div", { class: "chips" },
          h("button", { class: "chip", disabled: lay.rects.length >= 16, onclick: () => { const b = lay.rects.at(-1); lay.rects.push([b[0] + b[2], b[1], 1, 1]); this.change(); } }, icon("plus"), t.pl_add_rect),
          differs ? h("button", { class: "chip", onclick: () => { d.area = Math.round(planArea * 100) / 100; this.change(); } }, icon("ruler-square"), t.pl_take_area(this.fmt(planArea, 2, " m²"))) : null));
      const ops = d.elements.filter((e) => {
        const kind = this.construction(e.construction)?.kind;
        return (kind === "window" || kind === "door") && (e.side || d.elements.find((w) => w.id === e.within)?.side);
      });
      if (ops.length) {
        body.push(h("h4", { class: "pl-sub" }, t.pl_positions), h("div", { class: "hint" }, t.pl_positions_hint),
          ops.map((e) => s.row(e.name || this.construction(e.construction)?.name,
            this.num(e.at, (v) => { if (v === null) delete e.at; else e.at = v; this.change(); }, { step: 0.01, min: 0, max: 50, unit: "m", width: "short", placeholder: t.pl_auto, k: `la${d.elements.indexOf(e)}` }))));
      }
    }
    return s.card("floor-plan", t.pl_layout, body);
  }
}
