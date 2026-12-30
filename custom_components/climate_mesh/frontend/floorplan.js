// Main tab "Floor plan": the heat-load plan in 2D (one floor) or 3D (one
// floor or the whole house), coloured by temperature or loss, with the heat
// flow as arrows and moving dots. Reads `climate_mesh/heat_load/get`.
import { create3D } from "./house3d.js";
import { animatePlan, particlesOn, setParticles } from "./particles.js";
import { drawFloor, LOSS_SPAN, MOULD_COLORS, MOULD_LEVELS, PA_SPAN, planRooms, TEMP_SPAN } from "./plan.js";
import { cutMap, cutRange, drawSection } from "./section.js";
import { h, icon } from "./util.js";

const pref = (key, fallback) => localStorage.getItem(key) ?? fallback;

export class FloorPlanView {
  constructor(panel) {
    this.p = panel;
    this.data = null;
    this.root = null;
    this.h3 = null;
    this.cam = { a: 0.7, e: 0.75, d: 1 };
  }

  get t() {
    return this.p.t;
  }

  render() {
    this.root = h("div", { class: "fp" });
    this.ctl = h("div", { class: "fp-ctl" });
    this.stage = h("div", { class: "fp-stage" });
    this.foot = h("div", { class: "fp-foot" });
    this.root.append(this.ctl, this.stage, this.foot);
    if (this.data) this.draw();
    else this.stage.append(h("p", { class: "empty" }, this.t.loading));
    this.load();
    clearInterval(this._timer);
    // Fresh temperatures and losses every minute while the tab is open.
    this._timer = setInterval(() => {
      if (!this.root?.isConnected) {
        clearInterval(this._timer);
        this.stop3D();
      } else if (!document.hidden) this.load();
    }, 60000);
    return this.root;
  }

  async load() {
    try {
      this.data = await this.p.hass.callWS({ type: "climate_mesh/heat_load/get" });
    } catch (err) {
      if (!this.data) this.stage.replaceChildren(h("p", { class: "empty" }, `${this.t.load_failed}: ${err?.message ?? err}`));
      return;
    }
    if (this.root?.isConnected) this.draw();
  }

  // The panel redraws on state changes: only follow the selected room.
  sync() {
    if (this._sel !== (this.p.selected ?? null) && this.view() !== "3d") this.draw();
  }

  view() {
    return pref("climate_mesh_fp_view", "2d");
  }

  stop3D() {
    this.h3?.stop();
    this.h3 = null;
  }

  rooms() {
    return planRooms(this.data, (id) => this.p.room(id)?.name ?? id);
  }

  draw() {
    const t = this.t;
    const floors = this.data.house.floors ?? [];
    const rooms = this.rooms();
    const used = floors.filter((f) => rooms.some((r) => r.layout?.floor === f.id) || f.spaces?.length);
    if (!used.length) {
      this.stop3D();
      this.ctl.replaceChildren();
      this.foot.replaceChildren();
      this.stage.replaceChildren(h("div", { class: "empty fp-empty" }, h("p", {}, t.fp_empty),
        this.p.hass.user?.is_admin ? h("button", { class: "chip act", onclick: () => this.p.openSettings("rooms", { kind: "plan" }) }, icon("pencil-ruler"), t.le_open) : null));
      return;
    }
    const view = this.view();
    const mode = pref("climate_mesh_pl_mode", "temp");
    const arrows = pref("climate_mesh_pl_flow", "1") !== "0";
    const dots = particlesOn();
    const roofOn = pref("climate_mesh_fp_roof", "1") !== "0";
    const slabsOn = pref("climate_mesh_fp_slabs", "0") === "1";
    const stored = pref("climate_mesh_fp_floor", "");
    let fid = stored === "ALL" && view === "3d" ? "ALL" : used.some((f) => f.id === stored) ? stored : used[0].id;
    if (view !== "3d" && fid === "ALL") fid = used[0].id;
    const set = (key, v) => { localStorage.setItem(key, v); this.draw(); };
    const seg = (items, cur, key) => h("div", { class: "segment" }, items.map(([v, label]) =>
      h("button", { class: v === cur ? "active" : "", "aria-pressed": String(v === cur), onclick: () => set(key, v) }, label)));
    const chip = (on, ico, label, fn) => h("button", { class: `chip fp-chip ${on ? "on" : ""}`, "aria-pressed": String(on), onclick: fn },
      icon(ico), label);
    const floorItems = used.map((f) => [f.id, f.name]);
    if (view === "3d") floorItems.push(["ALL", t.fp_house]);
    this.ctl.replaceChildren(
      h("div", { class: "fp-row" },
        seg([["2d", "2D"], ["3d", "3D"], ["cut", t.fp_cut]], view, "climate_mesh_fp_view"),
        view === "cut" ? seg(Object.entries(t.fp_cut_dirs), this.cutAxis(), "climate_mesh_fp_cut") : seg(floorItems, fid, "climate_mesh_fp_floor")),
      h("div", { class: "fp-row" },
        seg(["temp", "loss", "mould", ...(this.data.air ? ["pressure"] : []), "none"].map((m) => [m, t.pl_modes[m]]), mode, "climate_mesh_pl_mode"),
        view !== "3d" ? chip(arrows, "arrow-expand-horizontal", t.fp_arrows, () => set("climate_mesh_pl_flow", arrows ? "0" : "1")) : null,
        chip(dots, "dots-horizontal", t.fp_particles, () => { setParticles(!dots); this.draw(); }),
        view === "3d" && fid === "ALL" && used.length > 1 ? chip(slabsOn, "layers-outline", t.fp_slabs, () => set("climate_mesh_fp_slabs", slabsOn ? "0" : "1")) : null,
        this.data.house.roof && ((view === "3d" && fid === "ALL") || view === "cut") ? chip(roofOn, "home-roof", t.fp_roof, () => set("climate_mesh_fp_roof", roofOn ? "0" : "1")) : null,
        // The editor needs a tablet or a desktop; admins only, like the settings.
        this.p.hass.user?.is_admin && !this.p.settings.compact
          ? h("button", { class: "chip fp-chip", onclick: () => this.p.openSettings("rooms", { kind: "plan" }) }, icon("pencil-ruler"), t.le_open) : null));
    const fmtT = (v) => this.p.fmt(v, 1, " °C");
    if (view === "cut") {
      this.stop3D();
      this.stage.className = "fp-stage fp-cut";
      this.drawCut({ floors, rooms, mode, arrows, dots, roofOn });
    } else if (view === "2d") {
      this.stop3D();
      this._sel = this.p.selected ?? null;
      const floor = floors.find((f) => f.id === fid);
      const svgEl = drawFloor({ floor, rooms, mode, flow: arrows || dots, highlight: this._sel, onRoom: (id) => this.p.select(id),
        fmtW: (v) => this.p.fmt(v, 0, " W"), fmtT, t });
      if (svgEl && !arrows) svgEl.querySelectorAll(".pl-flow").forEach((el) => el.remove());
      if (svgEl && dots) animatePlan(svgEl);
      this.stage.className = "fp-stage pl-view";
      this.stage.replaceChildren(svgEl ?? h("p", { class: "empty" }, t.pl_empty_floor));
    } else {
      const opts = { floors, rooms, roof: this.data.house.roof, mode, particles: dots, only: fid === "ALL" ? null : fid, showRoof: roofOn, slabs: slabsOn, terrain: this.data.house.terrain, fmtT };
      if (this.h3 && this.stage.classList.contains("fp-3d") && this.stage.isConnected) this.h3.update(opts);
      else {
        this.stop3D();
        this.stage.className = "fp-stage fp-3d";
        this.h3 = create3D(this.stage, opts, this.cam);
        if (!this.h3) this.stage.replaceChildren(h("p", { class: "empty" }, t.fp_no_gl));
      }
    }
    this.foot.replaceChildren(...[this.legend(mode), view === "3d" ? h("div", { class: "hint" }, t.fp_hint_3d) : view === "cut" ? h("div", { class: "hint" }, t.fp_cut_hint) : null].filter(Boolean));
    // Keep the chosen button in sight where a row scrolls (phones).
    requestAnimationFrame(() => this.ctl.querySelectorAll(".segment").forEach((sg) => {
      const on = sg.querySelector(".active");
      if (on && sg.scrollWidth > sg.clientWidth) sg.scrollLeft = on.offsetLeft - (sg.clientWidth - on.offsetWidth) / 2;
    }));
  }

  cutAxis() {
    return pref("climate_mesh_fp_cut", "y") === "x" ? "x" : "y";
  }

  // Section through all floors; the slider (or a tap on the small plan) moves it.
  drawCut(o) {
    const t = this.t;
    const cut = this.cutAxis();
    const range = cutRange(o.floors, o.rooms, cut);
    if (!range) return this.stage.replaceChildren(h("p", { class: "empty" }, t.pl_empty_floor));
    const [lo, hi] = range;
    const key = `climate_mesh_fp_cut_${cut}`;
    let pos = Number(localStorage.getItem(key));
    if (!Number.isFinite(pos) || pos <= lo || pos >= hi) pos = (lo + hi) / 2;
    const view = h("div", { class: "pl-view sc-view" });
    const info = h("span", { class: "sc-pos" });
    const mapBox = h("div", { class: "sc-mapbox" });
    const slider = h("input", { type: "range", class: "sc-range", min: lo + 0.01, max: hi - 0.01, step: 0.01, value: pos, "aria-label": t.fp_cut });
    const paint = (p) => {
      pos = Math.min(hi - 0.01, Math.max(lo + 0.01, p));
      localStorage.setItem(key, pos.toFixed(2));
      slider.value = pos;
      info.textContent = t.fp_cut_at[cut](this.p.fmt(pos - lo, 2, " m"));
      const el = drawSection({ ...o, cut, pos, flow: o.arrows || o.dots, arrows: o.arrows, showRoof: o.roofOn, roof: this.data.house.roof,
        highlight: this.p.selected ?? null, onRoom: (id) => this.p.select(id), fmtW: (v) => this.p.fmt(v, 0, " W"), fmtT: (v) => this.p.fmt(v, 1, " °C") });
      if (el && o.dots) animatePlan(el);
      view.replaceChildren(el ?? h("p", { class: "empty" }, t.fp_cut_empty));
      mapBox.replaceChildren(cutMap(o.floors, o.rooms, cut, pos, (v) => { stopPlay(); paint(v); }));
    };
    // MRI sweep: from one side to the other in about ten seconds.
    let playing = false;
    let last = 0;
    const play = h("button", { class: "chip fp-chip", "aria-pressed": "false" }, icon("play"), t.fp_play);
    const stopPlay = () => {
      playing = false;
      play.classList.remove("on");
      play.setAttribute("aria-pressed", "false");
      play.replaceChildren(icon("play"), t.fp_play);
    };
    const step = (now) => {
      if (!playing || !view.isConnected) return stopPlay();
      if (now - last > 80) {
        const dt = last ? (now - last) / 1000 : 0;
        last = now;
        if (pos + ((hi - lo) / 10) * dt >= hi - 0.02) return (paint(hi), stopPlay());
        paint(pos + ((hi - lo) / 10) * dt);
      }
      requestAnimationFrame(step);
    };
    play.addEventListener("click", () => {
      if (playing) return stopPlay();
      playing = true;
      last = 0;
      if (pos >= hi - 0.05) paint(lo);
      play.classList.add("on");
      play.setAttribute("aria-pressed", "true");
      play.replaceChildren(icon("stop"), t.fp_stop);
      requestAnimationFrame(step);
    });
    slider.addEventListener("input", () => { stopPlay(); paint(Number(slider.value)); });
    this._sel = this.p.selected ?? null;
    this.stage.replaceChildren(h("div", { class: "sc-ctl" }, mapBox, h("div", { class: "sc-slide" }, h("div", { class: "sc-row" }, play, info), slider)), view);
    paint(pos);
  }

  legend(mode) {
    const t = this.t;
    if (mode === "temp") {
      return h("div", { class: "pl-legend" }, h("span", {}, `−${TEMP_SPAN} K`), h("i", { class: "temp" }), h("span", {}, `+${TEMP_SPAN} K`),
        h("span", { class: "muted" }, t.pl_legend_temp));
    }
    if (mode === "loss") {
      return h("div", { class: "pl-legend" }, h("span", {}, "0"), h("i", { class: "loss" }), h("span", {}, `${LOSS_SPAN} W/m²`),
        h("span", { class: "muted" }, t.pl_legend_loss));
    }
    if (mode === "pressure") {
      return h("div", { class: "pl-legend" }, h("span", {}, `−${PA_SPAN} Pa`), h("i", { class: "temp" }), h("span", {}, `+${PA_SPAN} Pa`),
        h("span", { class: "muted" }, t.pl_legend_pressure));
    }
    if (mode === "mould") {
      return h("div", { class: "pl-legend" }, MOULD_LEVELS.map((l) => h("span", { class: "pl-ml" },
        h("b", { style: `background:${MOULD_COLORS[l]}` }), t.mould_levels[l])), h("span", { class: "muted" }, t.pl_legend_mould));
    }
    return null;
  }
}
